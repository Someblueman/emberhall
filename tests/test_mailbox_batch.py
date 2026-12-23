"""Exercise ordered batches through the fixed client and a disposable coordinator."""
import errno
import json
import re
import shlex
import time
import uuid
from unittest.mock import patch

from house import mailbox, mailbox_jobs, work_metrics
from house.home_work import client, room
from house.life import CONTROLLER
from scripts.mailbox_single_trip_baseline import Trial
from tests.test_mailbox import MailboxCase


class MailboxBatchTests(MailboxCase):
    def test_wake_brief_prints_flat_records_without_changing_json(self):
        payload = {
            "brief": {"sections": [{"title": "Ready", "rows": [{"id": "é", "anchor": 42}]}]},
            "first_page": {"lines": ["one", "two\nthree"]},
        }
        printed = mailbox.format_wake_brief(payload)
        self.assertEqual(json.loads(printed), payload)
        self.assertIn('{"id": "\\u00e9", "anchor": 42}', [line.strip() for line in printed.splitlines()])
        self.assertLess(len(printed.splitlines()), len(json.dumps(payload, indent=2).splitlines()))

    def setUp(self):
        super().setUp()
        self.trial = Trial(self)
        self.calls = [
            {"label": call.label, "argv": list(call.argv)} for call in self.trial.calls
        ]

    def batch(self, calls=None):
        return self.start("batch", "--as", self.resident, "--request", "123abc-ordinary-round",
                          "--data", json.dumps(self.calls if calls is None else calls))

    def wake_digest_calls(self):
        return [
            {"label": "123abc-wake", "argv": ["wake", "--as", self.resident, "--request", "123abc-wake"]},
            {"label": "123abc-context", "argv": ["digest", "--as", self.resident, "--limit", "5"]},
        ]

    def test_one_client_exchange_preserves_order_and_normal_finish_receipt(self):
        self.record._mailbox_runtime = self.runtime
        result = self.collect(self.batch())
        self.assertEqual([slot["status"] for slot in result["slots"]], ["ok"] * 10)
        finish = result["slots"][5]["response"]["result"]
        receipt = result["slots"][6]["response"]["result"]
        self.assertEqual(receipt["sequence"], finish["sequence"])
        self.assertEqual([], mailbox_jobs.jobs(self.record))
        self.assertEqual(len(list(self.responses.glob("*.json"))), 1)
        before = self.record.read()[2]
        self.assertEqual(self.collect(self.batch()), result)
        self.assertEqual(self.record.read()[2], before)

    def test_equals_form_mutation_reuses_standalone_receipt(self):
        label = "123abc-equals"
        argv = ["say", "One journal entry.", "--as", self.resident, f"--request={label}"]
        result = self.collect(self.batch([{"label": label, "argv": argv}]))
        slot = result["slots"][0]
        self.assertEqual(slot["id"], mailbox.alias_id(label))
        before = self.record.read()[2]
        self.assertEqual(self.call(*argv), slot["response"]["result"])
        self.assertEqual(self.record.read()[2], before)

    def test_explorer_read_pickups_group_batch_slots_and_preserve_legacy_counts(self):
        read = ["read", "--as", self.resident, "--limit", "5", "--slim"]
        digest = ["digest", "--as", self.resident, "--limit", "5", "--brief"]
        calls = [{"label": "123abc-read", "argv": read}, {"label": "123abc-digest", "argv": digest}]
        started = time.time()
        batch = self.collect(self.batch(calls))
        self.assertEqual(self.collect(self.batch(calls)), batch)
        direct = self.call(*read)
        finished = time.time()

        observed = work_metrics.waiting(self.private, self.run, started, finished, explorer=True)
        self.assertEqual(3, observed["journal_read_replies"])
        self.assertEqual(2, observed["journal_read_pickups"])
        bodies = [direct, *(slot["response"]["result"] for slot in batch["slots"])]
        self.assertEqual(sum(len(json.dumps(body).encode()) for body in bodies),
                         observed["journal_read_result_bytes"])

        key = batch["slots"][0]["id"]
        path = self.private / self.run / "mailbox" / f"{key}.json"
        saved = json.loads(path.read_text())
        del saved["read_batch"]
        path.write_text(json.dumps(saved))
        legacy = work_metrics.waiting(self.private, self.run, started, finished, explorer=True)
        self.assertNotIn("journal_read_pickups", legacy)
        self.assertEqual(legacy, {key: value for key, value in observed.items()
                                  if key != "journal_read_pickups"})

    def test_returning_resident_can_wake_and_read_in_one_exchange(self):
        cursor = self.trial.cursor
        self.record.append("sleep", self.resident, {"through": cursor, "note": "Returning later."})
        wake = ["wake", "--as", self.resident, "--request", "123abc-wake"]
        read = ["read", "--as", self.resident, "--limit", "5"]
        calls = [
            {"label": "123abc-wake", "argv": wake},
            {"label": "123abc-context", "argv": [*read, "--slim"]},
        ]

        result = self.collect(self.batch(calls))
        self.assertEqual(len(list(self.responses.glob("*.json"))), 1)
        self.assertEqual([slot["status"] for slot in result["slots"]], ["ok", "ok"])
        wake_reply, page = [slot["response"]["result"] for slot in result["slots"]]
        self.assertEqual(page["source"]["after"], cursor)
        self.assertEqual(page["cursor"]["through"], wake_reply["sequence"])
        self.assertTrue(page["lines"][-1].startswith(f"{wake_reply['sequence']} | wake | "))

        self.assertEqual(self.call(*wake), wake_reply)
        self.assertEqual(self.call(*read), page)
        self.assertEqual(len(list(self.responses.glob("*.json"))), 3)
        self.assertEqual(self.collect(self.batch(calls)), result)
        state, events, _ = self.record.read()
        self.assertTrue(state["residents"][self.resident]["awake"])
        self.assertEqual(state["residents"][self.resident]["cursor"], cursor)
        self.assertEqual(sum(event["op"] == "wake" for event in events), 1)

    def test_returning_resident_can_wake_and_digest_in_one_exchange(self):
        cursor = self.trial.cursor
        self.record.append("sleep", self.resident, {"through": cursor, "note": "Returning later."})
        calls = self.wake_digest_calls()

        result = self.collect(self.batch(calls))

        self.assertEqual(len(list(self.responses.glob("*.json"))), 1)
        self.assertEqual([slot["status"] for slot in result["slots"]], ["ok", "ok"])
        wake, digest = [slot["response"]["result"] for slot in result["slots"]]
        self.assertEqual(digest["cursor"]["through"], wake["sequence"])
        self.assertEqual(digest["cursor"]["latest"], wake["sequence"])
        self.assertEqual(self.call(*calls[1]["argv"]), digest)
        self.assertEqual(self.collect(self.batch(calls)), result)
        state, events, _ = self.record.read()
        self.assertEqual(state["residents"][self.resident]["cursor"], cursor)
        self.assertEqual(sum(event["op"] == "wake" for event in events), 1)

    def test_wake_and_digest_use_cheap_pass_without_entering_read_only_pass(self):
        cursor = self.trial.cursor
        self.record.append("sleep", self.resident, {"through": cursor, "note": "Returning later."})
        key = mailbox.fingerprint(["batch", "123abc-ordinary-round"])
        request = self.requests / (key + ".json")
        request.write_text(json.dumps({"version": 2, "id": key, "calls": self.wake_digest_calls()}))

        self.assertEqual(mailbox.service(self.record, self.private, self.run, commands=mailbox.LIGHT_COMMANDS), 0)
        self.assertTrue(request.exists())
        self.assertEqual(mailbox.service(self.record, self.private, self.run, commands=mailbox.CHEAP_COMMANDS), 1)
        result = json.loads((self.responses / request.name).read_text())["result"]
        self.assertEqual([slot["status"] for slot in result["slots"]], ["ok", "ok"])

    def test_other_batches_are_not_classified_as_wake(self):
        wake, digest = self.wake_digest_calls()
        for calls in (self.calls, [digest], [digest, wake], [wake, digest, digest], [wake, None]):
            with self.subTest(calls=calls):
                self.assertIsNone(mailbox.request_command({"version": 2, "calls": calls}))

    def test_rejection_stops_suffix_and_pins_batch_payload(self):
        self.calls[7]["argv"][3] = "42"
        result = self.collect(self.batch())
        self.assertEqual([slot["status"] for slot in result["slots"]],
                         ["ok"] * 7 + ["rejected", "unattempted", "unattempted"])
        self.assertIsNone(self.trial.saved(self.trial.calls[8]))
        self.assertEqual(self.collect(self.batch()), result)
        self.calls[7]["argv"][3] = "0"
        self.assertIn("reused with different content", self.collect(self.batch(), success=False))

    def test_exchange_retries_request_retirement_and_reply_replacement(self):
        key = mailbox.alias_id("123abc-replaced-batch")
        name = key + ".json"
        request = {"version": 2, "id": key, "calls": self.calls}
        signature = mailbox.fingerprint(request)
        reply = {"id": key, "sha256": signature, "ok": True, "result": "old"}
        request_path, reply_path = self.requests / name, self.responses / name

        with mailbox.directory(self.requests) as requests, mailbox.directory(self.responses) as responses:
            mailbox.write_json(requests, name, request, mailbox.MAX_REQUEST)
            mailbox.write_json(responses, name, reply, mailbox.MAX_RESPONSE)
            request_inode, reply_inode = request_path.stat().st_ino, reply_path.stat().st_ino
            fstat = mailbox.os.fstat
            retired = replaced = False

            def change_open_entry(handle):
                nonlocal retired, replaced
                info = fstat(handle)
                if info.st_ino == request_inode and not retired:
                    retired = True
                    request_path.unlink()
                if info.st_ino == reply_inode and not replaced:
                    replaced = True
                    mailbox.write_json(responses, name, dict(reply, result="current"), mailbox.MAX_RESPONSE)
                return info

            with patch.object(mailbox.os, "fstat", side_effect=change_open_entry):
                result = mailbox.exchange(self.workspace, request, signature, timeout=2)

        self.assertTrue(retired and replaced)
        self.assertEqual(json.loads(request_path.read_text()), request)
        self.assertEqual(result, "current")

    def test_prevalidation_prevents_work_when_a_late_actor_is_wrong(self):
        self.calls[-1]["argv"][2] = "other-resident"
        before = self.record.read()[2]
        self.assertIn("belongs to another resident", self.collect(self.batch(), success=False))
        self.assertEqual(self.record.read()[2], before)
        self.assertEqual(list(self.requests.iterdir()), [])

    def test_interrupted_progress_recovers_finish_without_duplicate(self):
        write_json = mailbox.write_json
        interrupted = False

        def lose_finish_slot(fd, name, value, limit):
            nonlocal interrupted
            if name == "slot-5.json" and not interrupted:
                interrupted = True
                raise RuntimeError("simulated coordinator interruption")
            return write_json(fd, name, value, limit)

        client = self.batch()
        deadline = time.monotonic() + 5
        while not list(self.requests.glob("*.json")):
            if time.monotonic() >= deadline:
                self.fail("client did not submit")
            time.sleep(0.02)
        with patch.object(mailbox, "write_json", side_effect=lose_finish_slot):
            with self.assertRaisesRegex(RuntimeError, "interruption"):
                mailbox.service(self.record, self.private, self.run)
        self.assertTrue(interrupted)
        original = self.trial.saved(self.trial.calls[5])
        # Reopen the coordinator's record to exercise persisted progress.
        self.record = type(self.record)(self.record.root)
        result = self.collect(client)
        self.assertEqual(result["slots"][5]["response"], original["response"])
        _, events, _ = self.record.read()
        self.assertEqual(sum(event["op"] == "finish" for event in events), 1)

    def test_compact_reply_can_retrieve_original_slot(self):
        full = self.collect(self.batch())
        bound = max(len(json.dumps(slot["response"]).encode()) for slot in full["slots"]) + 1024
        next(self.responses.glob("*.json")).unlink()
        with patch.object(mailbox, "MAX_RESPONSE", bound):
            result = self.collect(self.batch())
            self.assertTrue(result["results_omitted"])
            self.assertEqual(result["slots"][5]["status"], "ok")
            retained = self.call("batch-result", "--request", "123abc-ordinary-round",
                                 "--as", self.resident, "--slot", "5")
            self.assertEqual(retained["result"],
                             self.trial.saved(self.trial.calls[5])["response"]["result"])

    def test_storage_error_after_finish_commit_keeps_batch_queued(self):
        finish_name = self.trial.calls[5].key + ".json"
        write_json = mailbox.write_json
        injected = False

        def lose_receipt(fd, name, value, limit):
            nonlocal injected
            if name == finish_name and "response" in value and not injected:
                injected = True
                raise OSError(errno.ENOSPC, "test storage fault")
            return write_json(fd, name, value, limit)

        with patch.object(mailbox, "write_json", side_effect=lose_receipt):
            result = self.collect(self.batch())
        self.assertTrue(injected)
        self.assertEqual([slot["status"] for slot in result["slots"]], ["ok"] * 10)
        finish = result["slots"][5]["response"]["result"]
        receipt = result["slots"][6]["response"]["result"]
        self.assertTrue(finish["replayed"])
        self.assertEqual(finish["sequence"], receipt["sequence"])
        _, events, _ = self.record.read()
        self.assertEqual(sum(event["op"] == "finish" for event in events), 1)


