"""Reconstruction and fallback across the fixed client's read path."""

import base64
import json
from unittest.mock import patch

from house.__main__ import briefing
from house.status_delta import canonical, reconstruct
from tests import test_mailbox


class StatusDeltaMailboxTests(test_mailbox.MailboxCase):
    def status(self, *args):
        return self.call("status", *args, "--as", self.resident)

    def base_args(self, page):
        return ("--since", str(page["sequence"]), "--base-at", str(page["observed_at"]),
                "--base-sha256", page["sha256"])

    def test_saved_snapshot_updates_and_reuses_target_metadata(self):
        self.arrive()
        base = self.status("--snapshot")
        saved = json.loads(base64.b64decode(base["data_base64"]))
        self.call("say", "After saving status.", "--as", self.resident)
        reply = self.status(*self.base_args(base))
        state, _, head = self.record.read()
        self.assertEqual(reply["kind"], "delta")
        self.assertEqual(reply["journal_head"], head)
        refreshed = reconstruct(saved, reply["delta"])
        self.assertEqual(refreshed, canonical(briefing(state, observed_at=reply["observed_at"])))
        target = self.status("--snapshot", reply["snapshot"])
        self.assertEqual(refreshed, base64.b64decode(target["data_base64"]))

        next_base = {"sequence": reply["delta"]["head"], "observed_at": reply["observed_at"],
                     "sha256": reply["delta"]["head_sha256"]}
        self.assertEqual(reconstruct(json.loads(refreshed), self.status(*self.base_args(next_base))["delta"]),
                         refreshed)
        self.call("say", "After refreshing status.", "--as", self.resident)
        error = self.collect(self.start("status", "--snapshot", reply["snapshot"],
                                        "--as", self.resident), success=False)
        self.assertIn("head changed", error)

    def test_old_mismatched_and_oversized_requests_offer_snapshot(self):
        self.arrive()
        base = self.status("--snapshot")
        self.call("say", "One more event.", "--as", self.resident)
        with patch("house.status_delta.HORIZON_EVENTS", 0):
            old = self.status("--since", str(base["sequence"]))
        wrong = self.status(*self.base_args(base | {"sha256": "0" * 64}))
        with patch("house.status_delta.MAX_DELTA_BYTES", 10):
            oversized = self.status(*self.base_args(base))
        for reply, reason in ((old, "horizon"), (wrong, "digest"), (oversized, "bound")):
            self.assertEqual(reply["kind"], "snapshot-required")
            self.assertEqual(reply["command"], "status --snapshot")
            self.assertIn(reason, reply["reason"])

    def test_fixed_client_refuses_another_residents_identity(self):
        error = self.collect(self.start("status", "--since", "0", "--as", "alice"), success=False)
        self.assertIn("belongs to another resident", error)
