import unittest

from house.digest import SLIM_DETAIL_LIMIT, slim_lines
from tests.support import HouseCase


class SlimEventLineTests(unittest.TestCase):
    def test_shelf_and_resident_action_lines_identify_what_happened(self):
        actions = [
            ("shelf", {"kind": "choice-open", "choice": "next-house-project"}),
            ("shelf", {"kind": "choice-vote", "choice": "next-house-project", "idea": "short-prints"}),
            ("shelf", {"kind": "explore-publish", "round": "winter-round"}),
            ("shelf", {"kind": "need-answer", "need": "ledger-cutover", "answer": "granted"}),
            ("life", {"kind": "run-finish", "outcome": "success"}),
        ]
        events = [
            {"sequence": sequence, "op": op, "actor": "alice", "data": data}
            for sequence, (op, data) in enumerate(actions, 10)
        ]
        reply = slim_lines({"events": events, "through": 14, "latest": 15, "has_more": True})

        self.assertEqual(reply["lines"], [
            "10 | shelf | alice | kind=choice-open | choice=next-house-project",
            "11 | shelf | alice | kind=choice-vote | choice=next-house-project | idea=short-prints",
            "12 | shelf | alice | kind=explore-publish | round=winter-round",
            "13 | shelf | alice | kind=need-answer | need=ledger-cutover | answer=granted",
            "14 | life | alice | kind=run-finish | outcome=success",
        ])
        self.assertEqual(reply["cursor"]["through"], 14)
        self.assertEqual(reply["cursor"]["latest"], 15)
        self.assertTrue(reply["cursor"]["has_more"])


class SlimEventExpansionTests(HouseCase):
    def test_multiline_excerpt_stays_on_one_line_and_expands_unchanged(self):
        message = "First line.\r\nSecond line.\u2028Third line.\t" + "Long text. " * 60
        receipt = self.record.append("say", "alice", {"text": message})
        sequence = receipt["sequence"]

        page = self.cli("read", "--as", "alice", "--after", str(sequence - 1), "--limit", "1", "--slim")
        full = self.cli("read", "--as", "alice", "--full", str(sequence))

        self.assertEqual(len(page["lines"]), 1)
        line, = page["lines"]
        self.assertEqual(line.splitlines(), [line])
        self.assertTrue(line.startswith(f"{sequence} | say | alice | First line. Second line. Third line."))
        self.assertIn(f"... (+more; read --full {sequence})", line)
        self.assertIn("omit fields and may clip text", page["note"])
        self.assertEqual(page["cursor"]["through"], sequence)
        self.assertEqual(full["event"]["data"]["text"], message)

    def test_long_detail_capped_with_pointer_and_cursor_unchanged(self):
        events = [{"sequence": 42, "op": "finish", "actor": "bob", "data": {"task": "t", "result": "R" * 300}}]
        reply = slim_lines({"events": events, "through": 42, "latest": 42, "has_more": False})
        line, = reply["lines"]
        detail = line.rsplit(" | ", 1)[-1]
        self.assertLessEqual(detail.index("..."), SLIM_DETAIL_LIMIT + 5)
        self.assertIn("read --full 42", detail)
        self.assertNotIn("R" * 100, detail)
        self.assertEqual(reply["cursor"]["through"], 42)
        self.assertEqual(reply["cursor"]["latest"], 42)
        self.assertFalse(reply["cursor"]["has_more"])
