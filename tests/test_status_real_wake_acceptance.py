"""Regression checks for replay acceptance and its provenance, using fixture wakes."""

import hashlib
from unittest.mock import patch

from house.record import ANCHOR, REF
from scripts.status_real_wake_acceptance import capture, measure, run
from tests.support import HouseCase


class RealWakeAcceptanceTests(HouseCase):
    def make_wakes(self):
        self.task()
        cases = []
        for number in range(3):
            cursor = self.record.read()[0]["sequence"]
            sleep = self.record.append("sleep", "alice", {"through": cursor, "note": "Saved"})
            self.record.append("say", "bob", {"text": f"Change {number}"})
            wake = self.record.append("wake", "alice", {})
            cases.append((sleep["sequence"], cursor, wake["sequence"]))
        state, _, head = self.record.read()
        return cases, state, head

    def test_verified_bundle_snapshot_and_framing(self):
        cases, state, head = self.make_wakes()
        bundle = self.root / "fixture.bundle"
        self.record.git("bundle", "create", str(bundle), REF, ANCHOR)
        manifest = {"head": head, "anchor": self.record.ref(ANCHOR), "events": state["sequence"],
                    "house_id": state["house_id"], "bundle_sha256": hashlib.sha256(
                        bundle.read_bytes()).hexdigest()}
        with (patch("house.status_snapshot.PAGE_BYTES", 128),
              patch("scripts.status_real_wake_acceptance.PAGE_BYTES", 128)):
            report = run(bundle, manifest, cases)
        for row, (sleep, cursor, wake) in zip(report["cases"], cases, strict=True):
            self.assertEqual((row["sleep"], row["saved_cursor"], row["wake"]),
                             (sleep, cursor, wake))
            self.assertGreater(row["base"]["pages"], 1)
            self.assertGreater(row["target"]["pages"], 1)
            self.assertLess(row["base"]["observed_at"], row["target"]["observed_at"])
        self.assertTrue(report["old_cursor_fallback"])
        self.assertTrue(report["invalid_cursors_rejected"])
        with self.assertRaisesRegex(ValueError, "does not match"):
            run(bundle, {**manifest, "bundle_sha256": "0" * 64}, cases)

    def test_rejects_a_cursor_other_than_the_sleep_receipt(self):
        cases, state, head = self.make_wakes()
        sleep, cursor, wake = cases[0]
        cases[0] = (sleep, cursor - 1, wake)
        commits = self.record.git("rev-list", "--reverse", head).decode().splitlines()
        with self.assertRaisesRegex(ValueError, "not a saved cursor"):
            measure(self.record, commits, cases, state["house_id"])

    def test_rejects_inconsistent_snapshot_metadata(self):
        state, _, head = self.record.read()
        with patch("scripts.status_real_wake_acceptance.snapshot_page",
                   return_value={"head": "wrong", "offset": 0, "total_bytes": 0, "sha256": ""}):
            with self.assertRaisesRegex(ValueError, "metadata"):
                capture(state, head, 123)
