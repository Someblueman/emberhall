import hashlib
import unittest

from scripts.catch_up_receipt import build_receipt, encoded


def event(sequence, op="say", actor="someone", **data):
    return {"sequence": sequence, "op": op, "actor": actor, "data": data}


def page(*events, through=None):
    if through is None:
        through = events[-1]["sequence"]
    return {"events": list(events), "through": through, "latest": 20}


class CatchUpReceiptTests(unittest.TestCase):
    def test_pinned_range_and_conservative_classification(self):
        wanted = [
            event(11, "wake"),
            event(12, "wake", "me"),
            event(13, "wake", note="Something substantive"),
            event(14, "future-operation", target_resident="me"),
        ]
        receipt = build_receipt(
            [page(*wanted[:2]), page(*wanted[2:], event(15))], 10, 14, "me"
        )
        self.assertEqual(receipt["total"], 4)
        self.assertEqual(receipt["counts_by_operation"], {"wake": 3, "future-operation": 1})
        self.assertEqual(receipt["collapsed_by_operation"], {"wake": 1})
        self.assertEqual(receipt["unlisted_substantive_by_operation"], {})
        self.assertTrue(receipt["all_substantive_listed"])
        self.assertEqual(
            [(row["sequence"], row["addressed"]) for row in receipt["events"]],
            [(12, True), (13, False), (14, True)],
        )
        self.assertEqual(
            receipt["range_sha256"],
            hashlib.sha256(b"".join(encoded(item) + b"\n" for item in wanted)).hexdigest(),
        )

    def test_missing_duplicate_or_inconsistent_page_is_refused(self):
        cases = [
            [page(event(11), event(13))],
            [page(event(11)), page(event(11), event(12))],
            [page(event(11))],
            [page(event(11), event(12), through=13)],
        ]
        for pages in cases:
            with self.subTest(pages=pages), self.assertRaises(ValueError):
                build_receipt(pages, 10, 12, "me")

    def test_budget_discloses_overflow_and_keeps_addressed_first(self):
        pages = [page(
            event(1, target_resident="me", text="é" * 200),
            *(event(i, text="x" * 120) for i in range(2, 21)),
        )]
        receipt = build_receipt(pages, 0, 20, "me", max_bytes=1300)
        self.assertLessEqual(len(encoded(receipt)) + 1, 1300)
        self.assertFalse(receipt["all_substantive_listed"])
        self.assertEqual(receipt["events"][0]["sequence"], 1)
        self.assertTrue(receipt["events"][0]["excerpt_shortened"])
        self.assertEqual(receipt["addressed_unlisted"], 0)
        self.assertEqual(
            receipt["unlisted_substantive_by_operation"], {"say": 20 - len(receipt["events"])}
        )

    def test_budget_can_omit_addressed_detail_but_says_so(self):
        pages = [page(event(1, actor="me", text="é" * 96))]
        receipt = build_receipt(pages, 0, 1, "me", max_bytes=600)
        self.assertEqual(receipt["events"], [])
        self.assertEqual(receipt["addressed_unlisted"], 1)
        self.assertEqual(receipt["unlisted_substantive_by_operation"], {"say": 1})
        with self.assertRaises(ValueError):
            build_receipt(pages, 0, 1, "me", max_bytes=20)

    def test_empty_range(self):
        receipt = build_receipt([page(through=10)], 10, 10, "me")
        self.assertEqual(receipt["total"], 0)
        self.assertTrue(receipt["all_substantive_listed"])
