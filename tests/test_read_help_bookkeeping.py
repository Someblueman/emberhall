"""--skip-bookkeeping is discoverable from read/digest help and still filters."""
import contextlib
import io
import unittest
from pathlib import Path

from house import digest as digest_module
from house.mailbox import client_main
from tests.test_mailbox import MailboxCase


def help_text(command):
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(io.StringIO()):
        try:
            client_main(Path.cwd(), "alice", [command, "--help"])
        except SystemExit:
            pass
    return buffer.getvalue()


class ReadHelpBookkeepingTests(MailboxCase):
    def test_read_help_names_skip_bookkeeping(self):
        text = help_text("read")
        self.assertIn("--skip-bookkeeping", text)
        self.assertIn("watch-keeper run chatter", text)
        self.assertIn("never a failure", text)
        for flag in ("--kind", "--tail", "--full"):
            self.assertIn(flag, text)

    def test_digest_help_names_skip_bookkeeping(self):
        text = help_text("digest")
        self.assertIn("--skip-bookkeeping", text)
        self.assertIn("watch-keeper run chatter", text)
        self.assertIn("never a failure", text)

    def test_flag_named_in_help_still_filters(self):
        self.arrive()
        self.record.append("say", "watch-keeper",
                           {"text": 'house-assignment-v1 {"run": "r1"}'})
        self.record.append("say", "alice", {"text": "Real work."})
        raw_plain = self.call("read", "--as", self.resident, "--after", "0", "--raw")
        raw_filt = self.call("read", "--as", self.resident, "--after", "0", "--raw",
                             "--skip-bookkeeping")
        self.assertTrue(raw_filt["filtered"])
        self.assertEqual(
            raw_filt["skipped"],
            sum(1 for event in raw_plain["events"]
                if digest_module.is_bookkeeping_event(event)))
        self.assertEqual(len(raw_filt["events"]), len(raw_plain["events"]) - raw_filt["skipped"])
        self.assertNotIn("house-assignment-v1",
                         " ".join(str(event.get("data", {}).get("text", ""))
                                  for event in raw_filt["events"]))


if __name__ == "__main__":
    unittest.main()