class WakeBriefBatchTests(MailboxCase):
    def batch(self, calls):
        return self.start("batch", "--as", self.resident, "--request", "123abc-wake-brief",
                          "--data", json.dumps(calls))

    def test_status_brief_rides_a_batch_with_the_first_page(self):
        self.record.append("arrive", self.resident, {"name": "Fixture"})
        head = self.record.read()[0]["sequence"]
        calls = [
            {"label": "brief", "argv": ["status", "--wake-backlog", str(head), "--as", self.resident]},
            {"label": "page", "argv": ["read", "--slim", "--after", str(head), "--as", self.resident]},
        ]
        result = self.collect(self.batch(calls))
        self.assertEqual([slot["status"] for slot in result["slots"]], ["ok", "ok"])
        brief, page = [slot["response"]["result"] for slot in result["slots"]]
        self.assertEqual(brief["gap"], 0)
        self.assertEqual(page["cursor"]["through"], head)
        self.assertIsNone(page["next"])

    def test_wake_brief_client_returns_count_pointer_and_queue_in_one_call(self):
        self.record.append("arrive", self.resident, {"name": "Fixture"})
        head = self.record.read()[0]["sequence"]
        self.record.append("say", self.resident, {"text": "meanwhile at the hearth"})
        result = self.collect(self.start(
            "wake-brief", "--as", self.resident, "--request", "wake-brief-run",
            "--after", str(head)))
        self.assertEqual(len(list(self.responses.glob("*.json"))), 1)
        self.assertEqual(result["unread"], 1)
        self.assertEqual(result["after"], head)
        self.assertIsNone(result["next_page"])  # one page reached head
        self.assertEqual(result["brief"]["gap"], 1)
        self.assertTrue(any(section["title"].startswith("Ready")
                            for section in result["brief"]["sections"]))
        self.assertTrue(result["first_page"]["lines"][0].startswith(f"{head + 1} | say | "))

    def test_tail_wake_brief_replaces_two_pickups_and_preserves_saved_cursor(self):
        cursor = self.arrive()["sequence"]
        self.record.append("sleep", self.resident, {"through": cursor, "note": "Returning later."})
        self.record.append("wake", self.resident, {})
        self.call("task", "ready-work", "--as", self.resident, "--ready",
                  "--title", "Ready work", "--description", "A fixture task.")
        for number in range(41):
            self.record.append("say", self.resident, {"text": f"Journal entry {number}."})
        state, _, head = self.record.read()
        latest = state["sequence"]
        self.assertEqual(state["residents"][self.resident]["cursor"], cursor)
        before = set(self.responses.glob("*.json"))

        brief = self.call("status", "--wake-backlog", str(cursor), "--as", self.resident)
        page = self.call("read", "--tail", "--slim", "--limit", "40",
                         "--skip-bookkeeping", "--as", self.resident)
        after_separate = set(self.responses.glob("*.json"))
        plain = self.call("wake-brief", "--after", str(cursor), "--as", self.resident)
        self.assertEqual(plain["first_page"]["cursor"]["first_sequence"], cursor + 1)
        after_plain = set(self.responses.glob("*.json"))
        result = self.call("wake-brief", "--tail", "--after", str(cursor), "--as", self.resident)
        after_batch = set(self.responses.glob("*.json"))

        self.assertEqual(len(after_separate - before), 2)
        self.assertEqual(len(after_plain - after_separate), 1)
        self.assertEqual(len(after_batch - after_plain), 1)
        # The batch brief dedups rows printed in the preview; queue sections
        # and the named total stay identical to the standalone brief.
        self.assertEqual(result["brief"]["sections"], brief["sections"])
        standalone = brief["gap_digest"]
        self.assertEqual(result["significant_count"],
                         len(standalone["significant"]) + standalone["omitted"])
        self.assertIn("ready-work", {row["id"] for section in brief["sections"] for row in section["rows"]})
        self.assertEqual(result["latest_page"], page)
        self.assertEqual(result["after"], cursor)
        self.assertEqual(result["unread"], latest - cursor)
        self.assertEqual(len(page["lines"]), 40)
        self.assertEqual(page["cursor"]["first_sequence"], latest - 39)
        self.assertGreater(page["cursor"]["first_sequence"], cursor + 1)
        self.assertEqual(page["cursor"]["through"], latest)
        self.assertEqual(result["read_from_saved_cursor"],
                         f"read --as {self.resident} --after {cursor} --limit {latest - cursor} --slim")
        self.assertEqual(self.record.read()[2], head)

    def test_wake_brief_rejects_bad_alias(self):
        errors = self.collect(self.start(
            "wake-brief", "--as", self.resident, "--request", "Bad Alias!",
            "--after", "0"), success=False)
        self.assertIn("lowercase request alias", errors)

    def test_filtered_tail_rejects_explicit_after(self):
        errors = self.collect(self.start(
            "read", "--as", self.resident, "--tail", "--limit", "40",
            "--skip-bookkeeping", "--after", "0", "--slim"), success=False)
        self.assertIn("read --tail excludes --after", errors)


