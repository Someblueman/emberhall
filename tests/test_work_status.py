"""Current task pages and finished-task lookup through the CLI and fixed mailbox."""
import hashlib
import json
import shlex
from unittest.mock import Mock, patch

from house.__main__ import run
from house.mailbox import parse, submit
from house.work_status import task_detail, task_page
from tests.support import HouseCase
from tests.test_mailbox import MailboxCase


class WorkStatusTests(HouseCase):
    def offer(self, name, **extra):
        self.record.append("task", "alice", {"task": name, "title": name,
            "description": "Own only " + name + ".txt; acceptance: the file is readable.", **extra})

    def test_pages_keep_exact_claim_context_and_exclude_finished_history(self):
        self.record.append("arrive", "watch-keeper", {"name": "Clock"})
        self.offer("zebra", ready=True)
        self.offer("apple", ready=True)
        self.offer("held")
        self.record.append("claim", "bob", {"task": "held", "expect": 0,
            "token": "held-token", "seconds": 3600})
        self.offer("not-queued")
        self.offer("finished", ready=True)
        self.record.append("claim", "alice", {"task": "finished", "expect": 0,
            "token": "done-token", "seconds": 3600})
        (self.repo / "done.txt").write_text("immutable payload")
        self.cli("finish", "finished", "--as", "alice", "--token", "done-token",
                 "--result", "A long historical result", "--artifact", "done.txt")
        before = self.record.read()

        first = self.cli("status", "--tasks", "--limit", "2")
        self.assertEqual(list(first["tasks"]), ["apple", "held"])
        self.assertEqual(first["page"], {"offset": 0, "limit": 2, "total": 3,
            "shown": 2, "has_more": True, "next_offset": 2})
        self.assertEqual(first["source"]["journal_head"], before[2])
        self.assertEqual(first["source"]["sequence"], before[0]["sequence"])
        held = first["tasks"]["held"]
        self.assertEqual(held["description"], before[0]["tasks"]["held"]["description"])
        self.assertEqual((held["generation"], held["owner"], held["available"]), (1, "bob", False))
        self.assertTrue(first["tasks"]["apple"]["available"])
        self.assertNotIn("token", held)
        self.assertEqual(first["omitted"], {"done": 1, "unqueued_open": 1})
        self.assertNotIn("immutable payload", json.dumps(first))
        self.assertNotIn("historical result", json.dumps(first))
        second = self.cli("status", "--tasks", "--limit", "2", "--offset", "2")
        self.assertEqual(list(second["tasks"]), ["zebra"])
        self.assertIsNone(second["page"]["next_offset"])
        self.assertEqual(first["source"]["journal_head"], second["source"]["journal_head"])
        beyond = self.cli("status", "--tasks", "--offset", "50")
        self.assertEqual(beyond["tasks"], {})
        self.assertEqual(self.record.read(), before)

        full = self.cli("status")
        self.assertIn("finished", full["tasks"])
        self.assertIn("not-queued", full["tasks"])
        self.assertIn("lessons", full)
        self.assertIn("token", full["tasks"]["held"])

    def test_empty_queue_and_invalid_arguments_do_not_write(self):
        before = self.record.read()
        result = self.cli("status", "--tasks")
        self.assertEqual(result["tasks"], {})
        self.assertEqual(result["page"]["total"], 0)
        self.assertFalse(result["page"]["has_more"])
        for tail in (("--tasks", "--limit", "0"), ("--tasks", "--limit", "51"),
                     ("--tasks", "--offset", "-1"), ("--limit", "1"), ("--offset", "0")):
            self.cli("status", *tail, success=False)
        self.assertEqual(self.record.read(), before)

    def test_availability_is_one_clock_snapshot_and_pages_identify_changed_records(self):
        self.offer("held")
        self.record.append("claim", "bob", {"task": "held", "expect": 0,
            "token": "lease", "seconds": 60})
        state, _, head = self.record.read()
        expiry = state["tasks"]["held"]["until"]
        with patch("house.work_status.time.time", return_value=expiry - 1) as clock:
            live = task_page(state, head, limit=1, offset=0)
        clock.assert_called_once_with()
        self.assertFalse(live["tasks"]["held"]["available"])
        with patch("house.work_status.time.time", return_value=expiry):
            expired = task_page(state, head, limit=1, offset=0)
        self.assertTrue(expired["tasks"]["held"]["available"])
        self.assertEqual(expired["tasks"]["held"]["generation"], 1)
        self.assertEqual(expired["tasks"]["held"]["owner"], "bob")
        self.offer("another")
        changed = self.cli("status", "--tasks")
        self.assertNotEqual(changed["source"]["journal_head"], live["source"]["journal_head"])
        self.assertIn("restart", " ".join(changed["limitations"]))

    def test_tasks_id_prefix_filters_queue_without_full_list(self):
        self.offer("apple", ready=True)
        self.offer("apply", ready=True)
        self.offer("zebra", ready=True)
        before = self.record.read()

        one = self.cli("status", "--tasks", "--id-prefix", "apple", "--as", "alice")
        self.assertEqual(list(one["tasks"]), ["apple"])
        self.assertEqual(one["page"]["total"], 1)
        self.assertFalse(one["page"]["has_more"])

        several = self.cli("status", "--tasks", "--id-prefix", "appl")
        self.assertEqual(list(several["tasks"]), ["apple", "apply"])
        self.assertEqual(several["page"]["total"], 2)

        none = self.cli("status", "--tasks", "--id-prefix", "no-such-task", "--as", "alice")
        self.assertEqual(none["tasks"], {})
        self.assertEqual(none["page"]["total"], 0)
        self.assertFalse(none["page"]["has_more"])

        error = self.cli("status", "--tasks", "--id-prefix", "apple", "--as", "ghost",
                         success=False)
        self.assertIn("known resident", error)
        self.assertEqual(self.record.read(), before)

    def test_single_task_lookup_reads_open_claimed_finished_and_withdrawn_without_secrets(self):
        self.offer("open-ready", ready=True)
        self.offer("unqueued")
        self.offer("held")
        self.record.append("claim", "bob", {"task": "held", "expect": 0,
            "token": "secret-held-token", "seconds": 60})
        self.offer("finished", ready=True)
        self.record.append("claim", "alice", {"task": "finished", "expect": 0,
            "token": "secret-done-token", "seconds": 60})
        body = b"immutable artifact payload bytes"
        (self.repo / "proof.txt").write_bytes(body)
        self.cli("finish", "finished", "--as", "alice", "--token", "secret-done-token",
                 "--result", "Verified finish summary", "--artifact", "proof.txt")
        before = self.record.read()
        state, _, head = before

        open_reply = self.cli("status", "--task", "open-ready", "--as", "alice")
        self.assertEqual(open_reply["task_id"], "open-ready")
        self.assertEqual(open_reply["source"]["journal_head"], head)
        self.assertEqual(open_reply["source"]["sequence"], state["sequence"])
        self.assertEqual(open_reply["task"]["description"], state["tasks"]["open-ready"]["description"])
        self.assertEqual((open_reply["task"]["status"], open_reply["task"]["generation"],
                          open_reply["task"]["available"]), ("open", 0, True))
        self.assertEqual(shlex.split(open_reply["history"]), ["lens", "--task=open-ready"])

        unqueued = self.cli("status", "--task", "unqueued")
        self.assertEqual((unqueued["task"]["status"], unqueued["task"]["available"]), ("open", True))

        expiry = state["tasks"]["held"]["until"]
        with patch("house.work_status.time.time", return_value=expiry - 1):
            held_live = task_detail(state, head, "held")
        self.assertEqual((held_live["task"]["status"], held_live["task"]["owner"],
                          held_live["task"]["generation"], held_live["task"]["available"]),
                         ("claimed", "bob", 1, False))
        self.assertNotIn("secret-held-token", json.dumps(held_live))
        self.assertNotIn("token", held_live["task"])
        self.assertNotIn("used_tokens", held_live["task"])
        with patch("house.work_status.time.time", return_value=expiry):
            held_expired = task_detail(state, head, "held")
        self.assertTrue(held_expired["task"]["available"])

        done_reply = self.cli("status", "--task", "finished", "--as", "bob")
        self.assertEqual((done_reply["task"]["status"], done_reply["task"]["available"]), ("done", False))
        self.assertEqual(done_reply["task"]["result"], "Verified finish summary")
        self.assertEqual(done_reply["task"]["finished_at"], state["tasks"]["finished"]["finished_at"])
        self.assertEqual(done_reply["task"]["artifacts"],
                         {"proof.txt": {"sha256": hashlib.sha256(body).hexdigest()}})
        self.assertNotIn("immutable artifact payload bytes", json.dumps(done_reply))
        self.assertNotIn("secret-done-token", json.dumps(done_reply))

        withdrawn_state = dict(state, tasks=dict(state["tasks"], dropped={
            "title": "Dropped", "description": "Replaced", "status": "withdrawn",
            "generation": 1, "owner": None, "until": 0, "token": None, "used_tokens": [],
            "ready": False, "withdrawal_reason": "Duplicate", "withdrawn_by": "alice",
        }))
        dropped = task_detail(withdrawn_state, head, "dropped")
        self.assertEqual((dropped["task"]["status"], dropped["task"]["available"],
                          dropped["task"]["withdrawal_reason"], dropped["task"]["withdrawn_by"]),
                         ("withdrawn", False, "Duplicate", "alice"))

        self.assertIn("unknown task", self.cli("status", "--task", "missing", success=False))
        self.assertIn("needs a task ID", self.cli("status", "--task", "   ", success=False))
        self.assertIn("known resident", self.cli("status", "--task", "open-ready", "--as", "ghost", success=False))
        self.assertEqual(self.record.read(), before)

    def test_single_task_lookup_uses_one_state_read_and_rejects_mixed_options(self):
        self.offer("open-ready", ready=True)
        state, _, head = self.record.read()
        record = Mock(root=self.repo.resolve())
        record.ref.return_value = head
        record.read_state.return_value = state
        args = parse(["status", "--task", "open-ready", "--as", "alice"], self.repo, self.repo, "alice")
        reply = run(args, record=record)
        self.assertEqual(reply["task_id"], "open-ready")
        record.read_state.assert_called_once_with()
        record.read.assert_not_called()
        record.read_page.assert_not_called()

        query = ("status", "--task", "open-ready")
        for options in (("--tasks",), ("--queue", "--as", "alice"), ("--shelf",), ("--snapshot",),
                        ("--wake-backlog", "0", "--as", "alice"), ("--idea", "example", "--as", "alice"),
                        ("--since", "0"), ("--base-at", "0"), ("--base-sha256", "example"),
                        ("--limit", "1"), ("--offset", "0"), ("--after", "example"),
                        ("--scale", "house"), ("--standing", "project"),
                        ("--finished-task", "example"), ("--now", "--as", "alice"),
                        ("--help-inbox",), ("--morning-round", "--as", "alice"),
                        ("--house-focus", "--as", "alice"),
                        ("--review-clock", "0", "--as", "alice"), ("--slim",), ("--raw",)):
            with self.subTest(options=options):
                self.cli(*query, *options, success=False)
                with patch("house.mailbox.exchange") as exchange:
                    with self.assertRaises(ValueError):
                        submit(self.repo, "alice", [*query, *options])
                    exchange.assert_not_called()

    def test_tasks_id_prefix_rejected_with_unrelated_modes(self):
        self.offer("apple", ready=True)
        before = self.record.read()
        for tail in (("--id-prefix", "apple"), ("--shelf", "--id-prefix", "apple"),
                     ("--idea", "example", "--id-prefix", "apple"),
                     ("--now", "all", "--id-prefix", "apple"),
                     ("--finished-task", "apple", "--id-prefix", "apple")):
            with self.subTest(tail=tail):
                self.cli("status", *tail, success=False)
        self.assertEqual(self.record.read(), before)

    def test_tasks_accepts_as_and_bare_as_still_rejected(self):
        self.offer("apple", ready=True)
        with_as = self.cli("status", "--tasks", "--as", "alice")
        without_as = self.cli("status", "--tasks")
        self.assertEqual(with_as["tasks"], without_as["tasks"])
        self.assertEqual(with_as["page"], without_as["page"])
        error = self.cli("status", "--as", "alice", success=False)
        self.assertIn("status --as requires", error)

    def test_tasks_slim_caps_long_descriptions_and_keeps_everything_else(self):
        long_body = "Work " + "x" * 1265
        short_body = "Short note"
        for index in range(6):
            self.offer(f"long-{index}", ready=True, description=long_body)
        self.offer("short", ready=True, description=short_body)
        before = self.record.read()

        full = self.cli("status", "--tasks")
        slim = self.cli("status", "--tasks", "--slim")
        self.assertEqual(full["tasks"]["long-0"]["description"], long_body)

        capped = slim["tasks"]["long-0"]["description"]
        self.assertEqual(capped, long_body[:157] + "...")
        self.assertEqual(len(capped), 160)
        self.assertEqual(slim["tasks"]["short"]["description"], short_body)
        self.assertEqual(slim["tasks"]["long-0"]["title"], full["tasks"]["long-0"]["title"])
        self.assertEqual(slim["tasks"]["long-0"]["generation"], full["tasks"]["long-0"]["generation"])
        self.assertEqual(slim["tasks"]["long-0"]["ready"], full["tasks"]["long-0"]["ready"])
        self.assertEqual(slim["tasks"]["long-0"]["available"], full["tasks"]["long-0"]["available"])
        self.assertEqual(slim["page"], full["page"])
        self.assertEqual(slim["omitted"], full["omitted"])
        full_bytes = len(json.dumps(full, sort_keys=True).encode())
        slim_bytes = len(json.dumps(slim, sort_keys=True).encode())
        self.assertLess(slim_bytes, full_bytes * 0.35)
        self.assertEqual(self.record.read(), before)

        state, _, head = self.record.read()
        capped_direct = task_page(state, head, limit=10, offset=0, slim=True)
        self.assertEqual(capped_direct["tasks"]["long-0"]["description"], capped)
        uncapped = task_page(state, head, limit=10, offset=0)
        self.assertEqual(uncapped["tasks"]["long-0"]["description"], long_body)
        with self.assertRaises(ValueError):
            task_page(state, head, limit=10, offset=0, slim="yes")

    def test_tasks_slim_rejected_outside_tasks_and_idea(self):
        self.offer("apple", ready=True)
        before = self.record.read()
        for tail in (("--slim",), ("--slim", "--as", "alice"), ("--tasks", "--raw"),
                     ("--tasks", "--slim", "--shelf"), ("--tasks", "--slim", "--limit", "0")):
            with self.subTest(tail=tail):
                self.cli("status", *tail, success=False)
        error = self.cli("status", "--slim", success=False)
        self.assertIn("requires --idea or --tasks", error)
        error = self.cli("status", "--tasks", "--raw", success=False)
        self.assertIn("requires --idea", error)
        self.assertEqual(self.record.read(), before)

    def test_queue_marks_undispatchable_project_work_without_hiding_rows(self):
        state = {
            "house_id": "test-house", "name": "Test", "sequence": 1,
            "shelf": {"projects": {
                "active-proj": {"status": "active", "deadline": 9999},
                "dropped-proj": {"status": "dropped"},
                "finished-proj": {"status": "done"},
            }},
            "tasks": {
                "ordinary": {"status": "open", "ready": True, "generation": 0,
                             "owner": None, "until": 0},
                "active-work": {"status": "open", "ready": True, "generation": 0,
                                "owner": None, "until": 0, "project": "active-proj"},
                "dropped-work": {"status": "open", "ready": True, "generation": 0,
                                 "owner": None, "until": 0, "project": "dropped-proj"},
                "finished-work": {"status": "open", "ready": True, "generation": 0,
                                  "owner": None, "until": 0, "project": "finished-proj"},
                "gone-work": {"status": "open", "ready": True, "generation": 0,
                              "owner": None, "until": 0, "project": "gone-proj"},
            },
        }
        with patch("house.work_status.time.time", return_value=1000):
            page = task_page(state, "head", limit=10, offset=0)
            dropped_detail = task_detail(state, "head", "dropped-work")
            ordinary_detail = task_detail(state, "head", "ordinary")

        self.assertEqual(page["page"]["total"], 5)
        self.assertEqual(len(page["tasks"]), 5)
        self.assertEqual(page["omitted"], {"done": 0, "unqueued_open": 0})
        tasks = page["tasks"]
        self.assertTrue(tasks["ordinary"]["available"])
        self.assertTrue(tasks["ordinary"]["dispatchable"])
        self.assertNotIn("dispatch_reason", tasks["ordinary"])
        self.assertTrue(tasks["active-work"]["available"])
        self.assertTrue(tasks["active-work"]["dispatchable"])
        self.assertNotIn("dispatch_reason", tasks["active-work"])
        self.assertTrue(tasks["dropped-work"]["available"])
        self.assertFalse(tasks["dropped-work"]["dispatchable"])
        self.assertIn("dropped-proj", tasks["dropped-work"]["dispatch_reason"])
        self.assertIn("dropped", tasks["dropped-work"]["dispatch_reason"])
        self.assertNotIn("\n", tasks["dropped-work"]["dispatch_reason"])
        self.assertFalse(tasks["finished-work"]["dispatchable"])
        self.assertIn("finished-proj", tasks["finished-work"]["dispatch_reason"])
        self.assertFalse(tasks["gone-work"]["dispatchable"])
        self.assertIn("gone-proj", tasks["gone-work"]["dispatch_reason"])
        self.assertIn("not dispatchable", " ".join(page["limitations"]))
        self.assertFalse(dropped_detail["task"]["dispatchable"])
        self.assertIn("dropped-proj", dropped_detail["task"]["dispatch_reason"])
        self.assertIn("not dispatchable", " ".join(dropped_detail["limitations"]))
        self.assertTrue(ordinary_detail["task"]["dispatchable"])
        self.assertNotIn("dispatch_reason", ordinary_detail["task"])

    def test_finished_task_lookup_rejects_mixed_modes_and_invalid_queries(self):
        query = ("status", "--finished-task", "exact deletion bound")
        for options in (("--tasks",), ("--queue",), ("--shelf",), ("--snapshot",),
                        ("--wake-backlog", "0"), ("--idea", "example"), ("--since", "0"),
                        ("--base-at", "0"), ("--base-sha256", "example"), ("--limit", "1"),
                        ("--offset", "0"), ("--after", "example"), ("--scale", "house"),
                        ("--standing", "project")):
            with self.subTest(options=options):
                error = self.cli(*query, *options, success=False)
                self.assertIn("--finished-task cannot be combined", error)
        for words in ("", "the house task", "x" * 301):
            with self.subTest(words=words):
                error = self.cli("status", "--finished-task", words, success=False)
                self.assertIn("--finished-task needs specific words", error)
        for selector in ("project:", "project:clock before:0", "project:clock extra words"):
            with self.subTest(selector=selector):
                error = self.cli("status", "--finished-task", selector, success=False)
                self.assertIn("use project:PROJECT", error)
        error = self.cli("status", "--finished-task", "project:unknown", success=False)
        self.assertIn("unknown project: unknown", error)


