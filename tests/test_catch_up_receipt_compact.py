import unittest

from scripts.catch_up_receipt import encoded
from scripts.catch_up_receipt_compact import build_compact_receipt


def event(sequence, operation, actor="other", **data):
    return {"sequence": sequence, "op": operation, "actor": actor, "data": data}


def page(*events):
    return {"events": list(events), "through": events[-1]["sequence"], "latest": 100}


class CompactReceiptTests(unittest.TestCase):
    def test_index_names_all_substantive_entries_and_pins_the_end(self):
        receipt = build_compact_receipt(
            [page(event(41, "wake"), event(42, "wake", note="details"),
                  event(43, "claim", target_resident="me"), event(44, "say", text="later"))],
            40, 43, "me",
        )
        self.assertEqual(receipt["total"], 3)
        self.assertEqual(receipt["collapsed_empty_other_wakes"], 1)
        self.assertEqual(receipt["substantive_index"], [[42, "wake", False], [43, "claim", True]])
        self.assertEqual(receipt["excerpts"], [[42, "note=details", False]])
        self.assertIn("read --after 40", receipt["retrieve"])

    def test_excerpts_respect_utf8_escape_cost_and_addressing_priority(self):
        pages = [page(event(1, "say", actor="me", text="x" * 100),
                      event(2, "say", text="é" * 100))]
        full = build_compact_receipt(pages, 0, 2, "me")
        expected = [[1, "text=" + "x" * 91, True]]
        exact_cap = len(encoded({**full, "excerpts": expected})) + 1
        receipt = build_compact_receipt(pages, 0, 2, "me", max_bytes=exact_cap)
        self.assertEqual(receipt["substantive_index"], full["substantive_index"])
        self.assertEqual(receipt["excerpts"], expected)
        self.assertEqual(len(encoded(receipt)) + 1, exact_cap)

    def test_overflow_discloses_absent_index_and_keeps_full_counts(self):
        pages = [page(
            *(event(i, "future-operation", actor="me") for i in range(1, 60)),
            event(60, "future-operation", actor="me", text="most recent"),
        )]
        receipt = build_compact_receipt(pages, 0, 60, "me", max_bytes=1100)
        self.assertIsNone(receipt["substantive_index"])
        self.assertEqual(receipt["counts_by_operation"], {"future-operation": 60})
        self.assertEqual(receipt["substantive_entries"], 60)
        self.assertEqual(receipt["addressed_entries"], 60)
        self.assertEqual(receipt["excerpts"], [[60, "text=most recent", False]])
        self.assertLessEqual(len(encoded(receipt)) + 1, 1100)

    def test_refuses_missing_sequences_and_impossibly_small_budget(self):
        with self.assertRaisesRegex(ValueError, "expected sequence 2"):
            build_compact_receipt([page(event(1, "say"), event(3, "say"))], 0, 3, "me")
        with self.assertRaisesRegex(ValueError, "coverage"):
            build_compact_receipt([], 50, 50, "me", max_bytes=20)

    def test_empty_index_fits_at_exact_budget(self):
        receipt = build_compact_receipt([], 50, 50, "me")
        size = len(encoded(receipt)) + 1
        self.assertEqual(receipt["substantive_index"], [])
        self.assertEqual(build_compact_receipt([], 50, 50, "me", max_bytes=size), receipt)