def _line_sequences(lines):
    return [int(match.group(1)) for line in lines
            if (match := re.match(r"(\d+) \|", line))]


class WakeBriefDedupTests(MailboxCase):
    def test_staged_wake_deduplicates_and_preserves_failures(self):
        cursor = self.arrive()["sequence"]
        actor = ("--as", self.resident)
        self.call("sleep", *actor, "--through", str(cursor), "--note", "Away.")
        skip_seqs, fail_seqs = [], []
        self.record.append("life", CONTROLLER, {
            "kind": "budget", "agent": "codex", "until": time.time() + 3600,
            "reason": "PRIVATE_BUDGET",
        })
        skip_seqs.append(self.record.read_state()["sequence"])
        for text in [
            'house-mailbox-time-v1 {"run":"ok-run"}',
            'house-home-result-v1 {"run":"ok-run","outcome":"success","exit_code":0}',
            'house-assignment-v1 {"run":"ok-run"}',
        ]:
            self.record.append("say", "watch-keeper", {"text": text})
            skip_seqs.append(self.record.read_state()["sequence"])
        self.record.append("say", "alice", {
            "text": 'house-integration-v1 {"status":"integrated","private":"PRIVATE_SUCCESS"}',
        })
        skip_seqs.append(self.record.read_state()["sequence"])
        for text in [
            'house-home-result-v1 {"run":"bad-run","outcome":"failed","exit_code":1}',
            'house-integration-v1 {"run":"bad-run","status":"rejected","test_exit":1,"private":"PRIVATE_FAILURE"}',
        ]:
            self.record.append("say", "watch-keeper", {"text": text})
            fail_seqs.append(self.record.read_state()["sequence"])
        self.record.append("say", "alice", {"text": "Heads up: failure above."})
        self.record.append("say", self.resident, {"text": "Back at the hearth."})
        self.call("wake", *actor, "--request", "dedup-wake")
        before = set(self.responses.glob("*.json"))
        result = self.call("wake-brief", *actor, "--after", str(cursor))
        self.assertEqual(len(set(self.responses.glob("*.json")) - before), 1)
        self.assertNotIn("PRIVATE_", json.dumps(result))
        self.assertIn("integration recorded failure", json.dumps(result))
        preview_seqs = _line_sequences(result["first_page"]["lines"])
        gap = set(range(cursor + 1, result["head_sequence"] + 1))
        self.assertTrue(set(skip_seqs).isdisjoint(preview_seqs))
        self.assertTrue(set(fail_seqs) <= set(preview_seqs))
        self.assertEqual(gap - set(preview_seqs), set(skip_seqs))
        deduped = result["brief"]["gap_digest"]
        self.assertEqual(set(preview_seqs) & {row["sequence"] for row in deduped["significant"]}, set())
        self.assertGreater(deduped["omitted"], 0)
        exact = shlex.split(result["read_exact"])
        self.assertIn("--full", exact)
        full = self.call(*exact)
        full_seqs = [event["sequence"] for event in full["events"]]
        self.assertTrue(set(fail_seqs) <= set(full_seqs))
        print(f"Staged dedup: preview {len(preview_seqs)} lines, "
              f"duplicates 0, exact {len(full_seqs)} events")

    def test_covered_tail_offers_contiguous_catch_up(self):
        saved = self.arrive()["sequence"]
        actor = ("--as", self.resident)
        self.call("sleep", *actor, "--through", str(saved), "--note", "Away.")
        cursor = self.record.read_state()["sequence"]
        self.record.append("say", "watch-keeper",
                           {"text": 'house-mailbox-time-v1 {"run":"ok-run"}'})
        fail_seq = cursor + 2
        self.record.append("say", "watch-keeper",
                           {"text": 'house-home-result-v1 {"run":"bad-run","outcome":"failed","exit_code":1}'})
        self.record.append("say", "alice", {"text": "After the failure."})
        self.call("wake", *actor, "--request", "covered-wake")
        raw_tail, _ = self.record.read_page(self.resident, after=None, limit=100, tail=True)
        self.assertIn(cursor, {event["sequence"] for event in raw_tail["events"]})
        self.assertEqual(raw_tail["through"], self.record.read_state()["sequence"])
        result = self.call("wake-brief", *actor, "--after", str(cursor))
        preview_seqs = _line_sequences(result["first_page"]["lines"])
        self.assertIn(fail_seq, preview_seqs)
        self.assertNotIn(cursor + 1, preview_seqs)
        self.assertGreater(result["first_page"]["source"]["after"], cursor)
        self.assertEqual(result["next_page"],
                         f"read --as {self.resident} --after {cursor} --limit {result['head_sequence'] - cursor} --slim")
        resumed = self.call(*shlex.split(result["next_page"]))
        resumed_seqs = _line_sequences(resumed["lines"])
        self.assertIn(fail_seq, resumed_seqs)
        self.assertEqual(resumed_seqs, sorted(resumed_seqs))
        self.assertEqual(resumed["cursor"]["through"], result["head_sequence"])
        self.assertEqual(self.record.read()[0]["residents"][self.resident]["cursor"], saved)

    def test_failed_run_finish_survives_filtering(self):
        self.enterContext(patch("house.life.return_eligible", return_value=True))
        self.enterContext(patch("house.source_delivery.enabled", return_value=True))
        cursor = self.arrive()["sequence"]
        actor = ("--as", self.resident)
        self.call("sleep", *actor, "--through", str(cursor), "--note", "Away.")
        self.record.append("say", "alice", {"text": "Pre-failure note."})
        self.record.append("life", "watch-keeper", {
            "kind": "run-finish", "run": self.run, "outcome": "failed",
            "exit_code": 1, "usage": {}, "elapsed_seconds": 1,
        })
        finish_seq = self.record.read_state()["sequence"]
        self.run = uuid.uuid4().hex
        self.record.append("life", CONTROLLER, {
            "kind": "run-start", "run": self.run, "resident": self.resident,
            "agent": "codex", "model": "gpt-6.1-sol", "source_head": self.base,
            "workspace": "residents/" + self.run, "policy_revision": "synthetic-test-policy",
            "mode": "work",
        })
        self.record.append("life", CONTROLLER, {"kind": "run-launched", "run": self.run, "pgid": 2})
        self.workspace = room(self.record, self.private, self.run, self.base)
        self.client = client(self.record, self.workspace, self.resident, self.runtime)
        self.record.append("wake", self.resident, {})
        self.record.append("say", "alice", {"text": "Failure noted."})
        result = self.call("wake-brief", *actor, "--after", str(cursor))
        preview_seqs = _line_sequences(result["first_page"]["lines"])
        self.assertIn(finish_seq, preview_seqs)
        self.assertIn(str(finish_seq), shlex.split(result["read_exact"] or ""))
        full = self.call(*shlex.split(result["read_exact"]))
        self.assertIn(finish_seq, [event["sequence"] for event in full["events"]])


