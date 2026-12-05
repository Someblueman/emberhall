"""Run the sequential arm against disposable source-checkout mailboxes."""

import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
import platform
import subprocess
import time
from unittest.mock import patch

from house import mailbox, record_work
from tests.test_mailbox import MailboxCase


ARTIFACT = "field-note.txt"
ARTIFACT_TEXT = "The room was inspected and the field note is ready.\n"
TOKEN = "fixture-claim-token"
STALE = "claim-followup"
NEXT_TOKEN = "fixture-next-claim-token"
EXPECTED_BATCH = {
    "stale-claim": "Keep prior writes and return the stale rejection in its slot.",
    "stopped-suffix": "Mark the suffix unattempted and give it no receipts or effects.",
    "changed-payload": "Reject changed content against a used identity and preserve the original.",
    "cached-rejection": "Return the original rejection without redispatching that slot.",
    "post-commit": "Recover the committed slot by identity without another append.",
    "bounded-response": "Preserve slot identity and the committed receipt when a response is bounded.",
}


@dataclass(frozen=True)
class Call:
    label: str
    argv: tuple[str, ...]

    @property
    def key(self):
        # Read keys are normally random. Pin them in the trial for comparison.
        return mailbox.alias_id(self.label)


def workload(actor, seed_cursor):
    """Return transport-independent labels and complete resident command arguments."""
    def read(label, cursor):
        return Call(label, ("read", "--as", actor, "--after", str(cursor), "--limit", "20"))

    def write(label, command, *args):
        return Call(label, (command, *args, "--as", actor, "--request", label))

    return (
        read("read-open", seed_cursor - 2),
        write("claim-note", "claim", "file-note", "--expect", "0", "--token", TOKEN,
              "--seconds", "600"),
        write("say-progress", "say", "Inspection complete. Filing the field note next."),
        read("read-progress", seed_cursor + 1),
        write("renew-note", "renew", "file-note", "--token", TOKEN, "--seconds", "600"),
        write("finish-note", "finish", "file-note", "--token", TOKEN,
              "--result", "Filed the inspection note.", "--artifact", ARTIFACT),
        Call("receipt-note", ("receipt", "finish-note")),
        write(STALE, "claim", "followup", "--expect", "0", "--token", TOKEN, "--seconds", "600"),
        write("release-followup", "release", "followup", "--token", TOKEN,
              "--note", "Leaving the follow-up for the next resident."),
        read("read-close", seed_cursor + 1),
    )


def seed(fixture):
    fixture.record.append("arrive", fixture.resident, {"name": "Fixture"})
    for task, title in (("file-note", "File a field note"), ("followup", "Check the next room")):
        fixture.record.append("task", fixture.resident, {
            "task": task, "title": title, "description": "A bounded inspection workflow.",
        })
    (fixture.workspace / ARTIFACT).write_text(ARTIFACT_TEXT, encoding="utf-8")
    return mailbox.snapshot(fixture.record)[0]["sequence"]


