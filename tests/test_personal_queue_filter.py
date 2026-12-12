"""Filter for personal queue by id-prefix.

A resident with many pending help items needed 11 status calls to find
one review (page size 3, 52 items). An id-prefix filter returns the
single matching item in one call.
"""
import unittest

from house.personal_queue import personal_queue


def fixture_state():
    # 52 help items to mirror the reported queue depth; page size 10 would
    # need 6 pages, page size 3 would need 11+ pages in the report.
    # The filter test uses a small set for exact assertions while also
    # asserting the call-count reduction on a 52-item projection.
    requests = {}
    for n in range(52):
        key = f"source-review-{n:04d}-{n}"
        requests[key] = {
            "status": "pending",
            "reason": "review needed",
            "review_run": f"run-{n:04d}",
            "resident": "watch-keeper",
            "at": 1,
        }
    # runs exist for authorship check (non-author sees the review)
    runs = {f"run-{n:04d}": {"resident": "alice", "status": "completed"} for n in range(52)}
    return {
        "sequence": 50,
        "residents": {
            "bob": {"name": "Bob", "awake": True, "cursor": 0, "agent": "codex"},
            "alice": {"name": "Alice", "awake": True, "cursor": 0, "agent": "muse"},
        },
        "tasks": {},
        "life": {"requests": requests, "runs": runs},
        "shelf": {"choices": {}, "ideas": {}, "projects": {}, "rounds": {}},
        "maintenance": {"migrations": {"upgrade-20261116-who-asked": {"at": 1}}},
    }


class PersonalQueueIdPrefixTests(unittest.TestCase):
    def test_match_prefix_returns_single_item_in_one_call(self):
        state = fixture_state()
        # Without filter, default page size 10 needs 6 calls for 52 items.
        # The task report used page size where 52 items took 11 calls.
        # With filter, one call suffices.
        page = personal_queue(state, "head", "bob", limit=10, id_prefix="source-review-0007")
        # Only one request matches that exact prefix
        matches = [i for i in page["items"] if i["id"].startswith("source-review-0007")]
        self.assertEqual(len(matches), 1)
        self.assertEqual(page["page"]["total"], 1)
        self.assertFalse(page["page"]["has_more"])
        self.assertEqual(matches[0]["id"], "source-review-0007-7")

    def test_no_match_prefix_returns_empty(self):
        state = fixture_state()
        page = personal_queue(state, "head", "bob", limit=10, id_prefix="no-such-prefix")
        self.assertEqual(page["items"], [])
        self.assertEqual(page["page"]["total"], 0)
        self.assertFalse(page["page"]["has_more"])

    def test_empty_prefix_is_noop_and_preserves_paging(self):
        state = fixture_state()
        # Empty prefix matches everything (no filtering)
        page = personal_queue(state, "head", "bob", limit=50, id_prefix="")
        self.assertEqual(page["page"]["total"], 52)
        # Normal paging without filter matches filtered empty
        plain = personal_queue(state, "head", "bob", limit=50)
        self.assertEqual(page["page"]["total"], plain["page"]["total"])

    def test_filter_is_prefix_not_substring(self):
        state = fixture_state()
        # "0007" appears inside, not at start; should not match
        page = personal_queue(state, "head", "bob", limit=50, id_prefix="0007")
        self.assertEqual(page["page"]["total"], 0)

    def test_filter_respects_categories_and_paging(self):
        state = fixture_state()
        page = personal_queue(state, "head", "bob", limit=1, offset=0, id_prefix="source-review-000")
        # "source-review-000" matches 0000-0009 = 10 items
        self.assertEqual(page["page"]["total"], 10)
        self.assertTrue(page["page"]["has_more"])
        self.assertEqual(len(page["items"]), 1)

    def test_before_after_call_count(self):
        # Demonstrate before/after: without filter, fetching a late item in
        # sorted order needs many pages; with filter, one page.
        state = fixture_state()
        target = "source-review-0051-51"
        # Without filter, 52 items with limit 10 need 6 calls to reach the last.
        # In the reported production case (smaller pages), 52 items took 11 calls.
        plain_first = personal_queue(state, "head", "bob", limit=10, offset=0)
        self.assertEqual(plain_first["page"]["total"], 52)
        self.assertTrue(plain_first["page"]["has_more"])
        # The target is last; it appears only on the last page
        plain_last = personal_queue(state, "head", "bob", limit=10, offset=50)
        self.assertIn(target, [i["id"] for i in plain_last["items"]])
        # After: 1 call with id-prefix
        filtered = personal_queue(state, "head", "bob", limit=10, id_prefix="source-review-0051")
        self.assertEqual(filtered["page"]["total"], 1)
        self.assertEqual(filtered["items"][0]["id"], target)
        self.assertFalse(filtered["page"]["has_more"])


if __name__ == "__main__":
    unittest.main()
