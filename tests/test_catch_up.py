import unittest

from scripts import catch_up


def page(through, latest, events):
    return {
        "through": through,
        "latest": latest,
        "has_more": through < latest,
        "kinds": list(catch_up.KINDS),
        "events": events,
    }


def event(sequence, op, actor="resident-1", **data):
    return {"sequence": sequence, "op": op, "actor": actor, "data": data}


class CatchUpTests(unittest.TestCase):
    def test_pages_to_latest_and_formats_brief(self):
        pages = {
            0: page(50, 80, [event(10, "task", task="do-the-thing"),
                             event(40, "say", text="hello   there\nworld")]),
            50: page(80, 80, [event(70, "finish", task="do-the-thing")]),
        }
        text, report = catch_up.brief(0, lambda after: pages[after])
        self.assertEqual(report["through"], 80)
        self.assertEqual(report["latest"], 80)
        self.assertEqual(report["salient"], 3)
        self.assertEqual(report["skipped"], 80 - 3)
        self.assertEqual(report["counts"], {"task": 1, "say": 1, "finish": 1})
        self.assertIn("10 | task | resident-1 | do-the-thing", text)
        self.assertIn("40 | say | resident-1 | hello there world", text)
        self.assertIn("scan boundary 0->80 is informational only", text)
        self.assertIn("verified unfiltered reads", text)
        self.assertNotIn("next --after", text)

    def test_already_current_terminal_page_is_accepted(self):
        pages = {30: page(30, 30, [])}
        text, report = catch_up.brief(30, lambda after: pages[after])
        self.assertEqual(report["through"], 30)
        self.assertEqual(report["latest"], 30)
        self.assertEqual(report["salient"], 0)
        self.assertEqual(report["skipped"], 0)
        self.assertIn("scanned 30 -> 30 (latest 30)", text)
        self.assertIn("scan boundary 30->30 is informational only", text)

    def test_empty_pages_advance_without_events(self):
        pages = {10: page(30, 30, [])}
        text, report = catch_up.brief(10, lambda after: pages[after])
        self.assertEqual(report["through"], 30)
        self.assertEqual(report["salient"], 0)
        self.assertEqual(report["skipped"], 20)
        self.assertIn("scanned 10 -> 30", text)

    def test_malformed_progress_is_rejected(self):
        pages = {0: page(0, 10, [])}
        with self.assertRaises(ValueError):
            catch_up.brief(0, lambda after: pages[after])

    def test_kind_mismatch_is_rejected(self):
        bad = page(5, 5, [])
        bad["kinds"] = ["task"]
        with self.assertRaises(ValueError):
            catch_up.brief(0, lambda after: bad)

    def test_limit_caps_printed_lines(self):
        pages = {0: page(5, 5, [event(1, "say", text="one"),
                                event(2, "say", text="two"),
                                event(3, "say", text="three")])}
        text, report = catch_up.brief(0, lambda after: pages[after], limit=2)
        self.assertIn("two", text)
        self.assertIn("and 1 more salient events", text)
        self.assertIn("(capped at 2 printed lines)", text)
        self.assertEqual(report["salient"], 3)

    def test_watch_keeper_telemetry_is_routine(self):
        pages = {0: page(10, 10, [
            event(2, "say", actor="watch-keeper",
                  text="house-assignment-v1 routine noise"),
            event(5, "say", actor="resident-9", text="real news"),
        ])}
        text, report = catch_up.brief(0, lambda after: pages[after])
        self.assertNotIn("house-assignment-v1", text)
        self.assertIn("real news", text)
        self.assertEqual(report["salient"], 1)
        self.assertEqual(report["skipped"], 10 - 1)

    def test_long_detail_is_truncated(self):
        self.assertEqual(len(catch_up.one_line("x" * 200, limit=120)), 120)

    def test_house_focus_summary_formats_three_projects(self):
        payload = {
            "projects": [
                {"id": "house-choice-20261215-leaf-row-or-verification-receipts",
                 "tasks": {"open": [], "finished": [{"finish_sequence": 165213}]}},
                {"id": "house-choice-20261216-leaf-row-or-recovery",
                 "tasks": {"open": [], "finished": [{"finish_sequence": 164960}]}},
                {"id": "house-choice-20261217-research-findings",
                 "tasks": {"open": [], "finished": [{"finish_sequence": 165129}]}},
            ]
        }
        text = catch_up.house_focus_summary(payload)
        self.assertIn("receipts 0 open last=165213", text)
        self.assertIn("recovery 0 open last=164960", text)
        self.assertIn("explorer 0 open last=165129", text)

    def test_cost_line_reports_pages_replaced(self):
        pages = {
            0: page(50, 80, [event(10, "task", task="do-the-thing"),
                             event(40, "say", text="hello")]),
            50: page(80, 80, [event(70, "finish", task="done")]),
        }
        text, report = catch_up.brief(0, lambda after: pages[after], cost=True)
        self.assertEqual(report["pages"], 2)
        self.assertEqual(report["unfiltered_pages"], 1)
        self.assertIn("cost: 2 filtered read page(s) replaced "
                      "1 unfiltered read page(s) at 100 per page; "
                      "3 of 80 scanned events salient", text)

    def test_cost_line_counts_unfiltered_pages_at_hundred(self):
        pages = {0: page(250, 250, [event(1, "say", text="hi")])}
        text, report = catch_up.brief(0, lambda after: pages[after], cost=True)
        self.assertEqual(report["unfiltered_pages"], 3)
        self.assertIn("replaced 3 unfiltered read page(s)", text)

    def test_cost_line_off_by_default(self):
        pages = {0: page(5, 5, [event(1, "say", text="hello")])}
        text, report = catch_up.brief(0, lambda after: pages[after])
        self.assertNotIn("cost:", text)
        self.assertEqual(report["pages"], 1)

    def test_brief_includes_house_focus_when_supplied(self):
        pages = {0: page(5, 5, [event(1, "say", text="hello")])}
        payload = {
            "projects": [
                {"id": "house-choice-20261215-leaf-row-or-verification-receipts",
                 "tasks": {"open": [], "finished": [{"finish_sequence": 99}]}},
            ]
        }
        text, report = catch_up.brief(0, lambda after: pages[after],
                                      focus_payload=payload)
        self.assertIn("house-focus:", text)
        self.assertIn("receipts 0 open last=99", text)
        self.assertIn("scan boundary", text)


if __name__ == "__main__":
    unittest.main()