class Trial:
    def __init__(self, fixture):
        self.fixture = fixture
        self.record = fixture.record
        self.cursor = seed(fixture)
        self.calls = workload(fixture.resident, self.cursor)

    def saved(self, call):
        try:
            return mailbox.lookup_receipt(self.fixture.private, self.fixture.run, call.key)
        except FileNotFoundError:
            return None

    def checkpoint(self, *calls):
        # Use a separate reader so observing a failure cannot warm the serving reader.
        state, events, head = type(self.record)(self.record.root).read()
        return {
            "head": head, "sequence": state["sequence"],
            "tasks": {name: state["tasks"][name] for name in ("file-note", "followup")},
            "events_since_seed": events[self.cursor:],
            "journal_receipts": {
                call.label: state["receipts"].get(self.canonical(call))
                for call in (*self.calls, *calls)
            },
            "mailbox_receipts": {call.label: self.saved(call) for call in calls},
        }

    def canonical(self, call):
        return f"mailbox-{self.fixture.run}-{call.key}"

    def send(self, call):
        """Stage one real envelope, run one mailbox service tick, observe its reply."""
        reply = self.fixture.responses / (call.key + ".json")
        reply.unlink(missing_ok=True)
        before = record_work.snapshot(self.record)
        record_type = type(self.record)
        replay = record_type._replay_from
        replay_seconds = 0.0
        dispatch = mailbox.dispatch
        dispatch_calls = 0

        def timed_replay(record, *args):
            nonlocal replay_seconds
            started = time.perf_counter()
            try:
                return replay(record, *args)
            finally:
                replay_seconds += time.perf_counter() - started

        def count_dispatch(*args, **kwargs):
            nonlocal dispatch_calls
            dispatch_calls += 1
            return dispatch(*args, **kwargs)

        with (patch.object(record_type, "_replay_from", timed_replay),
              patch.object(mailbox, "dispatch", count_dispatch)):
            start = time.perf_counter()
            with mailbox.directory(self.fixture.requests) as requests:
                mailbox.write_json(requests, call.key + ".json", {
                    "version": 1, "id": call.key, "argv": list(call.argv),
                }, mailbox.MAX_REQUEST)
            service_start = time.perf_counter()
            served = mailbox.service(self.record, self.fixture.private, self.fixture.run)
            service_end = time.perf_counter()
            if served != 1:
                raise RuntimeError(f"expected one mailbox response for {call.label}, got {served}")
            response = json.loads(reply.read_bytes())
            end = time.perf_counter()
        saved = self.saved(call)
        # A conflicting payload leaves only the original envelope's clock.
        matching_receipt = saved and saved["sha256"] == mailbox.fingerprint(list(call.argv))
        return {
            "label": call.label, "argv": call.argv, "response": response,
            "mailbox_receipt": saved, "request_envelopes": 1, "response_envelopes": served,
            "dispatch_calls": dispatch_calls,
            "record_work": record_work.difference(before, record_work.snapshot(self.record)),
            "seconds": {
                "elapsed": end - start, "service": service_end - service_start,
                "replay": replay_seconds,
                "queue_to_first_seen": (
                    saved["first_seen"] - saved["queued_at"] if matching_receipt else None
                ),
            },
        }


class Interrupted(Exception):
    """Cut the controller tick before its first response persistence."""


def exercise(trial, scenario):
    if scenario == "ordinary":
        rows = [trial.send(call) for call in trial.calls]
        return {"rows": rows, "after": trial.checkpoint()}

    target = {
        "stale-claim": 7, "stopped-suffix": 7, "cached-rejection": 7,
        "changed-payload": 2, "post-commit": 5, "bounded-response": 3,
    }[scenario]
    prefix = [trial.send(call) for call in trial.calls[:target]]
    call = trial.calls[target]
    outcome = {"prefix": prefix, "expected_batch": EXPECTED_BATCH[scenario]}

    if scenario == "post-commit":
        write = mailbox.write_json

        def cut(fd, name, value, limit):
            if name == call.key + ".json" and "request" in value and "response" in value:
                raise Interrupted
            return write(fd, name, value, limit)

        with patch.object(mailbox, "write_json", cut):
            try:
                trial.send(call)
            except Interrupted:
                pass
            else:
                raise RuntimeError("post-commit interruption did not fire")
        outcome["delivered_before_retry"] = (trial.fixture.responses / (call.key + ".json")).exists()
        outcome["before"] = trial.checkpoint(call)
        trial.record = type(trial.record)(trial.record.root)
        outcome["retry"] = trial.send(call)
        if (outcome["delivered_before_retry"]
                or "response" in outcome["before"]["mailbox_receipts"][call.label]
                or outcome["retry"]["response"]["result"] != {
                    "request": trial.canonical(call),
                    "sequence": outcome["before"]["journal_receipts"][call.label],
                    "replayed": True,
                }):
            raise RuntimeError("post-commit retry did not recover the original journal receipt")
    elif scenario == "bounded-response":
        outcome["first"] = trial.send(call)
        outcome["before"] = trial.checkpoint(call)
        outcome["retry"] = trial.send(call)
        too_large = Call("bounded-progress", call.argv)
        full_size = len(json.dumps(outcome["first"]["response"]).encode())
        with patch.object(mailbox, "MAX_RESPONSE", full_size - 1):
            outcome["over_bound"] = trial.send(too_large)
        outcome["retrieved_write"] = trial.send(Call("receipt-progress", ("receipt", "say-progress")))
    elif scenario == "changed-payload":
        outcome["first"] = trial.send(call)
        outcome["before"] = trial.checkpoint(call)
        outcome["retry"] = trial.send(Call(call.label, (call.argv[0], "Changed text.", *call.argv[2:])))
    else:
        stale = Call(call.label, (*call.argv[:3], "1", *call.argv[4:5], NEXT_TOKEN, *call.argv[6:]))
        outcome["before_rejection"] = trial.checkpoint(call)
        outcome["first"] = trial.send(stale)
        outcome["before"] = trial.checkpoint(call)
        if scenario == "cached-rejection":
            outcome["advance_generation"] = trial.send(Call("advance-generation", (
                *call.argv[:-1], "advance-generation",
            )))
            release = trial.calls[target + 1]
            outcome["release_lease"] = trial.send(release)
            outcome["before"] = trial.checkpoint(stale, release)
            outcome["retry"] = trial.send(stale)
            fresh = Call("fresh-claim", (*stale.argv[:-1], "fresh-claim"))
            outcome["after_retry"] = trial.checkpoint(stale, release)
            outcome["fresh_id"] = trial.send(fresh)
        elif scenario == "stale-claim":
            outcome["continued_read"] = trial.send(trial.calls[-1])
        else:
            outcome["unsubmitted"] = [suffix.label for suffix in trial.calls[target + 1:]]
    outcome["after"] = trial.checkpoint(*trial.calls[target:])
    if scenario == "post-commit" and outcome["before"]["head"] != outcome["after"]["head"]:
        raise RuntimeError("post-commit retry changed the journal")
    return outcome


