"""TDD tests for bounded review directory discovery and Coordinator wiring."""
from __future__ import annotations

import json
import os
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from house import (
    coordinator_timing,
    council,
    home,
    home_work,
    life,
    maintenance,
    providers,
    review_discovery,
    source_delivery,
)
from house.review_probe_cache import ProbeCache
from tests.support import HouseCase
from tests.test_helper_staffing import migrate
from tests.test_project_work import projects, start_data
from tests.test_wake_policy import approval as wake_approval


class ReviewDiscoveryUnitTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix="review-discovery-")
        self.addCleanup(self.directory.cleanup)
        self.private = Path(self.directory.name)
        self.terminal_cache = ProbeCache()
        self._real_terminal_cache = home._TERMINAL_RECEIPTS
        self.enterContext(patch.object(home, "_TERMINAL_RECEIPTS", self.terminal_cache))

    def make_contribution(self, run: str, *, commit: str = "a" * 40,
                          status: str = "pending-review", paths=None) -> Path:
        folder = self.private / run
        folder.mkdir(exist_ok=True)
        path = folder / "contribution.json"
        path.write_text(json.dumps({
            "status": status,
            "commit": commit,
            "base": "b" * 40,
            "paths": list(paths or ["house/home.py"]),
        }))
        return path

    def make_terminal(self, run: str, *, commit: str = "a" * 40) -> Path:
        self.make_contribution(run, commit=commit)
        receipt = self.private / run / "integration.json"
        receipt.write_text(json.dumps({
            "run": run, "contribution": commit, "status": "integrated",
        }))
        return receipt

    def test_startup_scans_full_and_idle_ticks_skip_directory_scan_until_audit(self):
        for i in range(25):
            self.make_terminal(f"done-{i:02d}")
        for i in range(10):
            self.make_contribution(f"rec-{i:02d}", status="journal-recorded")
        self.make_contribution("waiting-1")

        discovery = review_discovery.ReviewDiscovery(self.private, audit_seconds=15.0)
        scandir_calls = 0
        real_scandir = os.scandir

        def counting_scandir(*args, **kwargs):
            nonlocal scandir_calls
            scandir_calls += 1
            return real_scandir(*args, **kwargs)

        with patch.object(review_discovery.os, "scandir", side_effect=counting_scandir):
            # Startup scan at t=100.0
            first = discovery.discover(now=100.0, terminal_cache=self.terminal_cache)
            self.assertEqual([c["run"] for c in first], ["waiting-1"])
            self.assertEqual(discovery.last_scan_kind, "full")
            self.assertEqual(scandir_calls, 1)

            # Regular ticks at t=104, 108, 112 (< 15s) skip full directory scan
            for t in (104.0, 108.0, 112.0):
                found = discovery.discover(now=t, terminal_cache=self.terminal_cache)
                self.assertEqual([c["run"] for c in found], ["waiting-1"])
                self.assertEqual(discovery.last_scan_kind, "known")
            self.assertEqual(scandir_calls, 1)

            # Unchanged directory skips enumeration at the old audit boundary.
            audit = discovery.discover(now=115.0, terminal_cache=self.terminal_cache)
            self.assertEqual([c["run"] for c in audit], ["waiting-1"])
            self.assertEqual(discovery.last_scan_kind, "known")
            self.assertEqual(scandir_calls, 1)

            discovery.discover(now=220.0, terminal_cache=self.terminal_cache)
            self.assertEqual(discovery.last_scan_kind, "full")
            self.assertEqual(scandir_calls, 2)

    def test_hint_schedules_immediate_fresh_check_and_never_supplies_stale_data(self):
        self.make_contribution("known-1")
        discovery = review_discovery.ReviewDiscovery(self.private, audit_seconds=15.0)
        self.assertEqual([c["run"] for c in discovery.discover(now=100.0, terminal_cache=self.terminal_cache)],
                         ["known-1"])

        # Preserved or recovered contribution arrives with a hint at t=102.0
        self.make_contribution("hinted-2", commit="c" * 40)
        discovery.hint_run("hinted-2")

        found = discovery.discover(now=102.0, terminal_cache=self.terminal_cache)
        self.assertEqual(discovery.last_scan_kind, "known")
        self.assertEqual([c["run"] for c in found], ["hinted-2", "known-1"])
        self.assertEqual(found[0]["commit"], "c" * 40)

        # If hinted-2 changes commit on disk before next non-audit tick, fresh read sees new commit
        self.make_contribution("hinted-2", commit="d" * 40)
        found_again = discovery.discover(now=104.0, terminal_cache=self.terminal_cache)
        self.assertEqual(discovery.last_scan_kind, "known")
        self.assertEqual({c["run"]: c["commit"] for c in found_again}["hinted-2"], "d" * 40)

        # If a hinted run actually became terminal before the tick, fresh check drops it
        self.make_terminal("hinted-3")
        discovery.hint_run("hinted-3")
        found_after = discovery.discover(now=106.0, terminal_cache=self.terminal_cache)
        self.assertEqual([c["run"] for c in found_after], ["hinted-2", "known-1"])

    def test_out_of_band_file_and_missing_or_replaced_receipt_discovered_at_audit(self):
        receipt_removed = self.make_terminal("reopen-missing")
        receipt_replaced = self.make_terminal("reopen-corrupt")
        self.make_contribution("reopen-recorded", status="journal-recorded")

        discovery = review_discovery.ReviewDiscovery(self.private, audit_seconds=15.0)
        self.assertEqual(discovery.discover(now=100.0, terminal_cache=self.terminal_cache), [])

        # Out-of-band changes with NO hints at t=103.0
        self.make_contribution("oob-new")
        receipt_removed.unlink()
        receipt_replaced.write_text("{broken")
        self.make_contribution("reopen-recorded", status="pending-review", commit="e" * 40)

        # Within audit window (< 15s), non-audit tick still skips full scan
        self.assertEqual(discovery.discover(now=110.0, skip_unreadable=True, terminal_cache=self.terminal_cache), [])
        self.assertEqual(discovery.last_scan_kind, "known")

        # At 15s audit boundary, all four out-of-band changes are discovered
        found = discovery.discover(now=115.0, skip_unreadable=True, terminal_cache=self.terminal_cache)
        self.assertEqual(discovery.last_scan_kind, "full")
        self.assertEqual([c["run"] for c in found],
                         ["oob-new", "reopen-corrupt", "reopen-missing", "reopen-recorded"])

    def test_active_request_run_is_always_checked_fresh_even_without_hint(self):
        receipt = self.make_terminal("active-req-run")
        discovery = review_discovery.ReviewDiscovery(self.private, audit_seconds=15.0)
        self.assertEqual(discovery.discover(now=100.0, terminal_cache=self.terminal_cache), [])

        # Receipt disappears while an open review request still references the run
        receipt.unlink()
        state = {
            "life": {
                "requests": {"req-1": {"status": "pending", "review_run": "active-req-run"}},
                "runs": {},
            }
        }
        found = discovery.discover(state=state, now=102.0, terminal_cache=self.terminal_cache)
        self.assertEqual(discovery.last_scan_kind, "known")
        self.assertEqual([c["run"] for c in found], ["active-req-run"])

    def test_non_pending_cache_skips_reread_until_file_changes(self):
        rec_path = self.make_contribution("rec-1", status="journal-recorded")
        discovery = review_discovery.ReviewDiscovery(self.private, audit_seconds=15.0)
        self.assertEqual(discovery.discover(now=100.0, terminal_cache=self.terminal_cache), [])

        reads = []
        real_read_text = Path.read_text

        def track_read(path, *args, **kwargs):
            reads.append(path.relative_to(self.private))
            return real_read_text(path, *args, **kwargs)

        with patch.object(Path, "read_text", track_read):
            # Next full audit does not re-read unchanged journal-recorded file
            self.assertEqual(discovery.discover(now=120.0, terminal_cache=self.terminal_cache), [])
            self.assertEqual(reads, [])

            # Rewriting rec-1 back to pending-review invalidates its stat identity
            rec_path.write_text(json.dumps({
                "status": "pending-review", "commit": "f" * 40, "base": "b" * 40, "paths": ["house/home.py"],
            }))
            found = discovery.discover(now=220.0, terminal_cache=self.terminal_cache)
            self.assertEqual([c["run"] for c in found], ["rec-1"])
            self.assertEqual(reads, [Path("rec-1/contribution.json")])

    def test_strict_unreadable_failure_does_not_advance_audit_clock(self):
        self.make_contribution("good-1")
        folder = self.private / "bad-1"
        folder.mkdir()
        (folder / "contribution.json").write_text("{")

        discovery = review_discovery.ReviewDiscovery(self.private, audit_seconds=15.0)
        with self.assertRaises(json.JSONDecodeError):
            discovery.discover(now=100.0, skip_unreadable=False, terminal_cache=self.terminal_cache)
        # Because startup full scan failed, full scan remains due
        self.assertTrue(discovery.full_scan_due)
        found = discovery.discover(now=101.0, skip_unreadable=True, terminal_cache=self.terminal_cache)
        self.assertEqual(discovery.last_scan_kind, "full")
        self.assertEqual([c["run"] for c in found], ["good-1"])

    def test_pending_contributions_with_requests_skips_unrelated_directory_scan(self):
        for i in range(15):
            self.make_contribution(f"other-{i:02d}")
        self.make_contribution("target-1")
        requests = {
            "open": {"status": "pending", "review_run": "target-1"},
            "closed": {"status": "resolved", "review_run": "other-00"},
        }
        with patch.object(Path, "glob", side_effect=AssertionError("should not glob entire private dir")):
            found = home.pending_contributions(self.private, requests=requests)
        self.assertEqual([c["run"] for c in found], ["target-1"])

    def test_stat_validated_caches_do_not_expire_at_300s_cliff(self):
        # Stat-validated caches check live file identity on every lookup;
        # a synchronized 300s TTL forces all historical runs to re-read together.
        now = [1000.0]
        self.make_contribution("term-run")
        (self.private / "term-run" / "integration.json").write_text(json.dumps({
            "status": "integrated", "actor": "alice", "run": "term-run", "contribution": "a" * 40,
        }))
        self.make_contribution("recorded-run", status="journal-recorded")
        discovery = review_discovery.ReviewDiscovery(self.private, audit_seconds=15.0)
        # Use production cache TTL settings with an injectable clock.
        self.assertGreater(self._real_terminal_cache._ttl_seconds, 3600.0)
        self.assertGreater(discovery._non_pending_cache._ttl_seconds, 3600.0)
        terminal_cache = ProbeCache(
            max_entries=self._real_terminal_cache._max_entries,
            ttl_seconds=self._real_terminal_cache._ttl_seconds,
            clock=lambda: now[0],
        )
        discovery._non_pending_cache = ProbeCache(
            max_entries=discovery._non_pending_cache._max_entries,
            ttl_seconds=discovery._non_pending_cache._ttl_seconds,
            clock=lambda: now[0],
        )
        self.assertEqual(discovery.discover(now=now[0], terminal_cache=terminal_cache), [])

        # Advance well past the old 300s cliff (301s and 7200s): unchanged files
        # must still hit the stat-validated caches without re-reading JSON.
        now[0] = 1301.0
        with patch.object(Path, "read_text", side_effect=AssertionError("must not re-read unchanged files after 300s")):
            self.assertEqual(discovery.discover(now=now[0], terminal_cache=terminal_cache), [])
            self.assertEqual(discovery.last_scan_kind, "full")

        now[0] = 8200.0
        with patch.object(Path, "read_text", side_effect=AssertionError("must not re-read unchanged files after 2h")):
            self.assertEqual(discovery.discover(now=now[0], terminal_cache=terminal_cache), [])
            self.assertEqual(discovery.last_scan_kind, "full")

        # The next backstop must invalidate changed file identities.
        (self.private / "term-run" / "integration.json").unlink()
        (self.private / "recorded-run" / "contribution.json").write_text(json.dumps({
            "status": "pending-review", "commit": "b" * 40, "paths": ["changed.py"],
        }))
        self.assertEqual(discovery.discover(now=8220.0, terminal_cache=terminal_cache), [])
        now[0] = 8320.0
        found = discovery.discover(now=now[0], terminal_cache=terminal_cache)
        self.assertEqual([c["run"] for c in found], ["recorded-run", "term-run"])

    def test_slow_full_scan_records_completion_time_to_prevent_back_to_back_audits(self):
        self.make_contribution("pending-1")
        discovery = review_discovery.ReviewDiscovery(self.private, audit_seconds=15.0, backstop_seconds=15.0)
        mono = [100.0]
        real_scan = review_discovery.scan_all_runs

        def slow_scan(*args, **kwargs):
            result = real_scan(*args, **kwargs)
            mono[0] += 20.0  # Scan took longer than audit_seconds (15.0).
            return result

        with (patch.object(review_discovery.time, "monotonic", side_effect=lambda: mono[0]),
              patch.object(review_discovery, "scan_all_runs", side_effect=slow_scan)):
            first = discovery.discover(terminal_cache=self.terminal_cache)
            self.assertEqual([c["run"] for c in first], ["pending-1"])
            self.assertEqual(discovery.last_scan_kind, "full")
            self.assertEqual(discovery.full_scans, 1)

            # 5s after completion (25s after start): must run known-only, not back-to-back full scan.
            mono[0] = 125.0
            second = discovery.discover(terminal_cache=self.terminal_cache)
            self.assertEqual([c["run"] for c in second], ["pending-1"])
            self.assertEqual(discovery.last_scan_kind, "known")
            self.assertEqual(discovery.full_scans, 1)

            # 15s after completion (120 + 15 = 135): scheduled audit runs on time.
            mono[0] = 135.0
            third = discovery.discover(terminal_cache=self.terminal_cache)
            self.assertEqual([c["run"] for c in third], ["pending-1"])
            self.assertEqual(discovery.last_scan_kind, "full")
            self.assertEqual(discovery.full_scans, 2)


