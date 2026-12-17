"""Finished rooms and integration checkouts are removed only when nothing still needs them."""
import fcntl
import threading
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from house import home, home_work, housekeeping, maintenance, providers, source_delivery
from house.life import CONTROLLER

NOW = 1_000_000.0


def git(root, *args, data=None):
    return subprocess.run(["git", "-C", str(root), "-c", "user.name=T", "-c", "user.email=t@local",
                           "-c", "commit.gpgsign=false", *args], input=data, capture_output=True, check=True,
                          text=True).stdout.strip()


class HousekeepingTests(unittest.TestCase):
    def setUp(self):
        self.base = Path(tempfile.mkdtemp(prefix="housekeeping-"))
        self.addCleanup(lambda: self.base.exists() and housekeeping._remove(self.base))
        self.root = self.base / "house"
        self.root.mkdir()
        git(self.root, "init", "-q", "-b", "main")
        (self.root / "a.txt").write_text("a\n")
        git(self.root, "add", "-A"); git(self.root, "commit", "-qm", "base")
        self.head = git(self.root, "rev-parse", "HEAD")
        self.private = self.root / ".git/house-home"
        (self.private / "jobs").mkdir(parents=True)
        self.runs = {}
        self.migrations = {}
        self.requests = {}
        self.notices = {}
        test = self

        class FakeRecord:
            root = test.root
            common = test.root / ".git"

            def read(self):
                return {"life": {"runs": test.runs, "requests": test.requests},
                        "maintenance": {"migrations": test.migrations}}, [], "h"

            def read_state(self):
                return self.read()[0]

            def append(self, op, actor, data, request, *, check=None):
                if op == "life":
                    test.requests[request] = dict(data, resident=actor, status="pending")
                elif op == "say":
                    notice = (actor, data["text"])
                    if request in test.notices:
                        assert test.notices[request] == notice
                    else:
                        if check is not None:
                            check(self.read()[0])
                        test.notices[request] = notice
        self.record = FakeRecord()
        patcher = patch.object(housekeeping, "workspace_path",
                               side_effect=lambda record, run, state: self.root / ".house-residents" / run)
        patcher.start(); self.addCleanup(patcher.stop)
        disk = patch.object(housekeeping.shutil, "disk_usage", return_value=SimpleNamespace(free=0))
        disk.start(); self.addCleanup(disk.stop)

    def room(self, run, *, ended=NOW - 7200, preserved=True, contribution=None, receipt=None, commit=False):
        path = self.root / ".house-residents" / run
        subprocess.run(["git", "clone", "-q", "--no-local", str(self.root), str(path)], check=True)
        if commit:
            (path / "b.txt").write_text("resident work\n")
            git(path, "add", "-A"); git(path, "commit", "-qm", "work")
        os.chmod(path / ".git/objects", 0o500)  # Git leaves read-only pieces behind.
        folder = self.private / run
        folder.mkdir()
        if preserved:
            (folder / "preservation.json").write_text("{}")
        if contribution:
            (folder / "contribution.json").write_text(json.dumps(contribution))
        if receipt:
            (folder / "integration.json").write_text(json.dumps(receipt))
        self.runs[run] = {"status": "completed", "ended_at": ended, "source_head": self.head}
        return path

    def sweep(self, *, now=NOW, **kwargs):
        return housekeeping.sweep(self.record, self.private, now=now, **kwargs)

    def pending(self, run, *, retained):
        room = self.room(run, commit=True)
        path = self.private / run / "contribution.json"
        report = home_work.contribution(room, self.head, path, journal_artifacts={})
        archive = path.parent / ("source-" + report["commit"] + ".git")
        if not retained:
            shutil.rmtree(archive)
            report.pop("retained_source")
            path.write_text(json.dumps(report))
        return room, path, archive

    def queue_reviews(self):
        with patch.object(source_delivery.time, "time", return_value=NOW):
            source_delivery.queue_review(self.record, self.private)

    def test_queue_identifies_recovered_copy_in_existing_review_request(self):
        self.migrations.update({maintenance.DELIVERY_SCOPE: {}, providers.ROUTES: {}, providers.REVIEW_QUEUE: {}})
        _, path, _ = self.pending("recovered", retained=True)
        report = json.loads(path.read_text())
        report["recovered_at"] = NOW - 0.5
        path.write_text(json.dumps(report))
        self.runs["recovered"].update(ended_at=NOW - 80 * 3600, ended_sequence=1)
        self.pending("ordinary", retained=True)
        self.runs["ordinary"]["ended_sequence"] = 2

        self.queue_reviews()
        ordinary = self.requests.pop("source-review-ordinary")
        self.queue_reviews()

        self.assertTrue(ordinary["reason"].startswith("Independently review stopped contribution"))
        self.assertTrue(self.requests["source-review-recovered"]["reason"].startswith(
            f"Recovered review copy published at Unix time {NOW - 0.5}. "))
        self.assertEqual({}, self.notices)

    def test_stale_review_releases_a_legacy_room_after_migration(self):
        self.migrations.update({maintenance.DELIVERY_SCOPE: {}, providers.ROUTES: {}})
        rooms = {}
        for sequence, (run, hours) in enumerate((("in-review", 73), ("old", 73), ("recent", 71)), 1):
            rooms[run], _, _ = self.pending(run, retained=False)
            self.runs[run].update(ended_at=NOW - hours * 3600, ended_sequence=sequence)

        self.requests["resident-review"] = {"review_run": "in-review", "status": "assigned", "resident": "alice"}
        full = {f"review-{n}": {"review_run": f"another-{n}", "status": "pending", "resident": CONTROLLER}
                for n in range(8)}
        self.requests.update(full)
        self.queue_reviews()
        self.assertEqual({}, self.notices)
        self.assertEqual([], self.sweep(apply=True)["rooms"])

        self.migrations[providers.REVIEW_QUEUE] = {}
        self.queue_reviews()
        self.queue_reviews()
        receipt = source_delivery.review_result(self.private, "old")
        self.assertEqual(("rejected", CONTROLLER, self.head),
                         (receipt["status"], receipt["actor"], receipt["base"]))
        self.assertIn("unreviewed for 72 hours", receipt["reason"])
        self.assertIn("Resubmit on current main", receipt["reason"])
        self.assertEqual({"source-review-stale-old": (CONTROLLER,
                          "house-integration-v1 " + json.dumps(receipt, sort_keys=True))}, self.notices)
        self.assertIsNone(source_delivery.review_result(self.private, "in-review"))
        self.assertIsNone(source_delivery.review_result(self.private, "recent"))
        self.assertEqual(["old"], [item["run"] for item in self.sweep(apply=True)["rooms"]])
        self.assertFalse(rooms["old"].exists())
        self.assertTrue(rooms["in-review"].exists())
        self.assertTrue(rooms["recent"].exists())
        self.assertTrue((self.private / "old/room-commits.bundle").is_file())
        for key in full:
            self.requests.pop(key)
        self.queue_reviews()
        self.assertIn("source-review-recent", self.requests)
        self.assertNotIn("source-review-in-review", self.requests)

    def test_stale_review_batches_retry_the_same_notice(self):
        self.migrations.update({maintenance.DELIVERY_SCOPE: {}, providers.ROUTES: {}, providers.REVIEW_QUEUE: {}})
        for sequence, run in enumerate(("first", "second"), 1):
            self.pending(run, retained=False)
            self.runs[run].update(ended_at=NOW - 73 * 3600, ended_sequence=sequence)
        append = self.record.append

        def lose_receipt(*args, **kwargs):
            append(*args, **kwargs)
            raise OSError("lost response")

        with patch.object(source_delivery, "STALE_REVIEW_BATCH", 1):
            with patch.object(self.record, "append", side_effect=lose_receipt):
                self.queue_reviews()
            self.assertIsNone(source_delivery.review_result(self.private, "first"))
            self.assertEqual(["source-review-stale-first"], list(self.notices))
            self.requests["late-review"] = {"review_run": "first", "status": "pending", "resident": "alice"}
            self.queue_reviews()
            self.assertEqual("rejected", source_delivery.review_result(self.private, "first")["status"])
            self.assertIsNone(source_delivery.review_result(self.private, "second"))
            self.queue_reviews()
        self.assertEqual("rejected", source_delivery.review_result(self.private, "second")["status"])
        self.assertEqual(["source-review-stale-first", "source-review-stale-second"], list(self.notices))

    def test_stale_review_yields_to_a_request_that_arrives_before_the_notice(self):
        self.migrations.update({maintenance.DELIVERY_SCOPE: {}, providers.ROUTES: {}, providers.REVIEW_QUEUE: {}})
        self.pending("old", retained=False)
        self.runs["old"].update(ended_at=NOW - 73 * 3600, ended_sequence=1)
        append = self.record.append

        def request_review(*args, **kwargs):
            self.requests["just-opened"] = {"review_run": "old", "status": "pending", "resident": "alice"}
            return append(*args, **kwargs)

        with patch.object(self.record, "append", side_effect=request_review):
            self.queue_reviews()
        self.assertEqual({}, self.notices)
        self.assertIsNone(source_delivery.review_result(self.private, "old"))
        self.assertFalse((self.private / "old" / source_delivery.STALE_REVIEW_PENDING).exists())

    def test_queue_closes_only_a_unchanged_merge_and_releases_its_room(self):
        self.migrations.update({maintenance.DELIVERY_SCOPE: {}, providers.ROUTES: {}, providers.REVIEW_QUEUE: {}})
        same, _, _ = self.pending("same", retained=True)
        different, report, _ = self.pending("different", retained=True)
        os.chmod(different / ".git/objects", 0o700)
        (different / "new.txt").write_text("Still missing from main.\n")
        home_work.contribution(different, self.head, report, journal_artifacts={})
        for sequence, run in enumerate(("same", "different"), 1):
            self.runs[run].update(ended_sequence=sequence)
        (self.root / "b.txt").write_bytes((same / "b.txt").read_bytes())
        (self.root / "unrelated.txt").write_text("Main has other changes.\n")
        git(self.root, "add", "-A")
        git(self.root, "commit", "-qm", "Same change with unrelated work")
        main = git(self.root, "rev-parse", "refs/heads/main")

        self.assertEqual([], home.pending_contributions(self.private, requests=self.requests))
        self.queue_reviews()
        self.queue_reviews()
        self.assertEqual(["source-review-different"], list(self.requests))
        self.assertEqual(["different"], [item["run"] for item in
                                         home.pending_contributions(self.private, requests=self.requests)])
        self.assertIsNone(source_delivery.review_result(self.private, "different"))
        receipt = source_delivery.review_result(self.private, "same")
        self.assertEqual(("rejected", CONTROLLER, main, "Already in shared source."),
                         (receipt["status"], receipt["actor"], receipt["base"], receipt["reason"]))
        self.assertEqual({"source-review-present-same": (CONTROLLER,
                          "house-integration-v1 " + json.dumps(receipt, sort_keys=True))}, self.notices)
        self.assertEqual(["same"], [item["run"] for item in self.sweep(apply=True)["rooms"]])
        self.assertFalse(same.exists())
        self.assertTrue(different.exists())
        self.assertEqual(main, git(self.root, "rev-parse", "refs/heads/main"))

    def test_pending_review_room_with_retained_source_is_removed_only_after_migration(self):
        room, path, archive = self.pending("waiting", retained=True)
        self.assertEqual(self.sweep(apply=True)["rooms"], [])
        self.assertTrue(room.exists())
        self.migrations[providers.HOUSEKEEPING] = {}
        self.assertEqual([item["run"] for item in self.sweep()["rooms"]], ["waiting"])
        self.assertTrue(room.exists())
        removed, = self.sweep(apply=True)["rooms"]
        self.assertEqual(removed["kept_commits"], "room-commits.bundle")
        self.assertFalse(room.exists())
        self.assertFalse((path.parent / "integration.json").exists())
        self.assertEqual(git(archive, "show", "HEAD:b.txt"), "resident work")

    def test_unverifiable_retained_source_keeps_room(self):
        self.migrations[providers.HOUSEKEEPING] = {}
        for run, corrupt in (("alternates", "objects/info/alternates"), ("objects", "objects/pack")):
            with self.subTest(run=run):
                room, _, archive = self.pending(run, retained=True)
                damaged = archive / corrupt
                if damaged.is_dir():
                    shutil.rmtree(damaged)
                else:
                    damaged.write_text(str(room / ".git/objects") + "\n")
                self.assertEqual(self.sweep(apply=True)["rooms"], [])
                self.assertTrue(room.exists())

    def test_no_retained_source_keeps_room_when_backfill_fails(self):
        room, path, archive = self.pending("legacy", retained=False)
        self.migrations[providers.HOUSEKEEPING] = {}
        before = path.read_bytes()
        with patch.object(home_work, "retain_source", side_effect=ValueError("verification failed")):
            self.assertEqual(self.sweep(apply=True)["rooms"], [])
        self.assertTrue(room.exists())
        self.assertFalse(archive.exists())
        self.assertEqual(path.read_bytes(), before)

    def test_legacy_backfill_runs_only_on_apply_and_is_bounded(self):
        first, path, archive = self.pending("first", retained=False)
        second, _, _ = self.pending("second", retained=False)
        self.assertEqual(self.sweep(apply=True)["rooms"], [])
        self.migrations[providers.HOUSEKEEPING] = {}
        self.assertEqual(self.sweep()["rooms"], [])
        self.assertFalse(archive.exists())
        with patch.object(housekeeping, "BACKFILL_LIMIT", 1):
            self.assertEqual([item["run"] for item in self.sweep(apply=True)["rooms"]], ["first"])
        self.assertFalse(first.exists())
        self.assertTrue(second.exists())
        self.assertEqual(json.loads(path.read_text())["retained_source"], "git-objects-v1")
        self.assertEqual(git(archive, "show", "HEAD:b.txt"), "resident work")

    def test_only_rooms_nothing_needs_are_removed(self):
        done = self.room("done")
        recent = self.room("recent", ended=NOW - 60)
        unsaved = self.room("unsaved", preserved=False)
        waiting = self.room("waiting", contribution={"status": "pending-review", "commit": "c1"})
        reviewed = self.room("reviewed", contribution={"status": "pending-review", "commit": "c2"},
                             receipt={"contribution": "c2", "status": "rejected"})
        busy = self.room("busy")
        (self.private / "jobs/j1").mkdir()
        (self.private / "jobs/j1/job.json").write_text(json.dumps({"run": "busy", "status": "running"}))
        self.runs["active"] = {"status": "active", "ended_at": NOW}
        dry = self.sweep()
        self.assertEqual({"done", "reviewed"}, {item["run"] for item in dry["rooms"]})
        self.assertTrue(done.exists())  # A report removes nothing.
        report = self.sweep(apply=True)
        self.assertEqual({"done", "reviewed"}, {item["run"] for item in report["rooms"]})
        self.assertFalse(done.exists() or reviewed.exists())
        for kept in (recent, unsaved, waiting, busy):
            self.assertTrue(kept.exists(), kept.name)
        self.assertGreater(report["bytes"], 0)

    def test_unmerged_commits_are_bundled_before_removal(self):
        room = self.room("work", commit=True)
        work = git(room, "rev-parse", "HEAD")
        self.sweep(apply=True)
        self.assertFalse(room.exists())
        bundle = self.private / "work/room-commits.bundle"
        git(self.root, "bundle", "verify", "-q", str(bundle))
        git(self.root, "fetch", "-q", str(bundle), "HEAD")
        self.assertEqual(work, git(self.root, "rev-parse", "FETCH_HEAD"))

    def test_integration_checkouts_follow_their_receipts(self):
        for name, status in (("a" * 32, "integrated"), ("b" * 32, "prepared"), ("c" * 32, None), ("d" * 32, None)):
            (self.private / ("integration-" + name)).mkdir()
            if status:
                run = self.private / ("run-" + name)
                run.mkdir()
                (run / "integration.json").write_text(json.dumps({"candidate": "integration-" + name, "status": status}))
        os.utime(self.private / ("integration-" + "d" * 32), (NOW - 7200, NOW - 7200))
        os.utime(self.private / ("integration-" + "c" * 32), (NOW, NOW))
        report = self.sweep(apply=True)
        self.assertEqual({"integration-" + "a" * 32, "integration-" + "d" * 32},
                         {item["name"] for item in report["checkouts"]})
        self.assertTrue((self.private / ("integration-" + "b" * 32)).exists())
        self.assertTrue((self.private / ("integration-" + "c" * 32)).exists())

    def test_never_runs_during_an_integration(self):
        self.migrations[providers.HOUSEKEEPING] = {}
        room = self.room("done")
        with (self.private / "integration.lock").open("a+b") as lock, patch.object(housekeeping, "_git_upkeep") as upkeep:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
            report = self.sweep(apply=True)
        upkeep.assert_not_called()
        self.assertIn("skipped", report)
        self.assertTrue(room.exists())

    def test_git_upkeep_migration_schedule_and_free_space_gate(self):
        def action(record, locks, steps):
            steps.append("worked")

        with patch.object(housekeeping, "_light_upkeep", side_effect=action) as light, \
             patch.object(housekeeping, "_full_upkeep", side_effect=action) as full, \
             patch.object(housekeeping, "_size", return_value=100), \
             patch.object(housekeeping.shutil, "disk_usage", return_value=SimpleNamespace(free=149)) as disk:
            self.assertNotIn("git", self.sweep(apply=True))
            self.migrations[providers.HOUSEKEEPING] = {}
            self.assertNotIn("git", self.sweep())
            disk.assert_not_called()

            first = self.sweep(apply=True)["git"]
            self.assertIn("1.5", first["full_deferred"])
            self.assertNotIn("full", first)
            light.assert_called_once()
            full.assert_not_called()

            disk.return_value = SimpleNamespace(free=150)
            full_at = NOW + 1
            self.sweep(apply=True, now=full_at)
            full.assert_called_once()
            light.assert_called_once()
            daily = housekeeping.LIGHT_UPKEEP_SECONDS
            weekly = housekeeping.FULL_UPKEEP_SECONDS
            self.sweep(apply=True, now=NOW + daily - 1)
            light.assert_called_once()
            self.sweep(apply=True, now=NOW + daily)
            self.assertEqual(light.call_count, 2)
            self.sweep(apply=True, now=full_at + weekly - 1)
            full.assert_called_once()
            self.sweep(apply=True, now=full_at + weekly)
            self.assertEqual(full.call_count, 2)

        saved = json.loads((self.private / housekeeping.UPKEEP_FILE).read_text())["git"]
        self.assertEqual(saved["full"], {"at": full_at + weekly, "steps": ["worked"],
                                         "bytes_before": 100, "bytes_after": 100, "error": None})
        self.assertNotIn("full_deferred", saved)

    def test_scheduled_light_upkeep_indexes_packs_without_pruning(self):
        git(self.root, "repack", "-ad")
        objects = self.record.common / "objects"
        original_pack = next((objects / "pack").glob("*.pack"))
        orphan = git(self.root, "hash-object", "-w", "--stdin", data="unreferenced\n")
        self.migrations[providers.HOUSEKEEPING] = {}

        report = self.sweep(apply=True)["git"]

        self.assertIsNone(report["light"]["error"])
        self.assertTrue(original_pack.is_file())
        self.assertTrue((objects / "pack/multi-pack-index").is_file())
        self.assertTrue((objects / "info/commit-graph").is_file())
        git(self.root, "multi-pack-index", "verify")
        git(self.root, "commit-graph", "verify")
        self.assertEqual(git(self.root, "show", f"{self.head}:a.txt"), "a")
        self.assertEqual(git(self.root, "cat-file", "blob", orphan), "unreferenced")

    def test_git_upkeep_error_is_saved_without_interrupting_other_work(self):
        self.migrations[providers.HOUSEKEEPING] = {}
        error = subprocess.CalledProcessError(1, "git", stderr=b"controlled repack failure")
        with patch.object(housekeeping, "_light_upkeep", side_effect=error) as light, \
             patch.object(housekeeping, "_full_upkeep") as full, \
             patch.object(housekeeping.shutil, "disk_usage", return_value=SimpleNamespace(free=2**30)):
            report = self.sweep(apply=True)
            self.sweep(apply=True, now=NOW + 1)
        light.assert_called_once()
        full.assert_called_once()
        saved = json.loads((self.private / housekeeping.UPKEEP_FILE).read_text())["git"]
        self.assertEqual(report["git"], saved)
        self.assertEqual(saved["light"]["at"], NOW)
        self.assertIn("controlled repack failure", saved["light"]["error"])
        self.assertIsInstance(saved["light"]["bytes_after"], int)

    def test_full_git_upkeep_waits_for_house_writers(self):
        self.migrations[providers.HOUSEKEEPING] = {}
        worker = self.private / "publication"
        worker.mkdir()
        stage = self.private / "house-public-index-abcd1234"
        stage.mkdir()
        paths = (self.private / "publisher.lock", worker / "worker.lock", stage / "lock",
                 self.record.common / "house-writer.lock")
        with patch.object(housekeeping, "_light_upkeep"), patch.object(housekeeping, "_full_upkeep") as full, \
             patch.object(housekeeping.shutil, "disk_usage", return_value=SimpleNamespace(free=2**30)), \
             patch.object(housekeeping, "UPKEEP_LOCK_WAIT_SECONDS", 0.2), \
             patch.object(housekeeping, "UPKEEP_LOCK_POLL_SECONDS", 0.05):
            for path in paths:
                with self.subTest(lock=path), path.open("a+b") as lock:
                    fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
                    self.assertIn("active", self.sweep(apply=True)["git"]["full_deferred"])
                    full.assert_not_called()
            self.sweep(apply=True, now=NOW + 1)
            full.assert_called_once()

    def test_full_git_upkeep_waits_for_a_running_publication_to_finish(self):
        self.migrations[providers.HOUSEKEEPING] = {}
        worker = self.private / "publication"
        worker.mkdir()
        holder = (worker / "worker.lock").open("a+b")
        fcntl.flock(holder.fileno(), fcntl.LOCK_EX)
        timer = threading.Timer(0.3, holder.close)    # the running publication finishes
        with patch.object(housekeeping, "_light_upkeep"), patch.object(housekeeping, "_full_upkeep") as full, \
             patch.object(housekeeping.shutil, "disk_usage", return_value=SimpleNamespace(free=2**30)), \
             patch.object(housekeeping, "UPKEEP_LOCK_WAIT_SECONDS", 5), \
             patch.object(housekeeping, "UPKEEP_LOCK_POLL_SECONDS", 0.05):
            timer.start()
            try:
                saved = self.sweep(apply=True)["git"]
            finally:
                timer.cancel()
                holder.close()
        full.assert_called_once()
        self.assertNotIn("full_deferred", saved)

    def test_full_git_upkeep_defers_if_a_room_borrows_outside_main(self):
        self.migrations[providers.HOUSEKEEPING] = {}
        room = self.root / ".house-residents" / "borrower"
        room.parent.mkdir()
        git(self.root, "clone", "-q", "--shared", "--single-branch", str(self.root), str(room))
        self.runs["borrower"] = {"status": "completed", "source_head": self.head}
        other = git(self.root, "commit-tree", self.head + "^{tree}", "-m", "standalone")
        git(room, "checkout", "--quiet", "--detach", other)
        with patch.object(housekeeping, "_full_upkeep") as full, \
             patch.object(housekeeping.shutil, "disk_usage", return_value=SimpleNamespace(free=2**30)):
            result = self.sweep(apply=True)["git"]
        full.assert_not_called()
        self.assertIn("borrows objects outside main history", result["error"])
        self.assertEqual(git(room, "cat-file", "-t", other), "commit")

    def test_full_git_upkeep_drops_packed_former_pages_and_preserves_borrowers(self):
        self.migrations[providers.HOUSEKEEPING] = {}
        room = self.root / ".house-residents" / "borrower"
        room.parent.mkdir()
        git(self.root, "clone", "-q", "--shared", "--single-branch", str(self.root), str(room))
        self.runs["borrower"] = {"status": "completed", "source_head": self.head}
        alternate = room / ".git/objects/info/alternates"
        self.assertEqual(Path(alternate.read_text().strip()).resolve(), (self.record.common / "objects").resolve())
        (self.root / "a.txt").write_text("shared source continued\n")
        git(self.root, "commit", "-qam", "main advanced")
        reachable = git(self.root, "rev-parse", "HEAD:a.txt")

        def snapshot(content):
            path = self.base / "page"
            path.write_text(content)
            blob = git(self.root, "hash-object", "-w", str(path))
            tree = git(self.root, "mktree", data=f"100644 blob {blob}\tpage\n")
            return git(self.root, "commit-tree", tree, "-m", content), blob

        former, former_blob = snapshot("former Pages root")
        live, live_blob = snapshot("latest Pages root")
        other, other_blob = snapshot("preserved through another reflog")
        unrelated = "refs/heads/unrelated"
        for ref in housekeeping.PAGES_REFS:
            git(self.root, "update-ref", "--create-reflog", ref, former)
            git(self.root, "update-ref", ref, live)
        git(self.root, "update-ref", "--create-reflog", unrelated, other)
        git(self.root, "update-ref", unrelated, self.head)
        before = git(self.root, "reflog", "show", "--format=%H", unrelated)
        self.assertIn(other, before.splitlines())
        git(self.root, "repack", "-ad")
        pack = next((self.record.common / "objects/pack").glob("*.pack"))
        # A freshly touched pack still contains the old snapshot.
        os.utime(pack, None)
        self.assertFalse((self.record.common / "objects" / former_blob[:2] / former_blob[2:]).exists())
        self.assertEqual(git(self.root, "cat-file", "-t", former_blob), "blob")
        with patch.object(housekeeping.shutil, "disk_usage", return_value=SimpleNamespace(free=2**30)):
            result = self.sweep(apply=True)["git"]
        self.assertIsNone(result["light"]["error"], result)
        self.assertIsNone(result["full"]["error"], result)
        self.assertEqual(git(self.root, "config", "--local", "--get", "gc.auto"), "0")
        for ref in housekeeping.PAGES_REFS:
            self.assertEqual(git(self.root, "reflog", "show", "--format=%H", ref), "")
            self.assertEqual(git(self.root, "rev-parse", ref), live)
        self.assertEqual(git(self.root, "reflog", "show", "--format=%H", unrelated), before)
        for oid in (former, former_blob):
            with self.assertRaises(subprocess.CalledProcessError):
                git(self.root, "cat-file", "-t", oid)
        for oid in (reachable, live_blob, other_blob):
            self.assertEqual(git(self.root, "cat-file", "-t", oid), "blob")
        self.assertEqual(git(room, "cat-file", "-t", self.head), "commit")
        self.assertEqual(git(room, "show", self.head + ":a.txt"), "a")

    def test_checkpoint_pruning_keeps_open_jobs_named_and_newest_and_survives_errors(self):
        checkpoints = self.private / "checkpoints"
        (self.root / "docs").mkdir(exist_ok=True)
        (self.root / "docs" / "RESUME.md").write_text("no checkpoints named here\n")
        evidence = self.root / "evidence"
        evidence.mkdir(exist_ok=True)
        (evidence / "checkpoint.json").write_text('{"bundle": "checkpoints/tracked/checkpoint.bundle"}\n')
        subprocess.run(["git", "add", "evidence/checkpoint.json"], cwd=self.root, check=True)
        self.runs["finished"] = {"status": "completed"}
        self.runs["busy"] = {"status": "completed"}
        old = NOW - housekeeping.RECORD_SECONDS - 10
        keys = ("newest-a", "newest-b", "newest-c", "busy", "tracked", "stuck", "expired")
        for name in ("partial-a", "partial-b", "partial-c"):
            # Unfinished attempts without metadata never take a newest place.
            (checkpoints / name).mkdir(parents=True)
        for index, key in enumerate(keys):
            folder = checkpoints / key
            folder.mkdir(parents=True)
            (folder / "job.lock").touch()
            (folder / "checkpoint.bundle").write_bytes(b"bundle")
            run = "busy" if key == "busy" else "finished"
            (folder / "job.json").write_text(json.dumps({"binding": {"run": run}}))
            mtime = old + (100 - index if key.startswith("newest") else -index)
            os.utime(folder / "job.json", (mtime, mtime))
        job = self.private / "jobs" / ("b" * 64)
        job.mkdir(parents=True)
        (job / "job.json").write_text(json.dumps({"run": "busy", "status": "running"}))
        real_remove = housekeeping._remove

        def remove(path):
            if path.name == "stuck":
                raise PermissionError("held")
            real_remove(path)

        with patch.object(housekeeping, "_remove", side_effect=remove):
            applied = self.sweep(apply=True)
        self.assertEqual(1, applied["checkpoints"]["jobs"])
        self.assertEqual(1, applied["kept"].get("checkpoint could not be removed"))
        left = {path.name for path in checkpoints.iterdir()}
        self.assertEqual(set(keys) - {"expired"} | {"partial-a", "partial-b", "partial-c"}, left)

    def test_prunes_only_old_unlocked_checkpoints_without_recovery_references(self):
        checkpoints = self.private / "checkpoints"
        docs = self.root / "docs"
        docs.mkdir()
        (docs / "RESUME.md").write_text(
            ".git/house-home/checkpoints/recovery/checkpoint.bundle\n")
        self.runs["active"] = {"status": "active"}
        self.runs["finished"] = {"status": "completed"}
        for key in ("expired", "locked", "active", "recovery", "recent", "boundary",
                    "invalid", "unbound", "missing"):
            folder = checkpoints / key
            folder.mkdir(parents=True)
            (folder / "job.lock").touch()
            (folder / "checkpoint.bundle").write_bytes(b"bundle")
            if key == "missing":
                continue
            run = "active" if key == "active" else "finished"
            body = json.dumps({"binding": {"run": run}})
            if key == "invalid":
                body = "{"
            if key == "unbound":
                body = "{}"
            metadata = folder / "job.json"
            metadata.write_text(body)
            mtime = NOW - housekeeping.RECORD_SECONDS - 1
            if key == "boundary":
                mtime += 1
            if key == "recent":
                mtime = NOW
            os.utime(metadata, (mtime, mtime))

        expired = checkpoints / "expired"
        size = sum(path.stat().st_size for path in expired.iterdir())
        expected = {"jobs": 1, "bytes": size}
        before = set(checkpoints.iterdir())
        with (checkpoints / "locked" / "job.lock").open("rb") as lock:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
            dry = self.sweep()
            self.assertEqual(expected, dry["checkpoints"])
            self.assertEqual(size, dry["bytes"])
            self.assertEqual(before, set(checkpoints.iterdir()))
            applied = self.sweep(apply=True)
        self.assertEqual(expected, applied["checkpoints"])
        self.assertEqual(size, applied["bytes"])
        self.assertEqual(before - {expired}, set(checkpoints.iterdir()))