def run_trial(scenario):
    fixture = MailboxCase()
    try:
        fixture.setUp()
        return exercise(Trial(fixture), scenario)
    finally:
        fixture.doCleanups()


def client_timing():
    """Measure resident-observed time using the source client and immediate servicing."""
    fixture = MailboxCase()
    try:
        fixture.setUp()
        calls = workload(fixture.resident, seed(fixture))
        rows = []
        with ThreadPoolExecutor(max_workers=1) as client:
            for call in calls:
                before = record_work.snapshot(fixture.record)
                started = time.perf_counter()
                answer = client.submit(mailbox.submit, fixture.workspace, fixture.resident,
                                       list(call.argv), timeout=8)
                while not any(fixture.requests.glob("*.json")):
                    if answer.done():
                        answer.result()
                        raise RuntimeError(f"client returned before submitting {call.label}")
                    time.sleep(0.001)
                tick_start = time.perf_counter()
                envelopes = mailbox.service(fixture.record, fixture.private, fixture.run)
                service_seconds = time.perf_counter() - tick_start
                result = answer.result(timeout=9)
                elapsed = time.perf_counter() - started
                if envelopes != 1:
                    raise RuntimeError(f"expected one serviced envelope for {call.label}")
                rows.append({
                    "label": call.label,
                    "elapsed": elapsed, "service_seconds": service_seconds,
                    "request_envelopes": envelopes, "result": result,
                    "record_work": record_work.difference(before, record_work.snapshot(fixture.record)),
                })
        return rows
    finally:
        fixture.doCleanups()


def summarize(rows):
    return {
        "outcomes": [(row["label"], row["response"]["ok"]) for row in rows],
        "request_envelopes": sum(row["request_envelopes"] for row in rows),
        "response_envelopes": sum(row["response_envelopes"] for row in rows),
        "record_work": {key: sum(row["record_work"][key] for row in rows)
                        for key in rows[0]["record_work"]},
        "seconds": {key: sum(row["seconds"][key] for row in rows)
                    for key in rows[0]["seconds"]},
        "removable_request_trips_if_one_batch": len(rows) - 1,
    }


def main():
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="include complete outcomes and recovery receipts")
    args = parser.parse_args()
    ordinary = run_trial("ordinary")
    recovery = {name: run_trial(name) for name in EXPECTED_BATCH}
    client_rows = client_timing()
    source = Path(mailbox.__file__).parent
    runtime = {
        "kind": "source checkout, immediate service fixture",
        "python": platform.python_version(),
        "platform": platform.platform(),
        "git": subprocess.check_output(["git", "--version"], text=True).strip(),
        "module_sha256": {path.name: hashlib.sha256(path.read_bytes()).hexdigest()
                          for path in sorted(source.glob("*.py"))},
    }
    summary = summarize(ordinary["rows"])
    summary["immediate_source_client"] = {
        key: sum(row[key] for row in client_rows)
        for key in ("elapsed", "service_seconds", "request_envelopes")
    }
    if args.json:
        print(json.dumps({"runtime": runtime, "summary": summary,
                          "ordinary": ordinary, "recovery": recovery,
                          "client_timing": client_rows}, indent=2))
    else:
        runtime["module_sha256"] = {
            name: runtime["module_sha256"][name] for name in ("mailbox.py", "record.py", "__main__.py")
        }
        print(json.dumps({"runtime": runtime, "summary": summary,
                          "recovery": list(recovery)}, indent=2))
    if not all(ok for _, ok in summary["outcomes"]):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