def brief_payload(gap, cursor=121391):
    return {"cursor": cursor, "head_sequence": cursor + gap, "gap": gap,
            "journal_head": "head", "sections": [{"title": "Ready unclaimed work (current)",
            "rows": [], "omitted": 0}], "note": "test"}


def page_payload(after, through):
    return {
        "cursor": {
            "through": through, "latest": through, "has_more": False, "gaps": [],
            "event_count": through - after, "first_sequence": after + 1,
            "last_sequence": through,
        },
        "source": {"after": after, "journal_head": "head"},
        "lines": [f"{seq} | say | mailbox-resident | hi" for seq in range(after + 1, through + 1)],
        "next": None,
        "note": "test",
    }


class MergeWakeBriefTests(MailboxCase):
    def test_short_gap_excludes_every_already_read_event(self):
        for gap in (0, 1, 30):
            for tail in (False, True):
                with self.subTest(gap=gap, tail=tail):
                    cursor = 121391
                    head = cursor + gap
                    page = page_payload(head - (40 if tail else 100), head)
                    result = mailbox.merge_wake_brief(
                        self.resident, cursor, brief_payload(gap), page, tail=tail)
                    preview = result["latest_page" if tail else "first_page"]
                    self.assertEqual(result["unread"], gap)
                    self.assertEqual(result["head_sequence"], head)
                    self.assertEqual(preview["source"]["after"], cursor)
                    self.assertEqual(preview["cursor"]["through"], head)
                    self.assertEqual(preview["cursor"]["event_count"], gap)
                    self.assertEqual(preview["cursor"]["first_sequence"], cursor + 1 if gap else None)
                    self.assertEqual(preview["cursor"]["last_sequence"], head if gap else None)
                    self.assertEqual(preview["lines"], page["lines"][-gap:] if gap else [])
                    if not tail:
                        self.assertIsNone(result["next_page"])

    def test_wake_brief_calls_shape(self):
        calls = mailbox.wake_brief_calls(self.resident, 121391)
        self.assertEqual([call["label"] for call in calls], ["brief", "page"])
        self.assertEqual(calls[0]["argv"],
                         ["status", "--wake-backlog", "121391", "--as", self.resident])
        self.assertEqual(calls[1]["argv"],
                         ["read", "--slim", "--tail", "--limit", "100",
                          "--skip-bookkeeping", "--as", self.resident])
        self.assertIn("status", mailbox.BATCH_COMMANDS)


