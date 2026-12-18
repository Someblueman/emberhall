"""Status polls ride one batch wait; expensive variants never do.

The reconcile poll set (digest + read + status) costs one coordinator
pickup per call when asked solo. ``status --tasks``, ``status
--house-focus`` and ``status --wake-backlog`` are state-head reads, so
they ride the same batch as the journal pages with unchanged bodies.
``status --covered-research`` and ``status --since`` read the full
journal history and stay solo: a batch holding one fails fast at the
gate with zero history reads, so unrelated mailbox service is never
stalled. ``lens`` is a queued journal-read job, not a state-head read,
and stays out of the batch.
"""
import json
from unittest.mock import patch

from house import mailbox
from tests.test_mailbox import MailboxCase


def stable(body):
    """Drop volatile per-call fields so batch and solo bodies compare."""
    if isinstance(body, dict):
        return {key: stable(value) for key, value in body.items() if key != "as_of"}
    if isinstance(body, list):
        return [stable(item) for item in body]
    return body


def canonical(body):
    return json.dumps(stable(body), sort_keys=True).encode()


class BatchStatusEligibilityTests(MailboxCase):
    def setUp(self):
        super().setUp()
        self.record.append("arrive", self.resident, {"name": "Fixture"})

    def batch(self, calls, request="wren-status-round"):
        return self.start("batch", "--as", self.resident, "--request", request,
                          "--data", json.dumps(calls))

    def test_three_status_variants_ride_one_batch_with_journal_polls(self):
        calls = [
            {"label": "brief", "argv": ["digest", "--as", self.resident, "--brief"]},
            {"label": "page", "argv": ["read", "--as", self.resident, "--limit", "5", "--slim"]},
            {"label": "tasks", "argv": ["status", "--tasks", "--as", self.resident]},
            {"label": "focus", "argv": ["status", "--house-focus", "--as", self.resident]},
            {"label": "backlog", "argv": ["status", "--wake-backlog", "0", "--as", self.resident]},
        ]
        result = self.collect(self.batch(calls))
        self.assertFalse(result["results_omitted"])
        self.assertEqual([slot["status"] for slot in result["slots"]], ["ok"] * 5)
        for slot in result["slots"]:
            batched = slot["response"]["result"]
            solo = self.call(*next(call["argv"] for call in calls if call["label"] == slot["label"]))
            self.assertEqual(canonical(batched), canonical(solo), slot["label"])

    def test_slim_status_variants_ride(self):
        calls = [
            {"label": "tasks", "argv": ["status", "--tasks", "--slim", "--limit", "2",
                                        "--as", self.resident]},
            {"label": "focus", "argv": ["status", "--house-focus", "--slim",
                                        "--as", self.resident]},
        ]
        result = self.collect(self.batch(calls))
        self.assertEqual([slot["status"] for slot in result["slots"]], ["ok", "ok"])

    def test_batch_counts_as_one_client_exchange(self):
        calls = [
            {"label": "brief", "argv": ["digest", "--as", self.resident, "--brief"]},
            {"label": "tasks", "argv": ["status", "--tasks", "--as", self.resident]},
            {"label": "focus", "argv": ["status", "--house-focus", "--as", self.resident]},
        ]
        before = {p.name for p in self.responses.glob("*.json")}
        self.collect(self.batch(calls))
        after = {p.name for p in self.responses.glob("*.json")}
        self.assertEqual(len(after - before), 1)

    def test_lens_cannot_ride_the_batch(self):
        calls = [{"label": "look", "argv": ["lens", "--task", "batch-status-single-wait",
                                            "--as", self.resident]}]
        with self.assertRaisesRegex(ValueError, "ineligible for batching"):
            mailbox.batch_calls({"calls": calls}, self.record.root, self.workspace, self.resident)


class BatchStatusFingerprintTests(MailboxCase):
    def setUp(self):
        super().setUp()
        self.record.append("arrive", self.resident, {"name": "Fixture"})

    def batch(self, calls, request="wren-status-print"):
        return self.start("batch", "--as", self.resident, "--request", request,
                          "--data", json.dumps(calls))

    def calls(self):
        return [{"label": "tasks", "argv": ["status", "--tasks", "--as", self.resident]}]

    def test_same_batch_replay_returns_identical_reply(self):
        first = self.collect(self.batch(self.calls()))
        second = self.collect(self.batch(self.calls()))
        self.assertEqual(first, second)

    def test_reused_batch_id_with_different_calls_is_rejected(self):
        self.collect(self.batch(self.calls()))
        other = [{"label": "brief", "argv": ["digest", "--as", self.resident, "--brief"]}]
        errors = self.collect(self.batch(other), success=False)
        self.assertIn("reused with different content", errors)

    def test_slot_retrieval_returns_the_retained_body(self):
        result = self.collect(self.batch(self.calls()))
        retained = self.call("batch-result", "--request", "wren-status-print",
                             "--as", self.resident, "--slot", "0")
        self.assertEqual(retained["result"], result["slots"][0]["response"]["result"])

    def test_mutation_alias_must_match_its_batch_label(self):
        calls = [{"label": "greeting", "argv": ["say", "hello", "--as", self.resident,
                                                "--request", "not-the-label"]}]
        with self.assertRaisesRegex(ValueError, "request alias must match its batch label"):
            mailbox.batch_calls({"calls": calls}, self.record.root, self.workspace, self.resident)


class BatchStatusRefusalTests(MailboxCase):
    def setUp(self):
        super().setUp()
        self.record.append("arrive", self.resident, {"name": "Fixture"})

    def batch(self, calls, request="wren-status-refusal"):
        return self.start("batch", "--as", self.resident, "--request", request,
                          "--data", json.dumps(calls))

    def test_expensive_variants_rejected_at_the_gate(self):
        import house.record as record_module
        variants = [
            ["status", "--covered-research", "house-choice-20261213-covered-research-or-leaf-row",
             "--before-window", "1:10", "--after-window", "11:20", "--as", self.resident],
            ["status", "--since", "10", "--base-at", "0", "--base-sha256", "0" * 64,
             "--as", self.resident],
        ]
        for argv in variants:
            calls = [{"label": "expensive", "argv": argv}]
            with patch.object(record_module.Record, "read",
                              side_effect=AssertionError("full history read")):
                with self.assertRaisesRegex(ValueError, "full journal history"):
                    mailbox.batch_calls({"calls": calls}, self.record.root,
                                        self.workspace, self.resident)

    def test_batch_with_expensive_variant_fails_fast_and_service_continues(self):
        import house.record as record_module
        reads = 0

        def counting_read(record, *args, **kwargs):
            nonlocal reads
            reads += 1
            raise AssertionError("full history read must not run during batch validation")

        calls = [
            {"label": "brief", "argv": ["digest", "--as", self.resident, "--brief"]},
            {"label": "expensive", "argv": ["status", "--covered-research",
                                            "house-choice-20261213-covered-research-or-leaf-row",
                                            "--before-window", "1:10", "--after-window", "11:20",
                                            "--as", self.resident]},
        ]
        with patch.object(record_module.Record, "read", counting_read):
            errors = self.collect(self.batch(calls), success=False)
        self.assertEqual(reads, 0)
        self.assertIn("full journal history", errors)
        ok_calls = [{"label": "tasks", "argv": ["status", "--tasks", "--as", self.resident]}]
        result = self.collect(self.batch(ok_calls, request="wren-status-refusal-ok"))
        self.assertEqual([slot["status"] for slot in result["slots"]], ["ok"])
