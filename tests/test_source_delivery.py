"""Real disposable Git remotes: publish accepted SHA only and recover lost receipts."""
import fcntl
import json
import subprocess
import unittest
from unittest.mock import patch

from house import source_delivery as delivery
from house.home_work import contribution, git, room
from house.life import CONTROLLER
from house.record import Record
from house.review_probe_cache import ProbeCache
from tests.support import HouseCase


class SourceDeliveryTests(HouseCase):
    def setUp(self):
        super().setUp()
        self.record.append("arrive", "watch-keeper", {"name": "Clock"})
        git(self.repo, "symbolic-ref", "HEAD", "refs/heads/main")
        self.base = self.commit("base")
        self.remote = self.root / "remote.git"
        git(self.repo, "init", "--bare", str(self.remote))
        git(self.repo, "remote", "add", "origin", str(self.remote))
        git(self.repo, "push", "origin", "main")
        self.private = self.record.common / "house-home"
        (self.private / "one").mkdir(parents=True)
        self.record.append("life", "watch-keeper", {"kind": "run-start", "run": "one",
            "resident": "writer", "agent": "codex", "model": "gpt-6.1-sol", "source_head": self.base,
            "workspace": "residents/one", "policy_revision": "fixture", "mode": "work"})
        self.record.append("arrive", "writer", {"name": "Writer"})
        self.record.append("life", "watch-keeper", {"kind": "run-finish", "run": "one",
            "outcome": "success", "exit_code": 0, "usage": {}, "elapsed_seconds": 1})
        self.accepted = self.commit("accepted")
        self.report = {"run": "one", "actor": "alice", "status": "integrated",
            "contribution": self.accepted, "candidate_head": self.accepted, "test_exit": 0}
        (self.private / "one/contribution.json").write_text(json.dumps({"commit": self.accepted}))
        self.receipt()
        # Only activation and the approved remote location are substituted.
        # All Git transport, ancestry, writer locks and journal receipts are real.
        for name, value in (("enabled", True), ("approved_remote", "disposable-fixture")):
            helper = patch("house.source_delivery." + name, return_value=value)
            helper.start(); self.addCleanup(helper.stop)

    def commit(self, text):
        (self.repo / "document.txt").write_text(text)
        git(self.repo, "add", "document.txt")
        git(self.repo, "-c", "commit.gpgsign=false", "-c", "user.name=Test",
            "-c", "user.email=test@local", "commit", "-m", text)
        return git(self.repo, "rev-parse", "HEAD")

    def receipt(self):
        (self.private / "one/integration.json").write_text(json.dumps(self.report))

    def remote_head(self):
        return git(self.repo, "ls-remote", "origin", "refs/heads/main").split()[0]

    def test_sweep_records_due_leases_alongside_an_old_review_without_a_deadline(self):
        now = self.record.read_state()["at"] + 1
        with patch("house.record.time.time", side_effect=lambda: now):
            for reviewer, lease in (("legacy", None), ("leased-one", 60), ("leased-two", 60)):
                self.record.append("life", "alice", {"kind": "help", "request": reviewer,
                                                     "review_run": "one", "reason": "Review source"})
                admission = {"kind": "run-start", "run": reviewer, "resident": "resident-" + reviewer,
                             "agent": "codex", "model": "gpt-6.1-sol", "source_head": self.base,
                             "workspace": "residents/" + reviewer, "policy_revision": "fixture",
                             "mode": "review", "help_request": reviewer}
                if lease is not None:
                    admission["review_lease_seconds"] = lease
                self.record.append("life", CONTROLLER, admission)

            now += 59
            self.assertEqual(delivery.sweep_expired_reviews(self.record, self.private), 0)
            now += 1
            read_state = self.record.read_state

            def state_with_target_only_review():
                state = read_state()
                legacy = state["life"]["runs"]["legacy"]
                self.assertNotIn("review", legacy)  # Ordinary legacy replay has no review object.
                legacy["review"] = {"target": "one"}  # Also tolerate a partial snapshot.
                return state

            with patch.object(self.record, "read_state", side_effect=state_with_target_only_review):
                self.assertEqual(delivery.sweep_expired_reviews(self.record, self.private), 2)
                self.assertEqual(delivery.sweep_expired_reviews(self.record, self.private), 0)

        state, events, _ = Record(self.repo).read()
        self.assertEqual(state["life"]["requests"]["legacy"]["status"], "assigned")
        for reviewer in ("leased-one", "leased-two"):
            self.assertEqual(state["life"]["requests"][reviewer]["status"], "expired")
            self.assertEqual(state["life"]["runs"][reviewer]["review"]["expired_at"], now)
        self.assertEqual([event["data"]["run"] for event in events if event["op"] == "life"
                          and event["data"]["kind"] == "review-expired"], ["leased-one", "leased-two"])

    def test_never_taken_help_older_than_48h_leaves_pending_slot(self):
        # A pending review_run help with no review_assignment is never swept;
        # queue_review must close it out of the pending slot after 48 hours.
        now = self.record.read_state()["at"]
        self.record.append("life", "alice", {"kind": "help", "request": "stale-review",
                                             "review_run": "one", "reason": "Review source"})
        state = self.record.read_state()
        self.assertEqual(state["life"]["requests"]["stale-review"]["status"], "pending")
        self.assertNotIn("review_assignment", state["life"]["requests"]["stale-review"])
        self.assertTrue(delivery.under_review(state["life"]["requests"], "one"))
        # Too young: not closed.
        self.assertEqual(delivery.close_never_taken_reviews(self.record, state), 0)
        # Simulate 48+ hours having passed by ageing the request.
        aged = self.record.read_state()
        aged["life"]["requests"]["stale-review"]["at"] = now - 49 * 3600
        self.assertEqual(delivery.close_never_taken_reviews(self.record, aged), 1)
        # Idempotent replay: second call sees the request already resolved.
        self.assertEqual(delivery.close_never_taken_reviews(self.record, self.record.read_state()), 0)
        after = self.record.read_state()
        self.assertEqual(after["life"]["requests"]["stale-review"]["status"], "resolved")
        self.assertFalse(delivery.under_review(after["life"]["requests"], "one"))
        # The contribution is never deleted.
        self.assertTrue((self.private / "one/contribution.json").exists())

    def test_never_taken_close_skips_assigned_and_actively_reviewed(self):
        now = self.record.read_state()["at"]
        self.record.append("life", "alice", {"kind": "help", "request": "old-pending",
                                             "review_run": "one", "reason": "Review source"})
        # An assigned request (has review_assignment) is never closed here.
        self.record.append("life", "alice", {"kind": "help", "request": "assigned-review",
                                             "review_run": "one", "reason": "Review source"})
        admission = {"kind": "run-start", "run": "assigned-review", "resident": "resident-assigned",
                     "agent": "codex", "model": "gpt-6.1-sol", "source_head": self.base,
                     "workspace": "residents/assigned-review", "policy_revision": "fixture",
                     "mode": "review", "help_request": "assigned-review", "review_lease_seconds": 3600}
        self.record.append("life", CONTROLLER, admission)
        aged = self.record.read_state()
        aged["life"]["requests"]["old-pending"]["at"] = now - 49 * 3600
        aged["life"]["requests"]["assigned-review"]["at"] = now - 49 * 3600
        # One active reviewer covers the target, so even the pending one stays.
        self.assertEqual(delivery.close_never_taken_reviews(self.record, aged), 0)
        after = self.record.read_state()
        self.assertEqual(after["life"]["requests"]["old-pending"]["status"], "pending")
        self.assertEqual(after["life"]["requests"]["assigned-review"]["status"], "assigned")

    def waiting_contribution(self, run, content, *, requested=True):
        if run == "one":
            (self.private / run / "integration.json").unlink()
        else:
            self.record.append("life", CONTROLLER, {"kind": "run-start", "run": run,
                "resident": "author-" + run, "agent": "codex", "model": "gpt-6.1-sol",
                "source_head": self.base, "workspace": "residents/" + run,
                "policy_revision": "fixture", "mode": "work"})
            self.record.append("arrive", "author-" + run, {"name": "Author"})
            (self.private / run).mkdir()
        workspace = room(self.record, self.private, run, self.base)
        (workspace / "document.txt").write_text(content)
        path = self.private / run / "contribution.json"
        contribution(workspace, self.base, path, journal_artifacts={})
        if run != "one":
            self.record.append("life", CONTROLLER, {"kind": "run-finish", "run": run,
                "outcome": "success", "exit_code": 0, "usage": {}, "elapsed_seconds": 1})
        if requested:
            self.record.append("life", CONTROLLER, {"kind": "help", "request": "source-review-" + run,
                "review_run": run, "reason": "Review source"})
        report = json.loads(path.read_text())
        return {"run": run, "commit": report["commit"], "paths": report["paths"]}

    def test_queued_review_explains_direct_prose_publication_and_receipt_reuse(self):
        self.waiting_contribution("one", "accepted")
        self.waiting_contribution("two", "different", requested=False)
        with (patch("house.providers.review_queue_changed", return_value=True),
              patch("house.staffing.review_slots", return_value=1)):
            with patch.object(delivery, "close_pending_present_review", return_value=False):
                delivery.queue_review(self.record, self.private)
            delivery.queue_review(self.record, self.private)
        requests = self.record.read_state()["life"]["requests"]
        reason = requests["source-review-two"]["reason"]
        self.assertIn("all changes are new Markdown task reports in evidence/native-residents/, "
                      "run integrate two --publish directly", reason)
        self.assertIn("A task report under evidence/native-residents/ is that task's finish artifact and is "
                      "never listed in docs/README.md", reason)
        self.assertIn("only a new lasting document under docs/ needs an index line there", reason)
        self.assertIn("The worker applies its usual acceptance checks", reason)
        self.assertIn("For other acceptable changes, run integrate two first to test and seal "
                      "a verification receipt", reason)
        self.assertIn("After a passing reviewed result, run integrate two --publish", reason)
        self.assertIn("Publication reuses the sealed receipt", reason)
        self.assertIn("If publication runs the full checks again, record its verification note", reason)

    def test_old_run_gets_a_full_review_window_after_its_copy_is_recovered(self):
        for run in ("one", "recent-copy", "old-copy"):
            self.waiting_contribution(run, run, requested=False)
        now = delivery.time.time() + delivery.STALE_REVIEW_SECONDS + 10
        cutoff = now - delivery.STALE_REVIEW_SECONDS
        for run, recovered_at in (("recent-copy", cutoff), ("old-copy", cutoff - 1)):
            path = self.private / run / "contribution.json"
            report = json.loads(path.read_text())
            report["recovered_at"] = recovered_at
            path.write_text(json.dumps(report))

        with (patch("house.providers.review_queue_changed", return_value=True),
              patch("house.staffing.review_slots", return_value=1),
              patch("house.source_delivery.time.time", return_value=now)):
            delivery.queue_review(self.record, self.private)

        for run in ("one", "old-copy"):
            self.assertEqual(delivery.review_result(self.private, run)["reason"], delivery.STALE_REASON)
        self.assertIsNone(delivery.review_result(self.private, "recent-copy"))
        requests = self.record.read_state()["life"]["requests"]
        self.assertEqual(requests["source-review-recent-copy"]["status"], "pending")

    def test_pending_present_review_frees_a_full_slot(self):
        present = self.waiting_contribution("one", "accepted")
        waiting = self.waiting_contribution("two", "different", requested=False)
        self.assertNotEqual(present["commit"], self.accepted)
        with (patch("house.providers.review_queue_changed", return_value=True),
              patch("house.staffing.review_slots", return_value=1)):
            with patch.object(delivery, "close_pending_present_review", return_value=False):
                delivery.queue_review(self.record, self.private)
            self.assertNotIn("source-review-two", self.record.read_state()["life"]["requests"])
            delivery.queue_review(self.record, self.private)
        requests = self.record.read_state()["life"]["requests"]
        self.assertEqual(requests["source-review-one"]["resolution"], delivery.ALREADY_IN_MAIN)
        self.assertEqual(requests["source-review-two"]["status"], "pending")
        self.assertEqual(delivery.review_result(self.private, "one")["contribution"], present["commit"])
        self.assertIsNone(delivery.review_result(self.private, waiting["run"]))

    def test_pending_present_review_rechecks_assignment_during_closure(self):
        candidate = self.waiting_contribution("one", "accepted")
        state = self.record.read_state()
        unchanged_main = delivery.unchanged_main

        def assign_after_preview(*args, **kwargs):
            result = unchanged_main(*args, **kwargs)
            self.assertEqual(result, self.accepted)
            self.record.append("life", CONTROLLER, {"kind": "run-start", "run": "reviewer",
                "resident": "reviewer-resident", "agent": "codex", "model": "gpt-6.1-sol",
                "source_head": self.accepted, "workspace": "residents/reviewer",
                "policy_revision": "fixture", "mode": "review", "help_request": "source-review-one",
                "review_lease_seconds": 3600})
            return result

        with patch.object(delivery, "unchanged_main", side_effect=assign_after_preview):
            self.assertFalse(delivery.close_pending_present_review(self.record, self.private, state, [candidate]))
        request = self.record.read_state()["life"]["requests"]["source-review-one"]
        self.assertEqual(request["status"], "assigned")
        self.assertIsNone(delivery.review_result(self.private, "one"))
        self.record.append("life", CONTROLLER, {"kind": "run-finish", "run": "reviewer",
            "outcome": "interrupted", "exit_code": None, "usage": {}, "elapsed_seconds": 1})
        state = self.record.read_state()
        request = state["life"]["requests"]["source-review-one"]
        self.assertEqual((request["status"], request["review_assignment"]), ("pending", "reviewer"))
        with patch.object(delivery, "unchanged_main") as probe:
            self.assertFalse(delivery.close_pending_present_review(self.record, self.private, state, [candidate]))
        probe.assert_not_called()

    def test_pending_present_review_requeues_if_main_moves_after_resolution(self):
        candidate = self.waiting_contribution("one", "accepted")
        state = self.record.read_state()
        with patch.object(delivery, "close_review"):
            self.assertTrue(delivery.close_pending_present_review(self.record, self.private, state, [candidate]))
        self.assertIsNone(delivery.review_result(self.private, "one"))
        self.commit("base")
        with (patch("house.providers.review_queue_changed", return_value=True),
              patch("house.staffing.review_slots", return_value=1)):
            delivery.queue_review(self.record, self.private)
        requests = self.record.read_state()["life"]["requests"]
        retries = [item for key, item in requests.items() if key.startswith(delivery.REVIEW_RETRY_PREFIX)]
        self.assertEqual([(item["review_run"], item["status"]) for item in retries], [("one", "pending")])
        self.assertIsNone(delivery.review_result(self.private, "one"))

    def test_pending_present_review_bounds_probes_and_preserves_unreadable_source(self):
        unreadable = self.waiting_contribution("one", "different")
        path = self.private / "one/contribution.json"
        report = json.loads(path.read_text())
        path.write_text(json.dumps(report | {"base": self.accepted}))
        present = self.waiting_contribution("two", "accepted")
        state = self.record.read_state()
        with (patch.object(delivery, "_PRESENT_PROBE_ATTEMPTS", ProbeCache()),
              patch.object(delivery, "unchanged_main", wraps=delivery.unchanged_main) as probe):
            self.assertFalse(delivery.close_pending_present_review(self.record, self.private, state,
                                                                   [unreadable, present]))
            self.assertEqual(probe.call_count, 1)
            self.assertTrue(delivery.close_pending_present_review(self.record, self.private, state,
                                                                  [unreadable, present]))
            self.assertEqual(probe.call_count, 2)
        requests = self.record.read_state()["life"]["requests"]
        self.assertEqual(requests["source-review-one"]["status"], "pending")
        self.assertEqual(requests["source-review-two"]["status"], "resolved")

    def test_pending_integrated_review_reuses_the_terminal_receipt(self):
        self.record.append("life", CONTROLLER, {"kind": "help", "request": "source-review-one",
            "review_run": "one", "reason": "Review source"})
        state = self.record.read_state()
        with patch.object(delivery, "unchanged_main") as probe:
            self.assertTrue(delivery.close_pending_present_review(self.record, self.private, state, []))
        probe.assert_not_called()
        request = self.record.read_state()["life"]["requests"]["source-review-one"]
        self.assertEqual(request["resolution"], delivery.ALREADY_IN_MAIN)
        self.assertEqual(delivery.review_result(self.private, "one"), self.report)

    def test_only_accepted_commit_pushed_dirty_work_preserved_and_retry_is_local(self):
        later = self.commit("unreviewed")
        (self.repo / "document.txt").write_text("unfinished")
        result = delivery.deliver(self.record, self.private)
        self.assertEqual(result["commit"], self.accepted)
        self.assertEqual(self.remote_head(), self.accepted)
        self.assertEqual(git(self.repo, "rev-parse", "HEAD"), later)
        self.assertEqual((self.repo / "document.txt").read_text(), "unfinished")
        head = self.record.read()[2]
        # A delivered receipt needs no accessible network on replay.
        git(self.repo, "remote", "remove", "origin")
        self.assertTrue(delivery.deliver(self.record, self.private)["already_recorded"])
        self.assertEqual(self.record.read()[2], head)

    def test_push_succeeded_but_receipt_lost_retries_without_duplicate_event(self):
        with patch.object(self.record, "append", side_effect=OSError("lost receipt")):
            with self.assertRaisesRegex(OSError, "lost receipt"):
                delivery.deliver(self.record, self.private)
        self.assertEqual(self.remote_head(), self.accepted)
        delivery.deliver(self.record, self.private)
        delivery.deliver(self.record, self.private)
        receipts = [e for e in self.record.read()[1] if e["id"] == "source-delivered-" + self.accepted]
        self.assertEqual(len(receipts), 1)

    def test_remote_divergence_preserves_both_histories(self):
        fork = self.root / "fork"
        git(self.repo, "clone", str(self.remote), str(fork))
        git(fork, "checkout", "main")
        (fork / "other.txt").write_text("remote work")
        git(fork, "add", "other.txt")
        git(fork, "-c", "commit.gpgsign=false", "-c", "user.name=Test", "-c",
            "user.email=test@local", "commit", "-m", "Independent remote work")
        git(fork, "push", "origin", "main")
        remote = self.remote_head()
        git(self.repo, "fetch", "origin", "main")
        with self.assertRaisesRegex(ValueError, "diverged"):
            delivery.deliver(self.record, self.private)
        self.assertEqual(self.remote_head(), remote)
        self.assertEqual(git(self.repo, "rev-parse", "HEAD"), self.accepted)

    def test_bad_acceptance_and_concurrent_integration_cannot_publish(self):
        good = self.report.copy()
        for changes in ({"actor": "writer"}, {"test_exit": 1}, {"candidate_head": self.base}):
            self.report = good | changes; self.receipt()
            with self.assertRaises(ValueError):
                delivery.deliver(self.record, self.private)
            self.assertEqual(self.remote_head(), self.base)
        self.report = good; self.receipt()
        with (self.private / "integration.lock").open("a+b") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with self.assertRaises(BlockingIOError):
                delivery.deliver(self.record, self.private)
        self.assertEqual(self.remote_head(), self.base)

    def test_failed_push_does_not_record_delivery_and_later_retry_succeeds(self):
        hook = self.remote / "hooks/pre-receive"
        hook.write_text("#!/bin/sh\nexit 1\n"); hook.chmod(0o700)
        with self.assertRaises(subprocess.CalledProcessError):
            delivery.deliver(self.record, self.private)
        self.assertNotIn("source-delivered-" + self.accepted, self.record.read()[0]["receipts"])
        self.assertEqual(self.remote_head(), self.base)
        hook.unlink()
        delivery.deliver(self.record, self.private)
        self.assertEqual(self.remote_head(), self.accepted)

    def test_newer_acceptance_is_not_blocked_by_old_receipt_format(self):
        state = self.record.read()[0]
        state["life"]["runs"]["historical"] = dict(state["life"]["runs"]["one"])
        path = self.private / "historical"; path.mkdir()
        (path / "contribution.json").write_text(json.dumps({"commit": self.base}))
        old = dict(self.report, run="historical", contribution=self.base, candidate_head=self.base)
        old.pop("test_exit")
        (path / "integration.json").write_text(json.dumps(old))
        self.assertEqual(delivery.accepted_target(self.record, self.private, state), self.accepted)

    def test_index_cache_preserves_selection_and_retry(self):
        # Selection ordering survives the index: newest acceptance (oldest in history) wins, and a hit skips rev-list.
        state = self.record.read_state()
        self.assertEqual(delivery.accepted_target(self.record, self.private, state), self.accepted)
        self.assertTrue((self.private / delivery.DELIVERY_INDEX_NAME).exists())
        calls = []
        real_git = delivery.git

        def counting(root, *args):
            if args and args[0] == "rev-list":
                calls.append("rev-list")
            return real_git(root, *args)

        with patch.object(delivery, "git", side_effect=counting):
            self.assertEqual(delivery.accepted_target(self.record, self.private, state), self.accepted)
        self.assertEqual(calls, [])  # Unchanged poll: no full history walk.
        # Retry after a failed push still targets the same SHA through the index.
        hook = self.remote / "hooks/pre-receive"
        hook.write_text("#!/bin/sh\nexit 1\n"); hook.chmod(0o700)
        with self.assertRaises(subprocess.CalledProcessError):
            delivery.deliver(self.record, self.private)
        self.assertNotIn("source-delivered-" + self.accepted, self.record.read()[0]["receipts"])
        hook.unlink()
        delivery.deliver(self.record, self.private)
        self.assertEqual(self.remote_head(), self.accepted)

    def test_index_cold_restart_new_acceptance_and_stale_state(self):
        state = self.record.read_state()
        # Cold start: no index file falls back to a full scan with identical result.
        (self.private / delivery.DELIVERY_INDEX_NAME).unlink(missing_ok=True)
        self.assertEqual(delivery.accepted_target(self.record, self.private, state), self.accepted)
        # Restart: a fresh load from disk still hits and returns the same target.
        self.assertEqual(delivery.accepted_target(self.record, self.private, state), self.accepted)
        # New acceptance: a newer integrated run becomes the target.
        newer = self.commit("newer-accepted")
        self.record.append("life", CONTROLLER, {"kind": "run-start", "run": "two",
            "resident": "author-two", "agent": "codex", "model": "gpt-6.1-sol",
            "source_head": self.accepted, "workspace": "residents/two",
            "policy_revision": "fixture", "mode": "work"})
        self.record.append("arrive", "author-two", {"name": "Author Two"})
        (self.private / "two").mkdir()
        (self.private / "two/contribution.json").write_text(json.dumps({"commit": newer}))
        self.record.append("life", CONTROLLER, {"kind": "run-finish", "run": "two",
            "outcome": "success", "exit_code": 0, "usage": {}, "elapsed_seconds": 1})
        # Peer reviewer distinct from author, tested on newer head.
        (self.private / "two/integration.json").write_text(json.dumps(
            {"run": "two", "actor": "alice", "status": "integrated", "contribution": newer,
             "candidate_head": newer, "test_exit": 0}))
        new_state = self.record.read_state()
        self.assertEqual(delivery.accepted_target(self.record, self.private, new_state), newer)
        # Stale state: corrupt index head forces a full recompute with the same answer.
        index_path = self.private / delivery.DELIVERY_INDEX_NAME
        index = json.loads(index_path.read_text())
        index["main_head"] = "0" * 40
        index_path.write_text(json.dumps(index))
        self.assertEqual(delivery.accepted_target(self.record, self.private, new_state), newer)
        # Missing index again after deletion recomputes correctly.
        index_path.unlink()
        self.assertEqual(delivery.accepted_target(self.record, self.private, new_state), newer)
        self.assertTrue(index_path.exists())


class RemoteValidationTests(HouseCase):
    def test_only_single_approved_fetch_and_push_url(self):
        git(self.repo, "remote", "add", "origin", "https://github.com/Someblueman/emberhall.git")
        self.assertEqual(delivery.approved_remote(self.repo), "Someblueman/emberhall")
        git(self.repo, "config", "remote.origin.pushurl", "/tmp/unapproved")
        with self.assertRaisesRegex(ValueError, "approved repository"):
            delivery.approved_remote(self.repo)
        git(self.repo, "config", "remote.origin.pushurl", "https://github.com/Someblueman/emberhall.git")
        git(self.repo, "config", "--add", "remote.origin.pushurl", "https://github.com/Someblueman/emberhall.git")
        with self.assertRaisesRegex(ValueError, "approved repository"):
            delivery.approved_remote(self.repo)