class BatchStatusSafetyTests(MailboxCase):
    """Full-history status variants must never run inline inside a batch."""

    def batch(self, calls, request="123abc-status-safety"):
        return self.start("batch", "--as", self.resident, "--request", request,
                          "--data", json.dumps(calls))

    def test_full_history_status_rejected_at_the_gate(self):
        import house.record as record_module
        calls = [
            {"label": "expensive", "argv": ["status", "--covered-research",
                                            "house-choice-20261213-covered-research-or-leaf-row",
                                            "--before-window", "1:10", "--after-window", "11:20",
                                            "--as", self.resident]},
        ]
        with patch.object(record_module.Record, "read", side_effect=AssertionError("full history read")):
            with self.assertRaisesRegex(ValueError, "full journal history"):
                mailbox.batch_calls({"calls": calls}, self.record.root, self.workspace, self.resident)

    def test_since_status_rejected_at_the_gate(self):
        calls = [
            {"label": "expensive", "argv": ["status", "--since", "10",
                                            "--base-at", "0", "--base-sha256", "0" * 64,
                                            "--as", self.resident]},
        ]
        with self.assertRaisesRegex(ValueError, "full journal history"):
            mailbox.batch_calls({"calls": calls}, self.record.root, self.workspace, self.resident)

    def test_slow_full_history_status_cannot_stall_mailbox_service(self):
        import house.record as record_module
        self.record.append("arrive", self.resident, {"name": "Fixture"})
        screens = 0

        def counting_read(record, *args, **kwargs):
            nonlocal screens
            screens += 1
            raise AssertionError("full history read must not run during batch validation")

        calls = [
            {"label": "digest-first", "argv": ["digest", "--as", self.resident, "--limit", "5"]},
            {"label": "expensive", "argv": ["status", "--covered-research",
                                            "house-choice-20261213-covered-research-or-leaf-row",
                                            "--before-window", "1:10", "--after-window", "11:20",
                                            "--as", self.resident]},
        ]
        process = self.batch(calls)
        with patch.object(record_module.Record, "read", counting_read):
            errors = self.collect(process, success=False)
        self.assertEqual(screens, 0)
        self.assertIn("full journal history", errors)
        # service continues: an ordinary batch right after still serves.
        ok_calls = [{"label": "digest-first", "argv": ["digest", "--as", self.resident, "--limit", "5"]}]
        result = self.collect(self.batch(ok_calls, request="123abc-status-safety-ok"))
        self.assertEqual([slot["status"] for slot in result["slots"]], ["ok"])

    def test_supported_status_matches_solo_result(self):
        self.record.append("arrive", self.resident, {"name": "Fixture"})
        head = self.record.read()[0]["sequence"]
        argv = ["status", "--wake-backlog", str(head), "--as", self.resident]
        calls = [{"label": "brief", "argv": argv}]
        result = self.collect(self.batch(calls))
        self.assertEqual([slot["status"] for slot in result["slots"]], ["ok"])
        batched = result["slots"][0]["response"]["result"]
        solo = self.call(*argv)
        self.assertEqual(batched, solo)