class WorkStatusMailboxTests(MailboxCase):
    def test_fixed_client_lists_exact_project_finishes_and_continues_by_sequence(self):
        self.arrive()
        before = self.record.read()
        state = self.record.read_state()
        state["sequence"] = 100
        state["shelf"] = {"projects": {"clock": {}, "clock-extra": {}}}
        digest = "f" * 64

        def finished(sequence, project="clock"):
            return {"project": project, "status": "done", "finished_at": sequence,
                    "title": "Review clock trial", "artifacts": {"result.txt": {"sha256": digest}}}

        state["tasks"] = {f"work-{sequence}": finished(sequence) for sequence in range(20, 25)}
        state["tasks"].update({
            "work-20": dict(finished(20), artifacts={}),
            "unrelated": finished(30, "clock-extra"),
            "unfinished": {"project": "clock", "status": "claimed"},
        })

        def lookup(query):
            return self.call("status", "--finished-task", query, "--as", self.resident)

        def sequences(reply):
            return [row["finish_sequence"] for row in reply["candidates"]]

        with patch.object(self.record, "read_state", return_value=state):
            first = lookup("project:clock")
            self.assertEqual(sequences(first), [24, 23, 22, 21, 20])
            self.assertEqual(first["project"], "clock")
            self.assertIsNone(first["next_query"])
            self.assertEqual(first["candidates"][0]["read"], {"after": 23, "limit": 1})
            self.assertEqual(first["candidates"][0]["artifact_sha256"], {"result.txt": digest})
            self.assertEqual(first["candidates"][-1]["artifact_sha256"], {})
            self.assertEqual(sequences(lookup("review clock trial")), [30, 24, 23])
            self.assertEqual(sequences(lookup("Review Clock")), [30, 24, 23])

            state["tasks"].update({f"work-{n}": finished(n) for n in range(31, 38)})
            older = lookup("project:clock")
            self.assertEqual(sequences(older), [37, 36, 35, 34, 33, 32, 31, 24, 23, 22])
            state["tasks"]["later"] = finished(38)
            last = lookup(older["next_query"])
            self.assertEqual(sequences(last), [21, 20])
            self.assertIsNone(last["next_query"])

        self.assertEqual(self.record.read(), before)

    def test_fixed_client_tasks_accepts_as(self):
        self.arrive()
        self.call("task", "queued", "--as", self.resident, "--title", "queued",
                  "--description", "Exclusive fixture file", "--ready")
        with_as = self.call("status", "--tasks", "--as", self.resident)
        without_as = self.call("status", "--tasks")
        self.assertEqual(with_as["tasks"], {"queued": without_as["tasks"]["queued"]})
        self.assertEqual(list(with_as["tasks"]), ["queued"])

    def test_fixed_client_pages_without_changing_journal_or_saved_cursor(self):
        self.arrive()
        for name in ("second", "first"):
            self.call("task", name, "--as", self.resident, "--title", name,
                      "--description", "Exclusive fixture file", "--ready")
        before = self.record.read()
        first = self.call("status", "--tasks", "--limit", "1")
        second = self.call("status", "--tasks", "--limit", "1", "--offset", "1")
        self.assertEqual(list(first["tasks"]), ["first"])
        self.assertEqual(list(second["tasks"]), ["second"])
        self.assertEqual(first["source"]["journal_head"], before[2])
        self.collect(self.start("status", "--tasks", "--limit", "0"), success=False)
        self.assertEqual(self.record.read(), before)
        self.assertIn("lessons", self.call("status"))

    def test_fixed_client_accepts_assigned_identity_in_one_exchange(self):
        self.arrive()
        self.call("task", "queued", "--as", self.resident, "--title", "Queued task",
                  "--description", "Exclusive fixture file", "--ready")
        before = self.record.read()
        anonymous = self.call("status", "--tasks", "--limit", "1", "--offset", "0")
        receipts = set(self.responses.iterdir())

        assigned = self.call("status", "--tasks", "--as", self.resident,
                             "--limit", "1", "--offset", "0")
        assigned_receipts = set(self.responses.iterdir())
        self.assertEqual(len(assigned_receipts - receipts), 1)
        for page in (anonymous, assigned):
            page["source"].pop("as_of")
        self.assertEqual(assigned, anonymous)
        self.assertEqual(list(assigned["tasks"]), ["queued"])

        error = self.collect(self.start("status", "--tasks", "--as", "bob"), success=False)
        self.assertIn("this mailbox belongs to another resident", error)
        self.assertEqual(set(self.responses.iterdir()), assigned_receipts)
        self.assertEqual(self.record.read(), before)

    def test_finished_task_lookup_opens_exact_citations_through_fixed_client(self):
        self.arrive()
        expected = []
        title = "Verify the deletion bound replay"
        for name in ("replay", "proof"):
            task = f"saved-deletion-bound-{name}"
            path = f"{name}.txt"
            body = f"preserved calculation body for {name}".encode()
            (self.workspace / path).write_bytes(body)
            self.call("task", task, "--as", self.resident, "--title", title,
                      "--description", f"Own {path}")
            self.call("claim", task, "--as", self.resident, "--expect", "0", "--token", name)
            finish = self.call("finish", task, "--as", self.resident, "--token", name,
                               "--result", "The exact deletion bound matches the calculation.",
                               "--artifact", path)
            sequence = finish["sequence"]
            expected.append({
                "task": task,
                "title": title,
                "finish_sequence": sequence,
                "read": {"after": sequence - 1, "limit": 1},
                "artifact_sha256": {path: hashlib.sha256(body).hexdigest()},
            })
        self.call("task", "open-deletion-bound", "--as", self.resident,
                  "--title", "Verify the exact deletion bound", "--description", "Own open.txt")
        state, _, head = before = self.record.read()

        found = self.call("status", "--finished-task", "exact deletion bound", "--as", self.resident)
        self.assertEqual(found["source"], {"journal_head": head, "sequence": state["sequence"]})
        self.assertEqual(found["candidates"], expected[::-1])
        self.assertNotIn("preserved calculation body", json.dumps(found))
        self.assertNotIn("matches the calculation", json.dumps(found))
        for query, matches in (("BOUND Replay", expected[::-1]),
                               ("bound proof", expected[1:]),
                               ("deletion verify", []), ("verify bound", []),
                               ("exact deletion", []), ("bound bound", [])):
            with self.subTest(query=query):
                short = self.call("status", "--finished-task", query, "--as", self.resident)
                self.assertEqual(short["candidates"], matches)
        for candidate in found["candidates"]:
            citation = candidate["read"]
            page = self.call("read", "--as", self.resident, "--after", str(citation["after"]),
                             "--limit", str(citation["limit"]), "--raw")
            event, = page["events"]
            self.assertEqual((event["op"], event["sequence"], event["data"]["task"]),
                             ("finish", candidate["finish_sequence"], candidate["task"]))
            hashes = {path: artifact["sha256"] for path, artifact in event["data"]["artifacts"].items()}
            self.assertEqual(hashes, candidate["artifact_sha256"])

        miss = self.call("status", "--finished-task", "balloon folding patterns", "--as", self.resident)
        self.assertEqual(miss["candidates"], [])
        self.assertEqual(self.record.read(), before)

    def test_fixed_client_single_task_lookup_reads_without_history_job_or_cursor_change(self):
        self.arrive()
        self.call("task", "direct-open", "--as", self.resident, "--title", "Direct lookup",
                  "--description", "Own only sample.txt", "--ready")
        self.call("task", "direct-unqueued", "--as", self.resident, "--title", "Unqueued lookup",
                  "--description", "Own only other.txt")
        self.call("claim", "direct-unqueued", "--as", self.resident, "--expect", "0",
                  "--token", "mailbox-secret-token", "--seconds", "60")
        before = self.record.read()
        with patch("house.mailbox_jobs.enqueue") as enqueue:
            with_as = self.call("status", "--task", "direct-open", "--as", self.resident)
            without_as = self.call("status", "--task", "direct-open")
            claimed = self.call("status", "--task", "direct-unqueued", "--as", self.resident)
        enqueue.assert_not_called()
        self.assertEqual(with_as["task"], without_as["task"])
        self.assertEqual(with_as["task"]["description"], "Own only sample.txt")
        self.assertTrue(with_as["task"]["available"])
        self.assertFalse(claimed["task"]["available"])
        self.assertNotIn("mailbox-secret-token", json.dumps(claimed))
        self.assertEqual(self.record.read(), before)
