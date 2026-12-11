"""Single-pass tracing over a long, synthetic journal."""

import json
import unittest
from unittest.mock import patch

from house import hearth_lens
from house.model import apply_event


class CountedEvents(list):
    visits = 0

    def __iter__(self):
        for event in super().__iter__():
            self.visits += 1
            yield event


class HearthLensPassTests(unittest.TestCase):
    def setUp(self):
        self.events = []
        self.state = None
        self.add("found", "founder", house_id="fixture", name="House", rules="Initial rules")
        for actor in ("alice", "bob", "watch-keeper"):
            self.add("arrive", actor, name=actor)

    def add(self, op, actor, *, at=None, **data):
        sequence = len(self.events) + 1
        if at is None:
            at = self.events[-1]["at"] + 1 if self.events else 1
        event = {"id": f"event-{sequence}", "op": op, "actor": actor, "at": at, "data": data}
        self.state = apply_event(self.state, event, prior_events=self.events)
        self.events.append(event)
        return sequence

    def start(self, run, help_request=None):
        data = {"kind": "run-start", "run": run, "resident": "resident-" + run,
                "agent": "codex", "model": "gpt-6.1-sol", "source_head": "a" * 40,
                "workspace": "residents/" + run, "policy_revision": "baseline", "mode": "work"}
        if help_request is not None:
            data["help_request"] = help_request
        return self.add("life", "watch-keeper", **data)

    def stop(self, run):
        return self.add("life", "watch-keeper", kind="run-finish", run=run, outcome="success",
                        exit_code=0, usage={}, elapsed_seconds=1)

    def test_long_journal_visits_each_event_once_and_pages_linked_rows(self):
        report_data = {"kind": "result", "run": "reviewer", "review_run": "builder",
                       "result": "x" * 200, "unlisted": "private"}
        report = self.add("say", "watch-keeper", text="house-home-result-v1 " + json.dumps(report_data))
        self.add("say", "watch-keeper", text='house-home-result-v1 {"run":"review-request"}')
        self.add("say", "bob", text="work builder reviewer review-request")
        task = self.add("task", "alice", task="work", title="Work", description="Fixture")
        help_request = self.add("life", "bob", kind="help", request="build-request",
                                task="work", reason="Build it")
        for _ in range(20_000):
            self.add("say", "bob", text="Unrelated journal activity")
        start = self.start("builder", "build-request")
        arrival = self.add("arrive", "resident-builder", name="Builder")
        stop = self.stop("builder")
        self.enterContext(patch("house.source_delivery.enabled", return_value=True))
        review = self.add("life", "bob", kind="help", request="review-request",
                          review_run="builder", reason="Review it")
        reviewer = self.start("reviewer", "review-request")

        events = CountedEvents(self.events)
        with patch.object(hearth_lens, "row", wraps=hearth_lens.row) as render:
            page = hearth_lens.build_trace(self.state, events, "head", task="work", limit=2, before=start)
        self.assertEqual(events.visits, len(events))
        self.assertEqual(render.call_count, 2)
        self.assertEqual(page["page"], {"matching_total": 7, "matching_before": 3, "shown": 2,
                                       "omitted_earlier": 1, "excluded_at_or_after_before": 4,
                                       "next_before": task})
        self.assertEqual(page["events"], [hearth_lens.row(events[seq - 1], seq, events[seq - 1]["data"])
                                          for seq in (task, help_request)])

        older = hearth_lens.build_trace(self.state, events, "head", task="work", before=task)
        self.assertEqual(older["events"], [{
            "sequence": report, "id": "event-5", "at": 5, "time_utc": "1970-01-01T00:00:05+00:00",
            "op": "say", "actor": "watch-keeper",
            "fields": {"kind": "result", "run": "reviewer", "review_run": "builder"},
            "detail": "x" * 180, "detail_truncated": True,
        }])
        self.assertEqual(older["summary_at_head"], page["summary_at_head"])

        resident = hearth_lens.build_trace(self.state, events, "head", resident="resident-builder")
        self.assertEqual([row["sequence"] for row in resident["events"]],
                         [report, help_request, start, arrival, stop, review, reviewer])
        self.assertEqual(resident["summary_at_head"],
                         {"name": "Builder", "recorded_awake": False, "saved_cursor": 0})

    def test_renewal_expiry_and_explicit_or_supervised_release(self):
        self.add("task", "alice", task="work", title="Work", description="Fixture")
        self.start("builder")
        worker = "resident-builder"
        self.add("arrive", worker, name="Builder")
        self.add("claim", worker, task="work", expect=0, token="first", seconds=2)
        self.add("renew", worker, task="work", token="first", seconds=4)
        deadline = self.state["at"] + 4
        self.enterContext(patch("house.life.backlog_enabled", return_value=True))
        self.add("ready", "alice", task="work", expect=1, ready=True, at=deadline)
        expired = self.add("claim", "bob", at=deadline, task="work", expect=2, token="second", seconds=2)
        self.add("release", "bob", task="work", token="second", note="Handed back")
        released = self.add("claim", worker, task="work", expect=3, token="third", seconds=2)
        self.stop("builder")
        stopped = self.add("claim", "bob", task="work", expect=4, token="fourth", seconds=2)

        trace = hearth_lens.build_trace(self.state, self.events, "head", task="work")
        rows = {row["sequence"]: row for row in trace["events"]}
        self.assertEqual(rows[expired]["inference"], {
            "kind": "expired lease before reclaim", "generation": 2, "lease_until": deadline,
            "compared_at": deadline, "basis": "clock inference, not a recorded expiry event or process observation",
        })
        self.assertNotIn("inference", rows[released])
        self.assertNotIn("inference", rows[stopped])
