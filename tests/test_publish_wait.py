"""The fixed mailbox protects a queued publish from a premature sleep."""
import hashlib
import json
from unittest.mock import patch

from house import providers
from tests.test_mailbox import MailboxCase


class PublishWaitTests(MailboxCase):
    def job(self, *, option="--publish", status="queued"):
        request = "review-request"
        job = hashlib.sha256(request.encode()).hexdigest()
        path = self.private / "jobs" / job / "job.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"id": job, "run": self.run, "resident": self.resident,
            "requestid": request, "argv": ["integrate", "f" * 32, "--as", self.resident, option],
            "status": status, "created_at": self.record.read_state()["at"]}))

    def sleep_args(self, request):
        return ("sleep", "--as", self.resident, "--through", "0", "--note", "Review handoff", "--request", request)

    def test_queued_and_running_publish_hold_sleep_until_done(self):
        self.arrive()
        with patch.object(providers, "housekeeping_changed", return_value=True):
            for status in ("queued", "running"):
                self.job(status=status)
                error = self.collect(self.start(*self.sleep_args(f"sleep-while-{status}")), success=False)
                self.assertIn(f"your integrate request is still {status}", error)
                self.assertIn("same --request", error)
                self.assertTrue(self.record.read_state()["residents"][self.resident]["awake"])
            self.job(status="done")
            self.call(*self.sleep_args("sleep-after-result"))
        self.assertFalse(self.record.read_state()["residents"][self.resident]["awake"])

    def test_publish_without_migration_does_not_hold_sleep(self):
        self.arrive()
        self.job()
        self.call(*self.sleep_args("legacy-sleep"))
        self.assertFalse(self.record.read_state()["residents"][self.resident]["awake"])

    def test_queued_inspection_does_not_hold_sleep(self):
        self.arrive()
        self.job(option="--inspect")
        with patch.object(providers, "housekeeping_changed", return_value=True):
            self.call(*self.sleep_args("sleep-with-inspection"))
        self.assertFalse(self.record.read_state()["residents"][self.resident]["awake"])
