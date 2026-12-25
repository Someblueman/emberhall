"""Focused tests for the bounded active-job index and read/stat concurrency safety."""
from __future__ import annotations

import hashlib
import os
import time
import unittest
from unittest.mock import patch

from house import mailbox_jobs
from house.record import Record
from tests.test_mailbox_jobs import MailboxCase


def _write_done_jobs(root, count: int, *, start: int = 0) -> None:
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    for index in range(start, start + count):
        job_id = hashlib.sha256(f"done-history-{index}".encode()).hexdigest()
        path = root / job_id
        path.mkdir(mode=0o700, exist_ok=True)
        mailbox_jobs.write(path / "job.json", {
            "id": job_id,
            "run": "0" * 32,
            "resident": "alice",
            "argv": ["status", "--now", "--as", "alice"],
            "requestid": f"done-history-{index}",
            "status": "done",
            "created_at": 1_700_000_000.0 + index,
            "finished_at": 1_700_000_001.0 + index,
        })


class ActiveJobIndexTests(MailboxCase):
    def setUp(self):
        super().setUp()
        self.record._mailbox_runtime = self.runtime

    def test_active_jobs_skips_finished_directories_and_matches_full_scan(self):
        root = self.private / "jobs"
        argv = ["council", "--as", self.resident, "status"]
        first = mailbox_jobs.enqueue(self.record, self.run, argv, "active-first")
        second = mailbox_jobs.enqueue(self.record, self.run, argv, "active-second")
        _write_done_jobs(root, 200)

        # Seed once, then verify routine scans open only the 2 active directories
        # and never enumerate the jobs root directory.
        seeded = mailbox_jobs.rebuild_active_index(self.record)
        self.assertEqual([first, second], [item["id"] for item in seeded])
        self.assertEqual({}, getattr(self.record, "_mailbox_job_cache", {}))

        real_directory = mailbox_jobs.directory
        opened = []

        def count_directory(path, *args, **kwargs):
            opened.append(path.name)
            return real_directory(path, *args, **kwargs)

        with patch.object(mailbox_jobs, "directory", side_effect=count_directory), \
                patch("house.mailbox_jobs.os.scandir", side_effect=AssertionError("routine scan must not scandir root")):
            for _ in range(10):
                active = mailbox_jobs.active_jobs(self.record)
                self.assertEqual([first, second], [item["id"] for item in active])

        self.assertEqual(20, len(opened))
        self.assertEqual({first, second}, set(opened))

        expected = sorted(
            [item for item in mailbox_jobs.jobs(self.record) if item["status"] != "done"],
            key=lambda item: (item["created_at"], item["id"]),
        )
        self.assertEqual(expected, mailbox_jobs.active_jobs(self.record))

        # result() jobs_ahead uses active_jobs without scanning finished history.
        second_meta = mailbox_jobs.read(root / second / "job.json")
        second_meta["argv"] = ["integrate", "target-run", "--as", self.resident, "--inspect"]
        second_meta["created_at"] = time.time() - mailbox_jobs.INSPECT_REPLY_SECONDS - 5
        mailbox_jobs.write(root / second / "job.json", second_meta)
        first_meta = mailbox_jobs.read(root / first / "job.json")
        first_meta["created_at"] = second_meta["created_at"] - 10
        mailbox_jobs.write(root / first / "job.json", first_meta)

        opened.clear()
        with patch.object(mailbox_jobs, "directory", side_effect=count_directory), \
                patch("house.mailbox_jobs.os.scandir", side_effect=AssertionError("result() must not scandir root")):
            answer = mailbox_jobs.result(self.record, second)
        self.assertTrue(answer["ok"])
        self.assertEqual(1, answer["result"]["jobs_ahead"])
        self.assertTrue(set(opened).issubset({first, second}))

    def test_concurrent_queued_to_running_transition_never_caches_stale_state(self):
        root = self.private / "jobs"
        job_id = mailbox_jobs.enqueue(
            self.record, self.run, ["council", "--as", self.resident, "status"], "race-running"
        )
        mailbox_jobs.rebuild_active_index(self.record)

        real_read_json = mailbox_jobs.read_json
        raced = {"done": False}

        def read_then_transition(parent_fd, name, limit):
            value = real_read_json(parent_fd, name, limit)
            if not raced["done"] and name == "job.json" and value.get("status") == "queued":
                raced["done"] = True
                updated = dict(value, status="running", pgid=os.getpid(), started_at=time.time())
                mailbox_jobs.write(root / job_id / "job.json", updated)
            return value

        with patch.object(mailbox_jobs, "read_json", side_effect=read_then_transition):
            active = mailbox_jobs.active_jobs(self.record)

        self.assertTrue(raced["done"])
        self.assertEqual(1, len(active))
        self.assertEqual("running", active[0]["status"])
        self.assertEqual(os.getpid(), active[0]["pgid"])

        # Subsequent cache-hit scan must ALSO observe "running", never stale "queued".
        with patch.object(mailbox_jobs, "read_json", side_effect=AssertionError("validated cache should serve")):
            cached = mailbox_jobs.active_jobs(self.record)
        self.assertEqual(1, len(cached))
        self.assertEqual("running", cached[0]["status"])

    def test_concurrent_running_to_done_transition_evicts_job_instead_of_caching_stale_running(self):
        root = self.private / "jobs"
        job_id = mailbox_jobs.enqueue(
            self.record, self.run, ["council", "--as", self.resident, "status"], "race-done"
        )
        meta = mailbox_jobs.read(root / job_id / "job.json")
        meta.update(status="running", pgid=os.getpid(), started_at=time.time())
        mailbox_jobs.write(root / job_id / "job.json", meta)
        mailbox_jobs.rebuild_active_index(self.record)

        real_read_json = mailbox_jobs.read_json
        raced = {"done": False}

        def read_then_complete(parent_fd, name, limit):
            value = real_read_json(parent_fd, name, limit)
            if not raced["done"] and name == "job.json" and value.get("status") == "running":
                raced["done"] = True
                finished = dict(value, status="done", finished_at=time.time())
                mailbox_jobs.write(root / job_id / "job.json", finished)
            return value

        with patch.object(mailbox_jobs, "read_json", side_effect=read_then_complete):
            active = mailbox_jobs.active_jobs(self.record)

        self.assertTrue(raced["done"])
        self.assertEqual([], active)
        self.assertNotIn(job_id, self.record._mailbox_active_jobs)
        self.assertNotIn(job_id, self.record._mailbox_active_cache)

        # Subsequent call sees no active jobs without re-adding the completed job.
        self.assertEqual([], mailbox_jobs.active_jobs(self.record))

    def test_sustained_concurrent_writes_exhausting_retries_do_not_cache_stamp(self):
        root = self.private / "jobs"
        job_id = mailbox_jobs.enqueue(
            self.record, self.run, ["council", "--as", self.resident, "status"], "race-sustained"
        )
        mailbox_jobs.rebuild_active_index(self.record)

        real_read_json = mailbox_jobs.read_json
        writes = {"count": 0}

        def always_transition(parent_fd, name, limit):
            value = real_read_json(parent_fd, name, limit)
            if name == "job.json":
                writes["count"] += 1
                updated = dict(value, status="running", pgid=os.getpid(), started_at=100.0 + writes["count"])
                mailbox_jobs.write(root / job_id / "job.json", updated)
            return value

        with patch.object(mailbox_jobs, "read_json", side_effect=always_transition):
            active = mailbox_jobs.active_jobs(self.record)

        self.assertEqual(mailbox_jobs.STABLE_READ_ATTEMPTS, writes["count"])
        self.assertEqual(1, len(active))
        # Cache must remain empty for this job because no read was verified stable.
        self.assertNotIn(job_id, self.record._mailbox_active_cache)

        # Next call reads the settled file fresh and caches the verified latest state.
        settled = mailbox_jobs.active_jobs(self.record)
        self.assertEqual("running", settled[0]["status"])
        self.assertEqual(100.0 + writes["count"], settled[0]["started_at"])
        self.assertIn(job_id, self.record._mailbox_active_cache)

    def test_periodic_audit_discovers_external_job_and_restart_recovers_pending(self):
        self.arrive()
        argv = ["council", "--as", self.resident, "status"]
        local = mailbox_jobs.enqueue(self.record, self.run, argv, "local-job")
        mailbox_jobs.rebuild_active_index(self.record)

        foreign = Record(self.repo)
        foreign._mailbox_runtime = self.runtime
        external = mailbox_jobs.enqueue(foreign, self.run, argv, "external-job")

        # Before audit interval elapses, routine active scan only opens known active IDs.
        self.assertEqual([local], [item["id"] for item in mailbox_jobs.active_jobs(self.record)])

        # Once audit interval elapses, external job is discovered.
        self.record._mailbox_active_audit_at -= mailbox_jobs.ACTIVE_AUDIT_SECONDS
        self.assertEqual({local, external}, {item["id"] for item in mailbox_jobs.active_jobs(self.record)})

        # Complete external job via foreign record; next active scan drops it when it sees status=done.
        ext_meta = mailbox_jobs.read(self.private / "jobs" / external / "job.json")
        mailbox_jobs.complete(foreign, ext_meta, {"ok": True, "result": {"done": True}})
        self.assertEqual([local], [item["id"] for item in mailbox_jobs.active_jobs(self.record)])

        # Fresh coordinator instance recovers pending work from durable metadata on restart.
        fresh = Record(self.repo)
        fresh._mailbox_runtime = self.runtime
        mailbox_jobs.recover(fresh)
        self.assertEqual([local], [item["id"] for item in mailbox_jobs.active_jobs(fresh)])
        self.addCleanup(mailbox_jobs.stop, fresh, self.run)
        mailbox_jobs.tick(fresh)
        self.assertEqual({local}, set(fresh._mailbox_processes))
        fresh._mailbox_processes[local].wait(timeout=10)
        mailbox_jobs.tick(fresh)
        self.assertTrue(mailbox_jobs.result(fresh, local)["ok"])
        self.assertEqual([], mailbox_jobs.active_jobs(fresh))
        self.assertTrue(all(item["status"] == "done" for item in mailbox_jobs.jobs(fresh)))

    def test_register_before_write_and_repair_duplicate_direct_lookup(self):
        root = self.private / "jobs"
        argv = ["integrate", "target-run", "--as", self.resident, "--publish"]
        owner_id = mailbox_jobs.enqueue(self.record, self.run, argv, "pub-owner")
        dup_id = mailbox_jobs.enqueue(self.record, self.run, argv, "pub-dup")
        _write_done_jobs(root, 50)

        # Owner is queued; duplicate was answered as done and removed from active set.
        self.assertEqual([owner_id], [item["id"] for item in mailbox_jobs.active_jobs(self.record)])

        # Mark owner failed/missing result so repair_duplicate reopens dup_id to queued,
        # using direct O(1) lookup without scanning finished directories.
        owner_meta = mailbox_jobs.read(root / owner_id / "job.json")
        mailbox_jobs.complete(self.record, owner_meta, {"ok": False, "error": "failed"})
        dup_meta = mailbox_jobs.read(root / dup_id / "job.json")
        with patch("house.mailbox_jobs.os.scandir", side_effect=AssertionError("repair_duplicate must not scandir")):
            repaired = mailbox_jobs.repair_duplicate(self.record, dup_meta)
        self.assertFalse(repaired)
        self.assertEqual("queued", mailbox_jobs.read(root / dup_id / "job.json")["status"])
        self.assertEqual([dup_id], [item["id"] for item in mailbox_jobs.active_jobs(self.record)])

    def test_patched_jobs_bypasses_active_index(self):
        mailbox_jobs.rebuild_active_index(self.record)
        fake = [{"id": "a" * 64, "status": "running", "argv": ["council"], "created_at": 1.0}]
        with patch("house.mailbox_jobs.jobs", return_value=fake):
            self.assertEqual(fake, mailbox_jobs.active_jobs(self.record))


if __name__ == "__main__":
    unittest.main()