class CoordinatorDiscoveryLifecycleTests(HouseCase):
    def setUp(self):
        super().setUp()
        self.record = projects(self, supervised_owner=True)
        self.repo = self.record.root
        self.record.append("council-wake-authorize", "alice", wake_approval())
        for scope in (
            maintenance.BACKLOG_SCOPE,
            maintenance.CONTINUITY_SCOPE,
            maintenance.PROJECT_WORK_SCOPE,
            maintenance.DELIVERY_SCOPE,
            maintenance.HELPER_SCOPE,
        ):
            migrate(self.record, scope)
        home_work.git(self.repo, "-c", "commit.gpgsign=false", "-c", "user.name=Fixture",
                      "-c", "user.email=fixture@local", "commit", "--allow-empty", "-qm", "Fixture source")
        self.base = home_work.git(self.repo, "rev-parse", "HEAD")
        for scope in (
            maintenance.COURSE_SCOPE,
            providers.ROUTES,
            providers.REVIEW_QUEUE,
            providers.HELP_BACKOFF,
            providers.REVIEW_LOOP,
        ):
            self.upgrade(scope)
        self.runtime = self.root / "inert.pyz"
        self.runtime.write_bytes(b"inert")
        self.coordinator = home.Coordinator(self.record, self.runtime)
        self.coordinator.recorded_checked = True
        self.enterContext(patch.object(home, "_TERMINAL_RECEIPTS", ProbeCache()))
        self.enterContext(patch.object(source_delivery, "_PRESENT_PROBE_ATTEMPTS", ProbeCache()))

    def upgrade(self, scope: str) -> None:
        state = self.record.read_state()
        manifest = maintenance.protected_manifest(state)
        extra = {}
        if scope == maintenance.COURSE_SCOPE:
            extra = dict.fromkeys(maintenance.COURSE_MODULES - manifest.keys(), "b" * 64)
        self.record.append("owner-migrate", "alice", {
            "scope": scope,
            "house": state["house_id"],
            "owner_id": council.OWNER_ID,
            "approval_sha256": maintenance.SOURCES.get(scope, "a" * 64),
            "source_head": self.base,
            "source_sha256": "b" * 64,
            "protected_files": manifest | extra,
            "previous_manifest_sha256": maintenance.fingerprint(manifest),
            "previous_runtime_sha256": "c" * 64,
            "runtime_sha256": "d" * 64,
            "test_output_sha256": "e" * 64,
            "test_count": 1,
        })

    def create_candidate(self, run: str, *, text: str | None = None, finish: bool = True) -> dict:
        model = providers.default(self.record.read_state(), "codex")
        self.record.append("life", life.CONTROLLER,
                           start_data(run, source_head=self.base, agent="codex", model=model))
        room = home_work.room(self.record, self.coordinator.private, run, self.base)
        (room / f"{run}.txt").write_text((text or run) + "\n")
        report = home_work.contribution(
            room, self.base, self.coordinator.private / run / "contribution.json", journal_artifacts={}
        )
        if finish:
            self.record.append("life", life.CONTROLLER, {
                "kind": "run-finish", "run": run, "outcome": "success",
                "exit_code": 0, "usage": {}, "elapsed_seconds": 30,
            })
        return report

    def run_coordinator_queue_review(self, coordinator: home.Coordinator) -> None:
        evidence_waits = {}
        deferred_cache = {}

        def probe_evidence(record, state, run):
            if run not in evidence_waits:
                evidence_waits[run] = source_delivery.review_evidence_wait(record, state, run)
            return evidence_waits[run]

        def scan_deferred(record, state, at):
            return home._cached_deferred(record, state, at, probe_evidence, deferred_cache)

        def discover_pending(private, state, *, skip_unreadable=False):
            return coordinator._discover_pending_contributions(private, state, skip_unreadable=skip_unreadable)

        with source_delivery.queue_review_observers(
            probe_evidence, lambda state: None,
            scan_deferred=scan_deferred, discover_pending=discover_pending,
        ):
            source_delivery.queue_review(coordinator.record, coordinator.private)

    def test_finish_and_recovery_hints_discover_immediately_and_restart_recovers_missed_hint(self):
        # Startup tick on empty queue
        with patch("house.review_discovery.time.monotonic", return_value=100.0):
            self.run_coordinator_queue_review(self.coordinator)
        self.assertEqual(self.coordinator._review_discovery().last_scan_kind, "full")

        # 1) New candidate preserved via Coordinator.finish() -> hinted -> discovered at t=102 without full scan
        model = providers.default(self.record.read_state(), "codex")
        self.record.append("life", life.CONTROLLER,
                           start_data("preserved-1", source_head=self.base, agent="codex", model=model))
        (self.coordinator.private / "preserved-1").mkdir(exist_ok=True)
        room = home_work.room(self.record, self.coordinator.private, "preserved-1", self.base)
        (room / "preserved.txt").write_text("from finish\n")
        with patch("house.home.mailbox_jobs.stop"), patch.object(self.coordinator, "resolve_completed_help"):
            self.coordinator.finish("preserved-1", {"outcome": "success", "exit_code": 0, "usage": {}, "elapsed_seconds": 10})
        with patch("house.review_discovery.time.monotonic", return_value=102.0):
            self.run_coordinator_queue_review(self.coordinator)
        self.assertEqual(self.coordinator._review_discovery().last_scan_kind, "known")
        reqs = self.record.read_state()["life"]["requests"]
        self.assertIn("source-review-preserved-1", reqs)

        # 2) Recovered contribution via Coordinator.recover_missing_review_copy() -> hinted -> discovered at t=104
        rec_start = start_data("recovered-1", source_head=self.base, agent="codex", model=model)
        rec_resident = rec_start["resident"]
        self.record.append("life", life.CONTROLLER, rec_start)
        self.record.append("life", life.CONTROLLER, {"kind": "run-launched", "run": "recovered-1", "pgid": 12345})
        (self.coordinator.private / "recovered-1").mkdir(exist_ok=True)
        rec_room = home_work.room(self.record, self.coordinator.private, "recovered-1", self.base)
        rec_file = rec_room / "recovered.txt"
        rec_file.write_text("from recovery\n")
        self.record.append("arrive", rec_resident, {"name": "Recoverer"})
        self.record.append("task", rec_resident, {
            "task": "recover-work", "title": "Recover work", "description": "Produce recovered.txt",
        })
        self.record.append("claim", rec_resident, {
            "task": "recover-work", "expect": 0, "token": "tok-rec", "seconds": 600,
        })
        from house.files import artifact
        self.record.append("finish", rec_resident, {
            "task": "recover-work", "token": "tok-rec", "result": "Done",
            "artifacts": {"recovered.txt": artifact(rec_room, "recovered.txt")},
        })
        saved = home_work.preserve(self.coordinator.private, "recovered-1", rec_room)
        home.write_private(self.coordinator.private / "recovered-1" / "preservation.json", saved)
        home.write_private(self.coordinator.private / "recovered-1" / "preservation-error.json",
                           {"error": "OSError", "workspace_retained": True})
        self.record.append("life", life.CONTROLLER, {
            "kind": "run-finish", "run": "recovered-1", "outcome": "success",
            "exit_code": 0, "usage": {}, "elapsed_seconds": 10,
        })
        self.coordinator.recover_missing_review_copy()
        refusal = self.coordinator.private / "recovered-1" / "contribution-recovery-refused.json"
        self.assertTrue(
            (self.coordinator.private / "recovered-1" / "contribution.json").is_file(),
            refusal.read_text() if refusal.exists() else "missing contribution.json",
        )
        with patch("house.review_discovery.time.monotonic", return_value=104.0):
            self.run_coordinator_queue_review(self.coordinator)
        self.assertEqual(self.coordinator._review_discovery().last_scan_kind, "known")
        reqs = self.record.read_state()["life"]["requests"]
        self.assertIn("source-review-recovered-1", reqs)

        # 3) Missed hint + coordinator restart -> fresh Coordinator runs startup full scan immediately
        self.create_candidate("missed-after-restart")
        restarted = home.Coordinator(self.record, self.runtime)
        restarted.recorded_checked = True
        with patch("house.review_discovery.time.monotonic", return_value=105.0):
            self.run_coordinator_queue_review(restarted)
        self.assertEqual(restarted._review_discovery().last_scan_kind, "full")
        reqs = self.record.read_state()["life"]["requests"]
        self.assertIn("source-review-missed-after-restart", reqs)

    def test_matched_changing_queue_decisions_match_baseline_and_preserve_expiry_and_stale_closure(self):
        """Compare baseline full-scan queue_review vs bounded-discovery Coordinator on matched changing queues."""

        def run_scenario(*, bounded: bool) -> dict:
            with tempfile.TemporaryDirectory(prefix="matched-change-") as tmp:
                root = Path(tmp)
                box = unittest.TestCase()
                box.root = root
                box.new_repo = lambda name: (
                    (root / name).mkdir(parents=True, exist_ok=True)
                    or subprocess.run(["git", "init", "-q", str(root / name)], check=True, capture_output=True)
                    and None
                ) or (root / name)
                record = projects(box, supervised_owner=True)
                repo = record.root
                record.append("council-wake-authorize", "alice", wake_approval())
                for scope in (
                    maintenance.BACKLOG_SCOPE, maintenance.CONTINUITY_SCOPE,
                    maintenance.PROJECT_WORK_SCOPE, maintenance.DELIVERY_SCOPE,
                    maintenance.HELPER_SCOPE,
                ):
                    migrate(record, scope)
                home_work.git(repo, "-c", "commit.gpgsign=false", "-c", "user.name=Fixture",
                              "-c", "user.email=fixture@local", "commit", "--allow-empty", "-qm", "Fixture")
                base = home_work.git(repo, "rev-parse", "HEAD")
                for scope in (
                    maintenance.COURSE_SCOPE, providers.ROUTES, providers.REVIEW_QUEUE,
                    providers.HELP_BACKOFF, providers.REVIEW_LOOP,
                ):
                    state = record.read_state()
                    manifest = maintenance.protected_manifest(state)
                    extra = dict.fromkeys(maintenance.COURSE_MODULES - manifest.keys(), "b" * 64) if scope == maintenance.COURSE_SCOPE else {}
                    record.append("owner-migrate", "alice", {
                        "scope": scope, "house": state["house_id"], "owner_id": council.OWNER_ID,
                        "approval_sha256": maintenance.SOURCES.get(scope, "a" * 64),
                        "source_head": base, "source_sha256": "b" * 64,
                        "protected_files": manifest | extra,
                        "previous_manifest_sha256": maintenance.fingerprint(manifest),
                        "previous_runtime_sha256": "c" * 64, "runtime_sha256": "d" * 64,
                        "test_output_sha256": "e" * 64, "test_count": 1,
                    })
                runtime = root / "inert.pyz"
                runtime.write_bytes(b"inert")
                coord = home.Coordinator(record, runtime)
                coord.recorded_checked = True
                private = coord.private

                def add_cand(run: str, *, hint: bool = False):
                    model = providers.default(record.read_state(), "codex")
                    record.append("life", life.CONTROLLER,
                                  start_data(run, source_head=base, agent="codex", model=model))
                    room = home_work.room(record, private, run, base)
                    (room / f"{run}.txt").write_text(run + "\n")
                    home_work.contribution(room, base, private / run / "contribution.json", journal_artifacts={})
                    record.append("life", life.CONTROLLER, {
                        "kind": "run-finish", "run": run, "outcome": "success",
                        "exit_code": 0, "usage": {}, "elapsed_seconds": 30,
                    })
                    if hint and bounded:
                        coord._review_discovery().hint_run(run)

                # Initial candidate + one already-terminal run
                add_cand("cand-1")
                add_cand("stale-1")
                # Age stale-1 folder mtime so it will be eligible for 72h stale closure once wall clock advances
                old_wall = time.time() - source_delivery.STALE_REVIEW_SECONDS - 100
                os.utime(private / "stale-1" / "contribution.json", (old_wall, old_wall))

                t_mono = [1000.0]
                t_wall = [time.time()]
                discovered_oob_tick = None

                with (
                    patch.object(home, "_TERMINAL_RECEIPTS", ProbeCache()),
                    patch.object(source_delivery, "_PRESENT_PROBE_ATTEMPTS", ProbeCache()),
                    patch("house.review_discovery.time.monotonic", side_effect=lambda: t_mono[0]),
                    patch("house.home.time.monotonic", side_effect=lambda: t_mono[0]),
                    patch("house.home.time.time", side_effect=lambda: t_wall[0]),
                    patch("house.record.time.time", side_effect=lambda: t_wall[0]),
                    patch("house.source_delivery.time.time", side_effect=lambda: t_wall[0]),
                ):
                    def step():
                        if bounded:
                            self.run_coordinator_queue_review(coord)
                        else:
                            source_delivery.queue_review(record, private)

                    # Tick 0 (t=1000): startup discovers cand-1 and stale-1
                    step()

                    # Assign cand-1 to a reviewer (lease set by life reducer)
                    state = record.read_state()
                    model = providers.default(state, "codex")
                    record.append("life", life.CONTROLLER, start_data(
                        "rev-1", source_head=base, agent="codex", model=model,
                        help_request="source-review-cand-1", mode="review",
                    ))
                    rev1_deadline = record.read_state()["life"]["runs"]["rev-1"]["review"]["deadline"]

                    # Tick 1 (t=1004): new hinted candidate cand-2 arrives
                    t_mono[0] += 4.0
                    t_wall[0] += 4.0
                    add_cand("cand-2", hint=True)
                    step()

                    # Tick 2 (t=1008): out-of-band candidate oob-1 arrives with NO hint
                    t_mono[0] += 4.0
                    t_wall[0] += 4.0
                    add_cand("oob-1", hint=False)
                    step()
                    if "source-review-oob-1" in record.read_state()["life"]["requests"]:
                        discovered_oob_tick = 2

                    # Tick 3 (t=1012, wall past rev1_deadline): rev-1 deadline passed -> must expire on exact tick!
                    t_mono[0] += 4.0
                    t_wall[0] = max(t_wall[0] + 4.0, rev1_deadline + 5.0)
                    step()
                    rev1_expired_at_tick3 = (
                        "expired_at" in record.read_state()["life"]["runs"]["rev-1"]["review"]
                        and record.read_state()["life"]["requests"]["source-review-cand-1"]["status"] == "expired"
                    )

                    # Tick 4 (t=1016): >= 15s monotonic since tick 0 -> audit discovers oob-1 (within 15s + 1 tick!)
                    t_mono[0] += 4.0
                    t_wall[0] += 4.0
                    step()
                    if discovered_oob_tick is None and "source-review-oob-1" in record.read_state()["life"]["requests"]:
                        discovered_oob_tick = 4

                    # Advance wall clock > 72h with an unreviewed stale-2 candidate -> stale closure
                    add_cand("stale-2", hint=True)
                    t_mono[0] += 4.0
                    t_wall[0] += source_delivery.STALE_REVIEW_SECONDS + 100.0
                    step()

                final_state = record.read_state()
                reqs = {
                    k: (v["status"], v.get("review_run"), v.get("resolution"))
                    for k, v in sorted(final_state["life"]["requests"].items())
                }
                return {
                    "requests": reqs,
                    "rev1_expired_at_tick3": rev1_expired_at_tick3,
                    "discovered_oob_tick": discovered_oob_tick,
                    "full_scans": coord._review_discovery().full_scans if bounded else None,
                    "known_scans": coord._review_discovery().known_scans if bounded else None,
                }

        baseline = run_scenario(bounded=False)
        candidate = run_scenario(bounded=True)

        self.assertTrue(baseline["rev1_expired_at_tick3"])
        self.assertTrue(candidate["rev1_expired_at_tick3"])
        self.assertEqual(candidate["requests"], baseline["requests"])
        self.assertEqual(candidate["discovered_oob_tick"], 4)  # discovered at t=1016 (8s after creation, <= 15s+1 tick)
        self.assertLess(candidate["full_scans"], 6)
        self.assertGreater(candidate["known_scans"], 0)

    def test_published_windows_report_discovery_phase_and_compare_before_after(self):
        """Real published windows emit source_review.discovery and compare via CLI."""
        import sys
        from unittest.mock import Mock

        repo_root = Path(__file__).resolve().parents[1]
        compare_script = repo_root / "scripts" / "coordinator_timing_comparison.py"

        def run_windows(*, bounded: bool, runtime_bytes: bytes, label: str):
            with tempfile.TemporaryDirectory(prefix=f"disc-timing-{label}-") as directory:
                base_dir = Path(directory)
                sub_repo = base_dir / "repo"
                home_work.git(base_dir, "clone", "-q", str(self.repo), str(sub_repo))
                home_work.git(sub_repo, "fetch", "-q", str(self.repo),
                              "refs/heads/house-ledger:refs/heads/house-ledger",
                              "refs/house/foundation:refs/house/foundation")
                from house.record import Record
                record = Record(sub_repo)
                runtime = base_dir / f"{label}.pyz"
                runtime.write_bytes(runtime_bytes)
                coord = home.Coordinator(record, runtime)
                coord.recorded_checked = True
                clock = Mock(return_value=1000.0)
                coord._coordinator_timing = coordinator_timing.Timing(clock)

                # Seed 30 completed terminal runs + 1 pending run using 32-hex IDs.
                seeded_runs = []
                for idx in range(30):
                    run_id = f"{idx + 1:032x}"
                    seeded_runs.append(run_id)
                    folder = coord.private / run_id
                    folder.mkdir(parents=True, exist_ok=True)
                    commit = f"{idx + 1:040x}"
                    (folder / "contribution.json").write_text(json.dumps({
                        "status": "pending-review", "commit": commit, "base": self.base,
                        "paths": ["house/home.py"],
                    }))
                    (folder / "integration.json").write_text(json.dumps({
                        "run": run_id, "contribution": commit, "status": "integrated",
                    }))
                pending_run = "f" * 32
                seeded_runs.append(pending_run)
                pending_folder = coord.private / pending_run
                pending_folder.mkdir(parents=True, exist_ok=True)
                (pending_folder / "contribution.json").write_text(json.dumps({
                    "status": "pending-review", "commit": "a" * 40, "base": self.base,
                    "paths": ["house/home.py"],
                }))

                real_scan_all = review_discovery.scan_all_runs

                def paced_scan_all(*args, **kwargs):
                    res = real_scan_all(*args, **kwargs)
                    # Model the ~15ms cost of a multi-thousand-directory full scan
                    # so parallel test-runner I/O jitter cannot mask full vs known scans.
                    time.sleep(0.015)
                    return res

                def do_tick(wall_at: float):
                    clock.return_value = wall_at
                    disc = coord._review_discovery()
                    if not bounded:
                        disc.hint_full_scan()
                    elif disc._last_full_scan is not None:
                        disc._last_full_scan -= 4.0
                    with (patch.object(review_discovery, "scan_all_runs", side_effect=paced_scan_all),
                          patch.object(coord, "reap", return_value=[]),
                          patch.object(coord, "resolve_completed_help"),
                          patch.object(coord, "renovate", return_value=False),
                          patch.object(coord, "observe_allowance"),
                          patch.object(coord, "disk_low", return_value=True),
                          patch.object(coord, "swap_high"),
                          patch.object(coord, "poll_action_workers"),
                          patch("house.study_copy_command.retire")):
                        coord.tick(start=True, poll=False)

                # Warm up the startup scan, then produce two steady-state 1-hour windows
                # (12 ticks each, 4s simulated audit spacing while keeping real monotonic
                # elapsed timing for service_trace).
                with patch.object(home, "_TERMINAL_RECEIPTS", ProbeCache()):
                    do_tick(900.0)
                    coord._coordinator_timing = coordinator_timing.Timing(clock)
                    for window_idx in range(2):
                        start_wall = 1000.0 + window_idx * 3600.0
                        for tick_idx in range(11):
                            do_tick(start_wall + tick_idx * 100.0)
                        do_tick(start_wall + 3600.0)

                # Inspect last saved private trace for parent/child shape and redaction.
                trace_files = sorted(coord.private.glob("coordinator-phases-*.json"))
                self.assertTrue(trace_files)
                trace_payload = json.loads(trace_files[-1].read_text())
                by_id = {s["id"]: s for s in trace_payload["spans"]}
                disc_spans = [s for s in trace_payload["spans"] if s["phase"] == "source_review.discovery"]
                self.assertEqual(len(disc_spans), 1)
                self.assertEqual(by_id[disc_spans[0]["parent"]]["phase"], "source_review")
                self.assertNotIn("run", disc_spans[0])

                events = record.read()[1]
                timing_events = [
                    dict(e, sequence=seq)
                    for seq, e in enumerate(events, 1)
                    if e["op"] == "say" and e["data"]["text"].startswith(coordinator_timing.PREFIX)
                ]
                self.assertEqual(len(timing_events), 2)
                for ev in timing_events:
                    text = ev["data"]["text"]
                    for rid in (seeded_runs[0], seeded_runs[-2], pending_run):
                        self.assertNotIn(rid, text)
                    payload = json.loads(text.removeprefix(coordinator_timing.PREFIX))
                    self.assertIn("source_review.discovery", payload["phases"])
                    disc = payload["phases"]["source_review.discovery"]
                    sr = payload["phases"]["source_review"]
                    self.assertEqual(disc["failed"], 0)
                    self.assertEqual(disc["count"], sr["count"])
                    self.assertLessEqual(disc["total_seconds"], sr["total_seconds"])
                return timing_events, coord._service_trace_runtime_sha256

        before_events, before_sha = run_windows(bounded=False, runtime_bytes=b"before-runtime", label="before")
        after_events, after_sha = run_windows(bounded=True, runtime_bytes=b"after-runtime", label="after")

        # Give after_events non-overlapping sequence numbers as in a live upgrade.
        max_before_seq = max(e["sequence"] for e in before_events)
        shifted_after = []
        for idx, ev in enumerate(after_events, 1):
            shifted = dict(ev)
            shifted["sequence"] = max_before_seq + idx
            shifted_after.append(shifted)

        with tempfile.TemporaryDirectory(prefix="disc-compare-") as directory:
            before_file = Path(directory) / "before.json"
            after_file = Path(directory) / "after.json"
            before_file.write_text(json.dumps(before_events))
            after_file.write_text(json.dumps(shifted_after))
            result = subprocess.run(
                [sys.executable, str(compare_script), "compare",
                 "--before", str(before_file), "--after", str(after_file),
                 "--before-runtime", before_sha, "--after-runtime", after_sha,
                 "--json"],
                capture_output=True, text=True, check=False, timeout=60,
            )
            self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
            report = json.loads(result.stdout)
            self.assertEqual(report["status"], "pass")
            self.assertTrue(report["matched_strata"], report)
            for stratum in report["matched_strata"]:
                self.assertEqual(stratum["before"]["discovery"]["windows"], 2)
                self.assertEqual(stratum["after"]["discovery"]["windows"], 2)
                self.assertIsNotNone(stratum["discovery_reduction_pct"])
                self.assertGreaterEqual(stratum["discovery_reduction_pct"], 50.0)

    def test_discovery_progress_skips_worker_polling_and_sets_cooldown_after_sweep(self):
        # Seed > PROGRESS_STRIDE directories so scan_all_runs invokes on_progress.
        total = review_discovery.PROGRESS_STRIDE + 5
        for idx in range(total):
            (self.coordinator.private / f"{idx:032x}").mkdir(exist_ok=True)
        self.coordinator.running["a" * 32] = home.Running(
            process=None, run="a" * 32, last_activity=0.0, sizes=(0, 0), pgid=0,
        )
        self.coordinator.next_light_mailbox = 0.0
        mono = [100.0]

        def slow_light_service(*args, **kwargs):
            # Sweep takes 3.0s (> LIGHT_MAILBOX_INTERVAL=2s).
            mono[0] += 3.0

        with (patch.object(home.time, "monotonic", side_effect=lambda: mono[0]),
              patch.object(self.coordinator, "poll_action_workers") as poll_workers,
              patch.object(home.mailbox, "service", side_effect=slow_light_service) as svc):
            self.coordinator._discover_pending_contributions(self.coordinator.private, {})
            # Mid-scan progress must NOT poll action workers.
            poll_workers.assert_not_called()
            # Light sweep ran once during the scan, and cooldown starts AFTER sweep completion (103 + 2 = 105).
            self.assertEqual(svc.call_count, 1)
            self.assertGreaterEqual(self.coordinator.next_light_mailbox, 105.0)
            # Calling again 1s after sweep completion (t=104) must respect the cooldown.
            mono[0] = 104.0
            self.coordinator.service_light_mailboxes(poll_workers=False)
            self.assertEqual(svc.call_count, 1)


if __name__ == "__main__":
    unittest.main()
