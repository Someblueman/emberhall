"""House-first and fixed-mailbox command coverage for Hearth Lens."""

import os
import time
from unittest.mock import patch

from house import mailbox, mailbox_jobs
from tests.test_mailbox import MailboxCase
from tests.support import HouseCase


class HearthLensCommandTests(HouseCase):
    def test_real_house_command_uses_verified_snapshot_and_bounds_rows(self):
        self.task()
        before = self.record.read()

        result = self.cli("lens", "--task", "work", "--limit", "1")

        self.assertEqual(result["selector"], {"task": "work"})
        self.assertEqual(result["source"]["journal_head"], before[2])
        self.assertEqual(result["page"]["shown"], 1)
        self.assertEqual(result["events"][0]["sequence"], 4)
        self.assertIn("does not acknowledge", " ".join(result["limitations"]))
        self.assertEqual(self.record.read(), before)

    def test_real_house_command_rejects_invalid_bounds_without_writing(self):
        before = self.record.read()
        for tail in (("--task", "work", "--limit", "0"),
                     ("--resident", "alice", "--before", "0"),
                     ("--task", "", "--limit", "1")):
            self.cli("lens", *tail, success=False)
        self.assertEqual(self.record.read(), before)


class HearthLensMailboxTests(MailboxCase):
    def read_job(self, *argv, success=True):
        self.record._mailbox_runtime = self.runtime
        process = self.start(*argv)
        deadline = time.monotonic() + 5
        while not list(self.requests.glob("*.json")):
            self.assertLess(time.monotonic(), deadline, "client did not submit")
            time.sleep(0.02)
        self.assertEqual(0, mailbox.service(self.record, self.private, self.run))
        job, = (item for item in mailbox_jobs.jobs(self.record) if item["status"] == "queued")
        self.assertEqual(list(argv), job["argv"])
        self.assertEqual("inspection", mailbox_jobs.lane(self.record, job))
        self.assertIsNone(process.poll())
        mailbox_jobs.tick(self.record)
        worker = self.record._mailbox_processes[job["id"]]
        self.assertEqual(0, worker.wait(timeout=10))
        # The real child has exited. Stand in for the host PS check in the candidate sandbox.
        with patch.object(mailbox_jobs, "group_members", return_value=[]), \
             patch.object(mailbox_jobs, "group_stopped", return_value=True):
            mailbox_jobs.tick(self.record)
        return self.collect(process, success=success)

    def test_fixed_native_channel_traces_without_cursor_or_journal_changes(self):
        self.record.append("task", "alice", {
            "task": "native-work", "title": "Native work", "description": "Fixture"})
        before = self.record.read()

        argv = ("lens", "--task", "native-work", "--limit", "1")
        answer = self.read_job(*argv)

        self.assertEqual(self.cli(*argv), answer)
        self.assertEqual(answer["selector"], {"task": "native-work"})
        self.assertEqual(answer["source"]["journal_head"], before[2])
        task_sequence = next(sequence for sequence, event in enumerate(before[1], 1)
                             if event["op"] == "task" and event["data"]["task"] == "native-work")
        self.assertEqual(answer["events"][0]["sequence"], task_sequence)
        self.assertEqual(self.record.read(), before)
        self.assertFalse((self.workspace / "house").exists())

    def test_receipt_job_preserves_canonical_and_alias_lookups_and_errors(self):
        arrival = self.arrive()
        expected = self.cli("receipt", arrival["request"])
        self.record.append("sleep", self.resident, {"through": arrival["sequence"],
            "note": "Finished fixture work"})
        head = self.record.read()[2]

        self.assertEqual(expected, self.read_job("receipt", "arrival"))
        self.assertEqual(expected, self.read_job("receipt", arrival["request"]))
        self.assertEqual("house mailbox: KeyError: 'missing'\n",
                         self.read_job("receipt", "missing", success=False))
        self.assertEqual(head, self.record.read()[2])

    def test_resident_exit_cancels_queued_journal_reads(self):
        self.record._mailbox_runtime = self.runtime
        self.raw(["lens", "--resident", self.resident])
        self.raw(["receipt", "missing"])
        self.assertEqual(0, mailbox.service(self.record, self.private, self.run))
        queued = mailbox_jobs.jobs(self.record)
        self.assertEqual({"lens", "receipt"}, {item["argv"][0] for item in queued})
        self.assertTrue(all(item["status"] == "queued" for item in queued))
        mailbox_jobs.stop(self.record, self.run, running=False)
        for item in queued:
            response = mailbox_jobs.result(self.record, item["id"])
            self.assertFalse(response["ok"])
            self.assertIn("interrupted", response["error"])

    def test_large_receipt_keeps_mailbox_bound_error(self):
        receipt = self.arrive()
        self.record._mailbox_runtime = self.runtime
        self.raw(["receipt", receipt["request"]])
        self.assertEqual(0, mailbox.service(self.record, self.private, self.run))
        job, = mailbox_jobs.jobs(self.record)
        folder = self.private / "jobs" / job["id"]
        mailbox_jobs.write(folder / "job.json", dict(job, status="running", pgid=os.getpid()))
        with patch.object(mailbox_jobs, "MAX_RESPONSE", 100), patch.dict(os.environ):
            self.assertEqual(0, mailbox_jobs.run_job(self.record, job["id"]))
        self.assertEqual({"ok": False, "error": "ValueError: response exceeds mailbox bound; request a smaller read"},
                         mailbox_jobs.read(folder / "result.json"))

    def test_mailbox_allows_lens_but_still_pins_its_repository(self):
        self.arrive()
        before = self.record.read()
        with self.assertRaisesRegex(ValueError, "cannot override"):
            mailbox.parse(["lens", "--task", "work", "--repo", str(self.repo)],
                          self.repo, self.workspace, self.resident)
        parsed = mailbox.parse(["lens", "--resident", self.resident, "--limit", "1"],
                               self.repo, self.workspace, self.resident)
        self.assertEqual(parsed.command, "lens")
        self.assertEqual(self.record.read(), before)
