"""Exercise ordered batching in disposable rooms using the source mailbox processor."""

from dataclasses import dataclass
import json
import os
import re
import time

from house import mailbox, record_work
from scripts.mailbox_single_trip_baseline import Call, Trial, run_trial, summarize
from tests.test_mailbox import MailboxCase


MAX_CALLS = 16
ELIGIBLE = frozenset({"read", "receipt", "claim", "renew", "say", "finish", "release"})
LABEL = re.compile(r"[a-z][a-z0-9-]{0,63}")


@dataclass(frozen=True)
class Batch:
    label: str
    calls: tuple[Call, ...]

    @property
    def key(self):
        return mailbox.alias_id(self.label)

    def envelope(self):
        return {
            "version": 1, "id": self.key,
            "calls": [{"label": c.label, "argv": list(c.argv)} for c in self.calls],
        }


class Prototype:
    """Fixture-only transport with private progress and ordinary per-call receipts."""

    def __init__(self, trial):
        self.trial = trial
        fixture = trial.fixture
        self.room = fixture.workspace / ".house-mailbox"
        self.private = fixture.private / fixture.run
        self.progress = self.private / "batch-prototype"
        with mailbox.directory(fixture.private, fixture.run, "batch-prototype", create=True):
            pass
        self.reply_limit = mailbox.MAX_RESPONSE

    def validate(self, key, envelope):
        if (not isinstance(envelope, dict) or set(envelope) != {"version", "id", "calls"}
                or type(envelope["version"]) is not int or envelope["version"] != 1
                or envelope["id"] != key or not mailbox.ID.fullmatch(key)
                or not isinstance(envelope["calls"], list)
                or not 1 <= len(envelope["calls"]) <= MAX_CALLS):
            raise ValueError("invalid batch envelope")

        fixture = self.trial.fixture
        labels = set()
        calls = []
        for slot in envelope["calls"]:
            if not isinstance(slot, dict) or set(slot) != {"label", "argv"}:
                raise ValueError("invalid batch slot")
            label, argv = slot["label"], slot["argv"]
            if not isinstance(label, str) or not LABEL.fullmatch(label) or label in labels:
                raise ValueError("batch requires distinct logical request labels")
            if not isinstance(argv, list) or not argv or not isinstance(argv[0], str) or argv[0] not in ELIGIBLE:
                raise ValueError("operation is ineligible for batching")
            args = mailbox.parse(argv, self.trial.record.root, fixture.workspace, fixture.resident)
            if args.command in mailbox.MUTATIONS and args.request != label:
                raise ValueError("mutation request alias must match its slot label")
            labels.add(label)
            calls.append(Call(label, tuple(argv)))
        return calls

    def execute(self, key, envelope):
        calls = self.validate(key, envelope)
        compact = {"id": key, "results_omitted": True, "slots": [
            {"label": call.label, "id": call.key, "status": "unattempted"} for call in calls
        ]}
        if len(json.dumps(compact).encode()) > self.reply_limit:
            raise ValueError("reply bound cannot hold batch receipt index")

        record, fixture = self.trial.record, self.trial.fixture
        with (mailbox.directory(self.progress, key, create=True) as progress,
              mailbox.directory(self.private, "mailbox", create=True) as receipts):
            try:
                original = mailbox.read_json(progress, "batch.json", mailbox.MAX_REQUEST)
            except FileNotFoundError:
                mailbox.write_json(progress, "batch.json", envelope, mailbox.MAX_REQUEST)
            else:
                if original != envelope:
                    raise ValueError("batch request id reused with different content")

            slots = []
            full_size = len(json.dumps({"id": key, "results_omitted": False, "slots": []}).encode())
            stopped = False
            mailbox.snapshot(record)
            for index, (call, slot) in enumerate(zip(calls, compact["slots"])):
                if stopped:
                    if slots is not None:
                        slots.append(slot.copy())
                    continue
                name = f"slot-{index}.json"
                try:
                    response = mailbox.read_json(progress, name, mailbox.MAX_RESPONSE)
                except FileNotFoundError:
                    request = {"version": 1, "id": call.key, "argv": list(call.argv)}
                    try:
                        response = mailbox.process(record, fixture.workspace, fixture.resident,
                                                   fixture.run, call.key, request, receipts)
                    except ValueError as error:
                        response = {"id": call.key, "ok": False, "error": str(error)}
                    if response is None:
                        raise RuntimeError("eligible batch operation deferred")
                    mailbox.write_json(progress, name, response, mailbox.MAX_RESPONSE)
                stopped = not response["ok"]
                slot["status"] = "rejected" if stopped else "ok"
                if slots is not None:
                    slots.append(dict(slot, response=response))
                    full_size += len(json.dumps(slots[-1]).encode()) + (2 if index else 0)
                    if full_size > self.reply_limit:
                        slots = None

        # An unattempted tail adds only compact entries. Check its final size as well.
        if slots is not None:
            reply = {"id": key, "results_omitted": False, "slots": slots}
            if len(json.dumps(reply).encode()) <= self.reply_limit:
                return reply
        return compact

    def submit(self, batch):
        """Write one request, service it immediately, and read one response."""
        record = self.trial.record
        before = record_work.snapshot(record)
        name = f"batch-{batch.key}.json"
        start = time.perf_counter()
        with (mailbox.directory(self.room, "requests") as requests,
              mailbox.directory(self.room, "responses") as responses):
            mailbox.write_json(requests, name, batch.envelope(), mailbox.MAX_REQUEST)
            incoming = mailbox.read_json(requests, name, mailbox.MAX_REQUEST)
            response = self.execute(batch.key, incoming)
            mailbox.write_json(responses, name, response, self.reply_limit)
            os.unlink(name, dir_fd=requests)
            received = mailbox.read_json(responses, name, self.reply_limit)
        return {
            "response": received, "elapsed": time.perf_counter() - start,
            "record_work": record_work.difference(before, record_work.snapshot(record)),
            "request_envelopes": 1, "response_envelopes": 1,
        }

    def retrieve(self, batch_key, index):
        """Return one persisted result; an unattempted slot has no result body."""
        if not isinstance(batch_key, str) or not mailbox.ID.fullmatch(batch_key):
            raise ValueError("invalid batch key")
        with mailbox.directory(self.progress, batch_key) as progress:
            envelope = mailbox.read_json(progress, "batch.json", mailbox.MAX_REQUEST)
            if type(index) is not int or not 0 <= index < len(envelope["calls"]):
                raise ValueError("invalid batch slot index")
            return mailbox.read_json(progress, f"slot-{index}.json", mailbox.MAX_RESPONSE)


def effects(value, run):
    """Normalize fixture clock values and generated journal identities for comparison."""
    if isinstance(value, list):
        return [effects(item, run) for item in value]
    if isinstance(value, dict):
        normalized = {key: effects(item, run) for key, item in value.items()
                      if key not in {"at", "until", "head"}}
        if value.get("op") == "task":
            # The fixture seeds these task events directly, outside the mailbox.
            normalized["id"] = "fixture-task-" + value["data"]["task"]
        return normalized
    if isinstance(value, str) and value.startswith(f"mailbox-{run}-"):
        return "mailbox-FIXTURE-" + value.removeprefix(f"mailbox-{run}-")
    return value


def compare():
    sequential = run_trial("ordinary")
    fixture = MailboxCase()
    try:
        fixture.setUp()
        trial = Trial(fixture)
        prototype = Prototype(trial)
        batch = prototype.submit(Batch("ordinary", trial.calls))
        final = trial.checkpoint()
        reference = sequential["after"]
        reference_run = sequential["rows"][1]["response"]["result"]["request"].split("-")[1]
        states_match = effects(reference, reference_run) == effects(final, fixture.run)
        expected = [effects(row["response"], reference_run) for row in sequential["rows"]]
        received = [effects(slot["response"], fixture.run) for slot in batch["response"]["slots"]]
        return {"sequential": summarize(sequential["rows"]), "batch": batch,
                "state_matches": states_match, "responses_match": expected == received}
    finally:
        fixture.doCleanups()


def main():
    result = compare()
    batch = result["batch"].pop("response")
    result["batch"]["outcomes"] = [(slot["label"], slot["status"]) for slot in batch["slots"]]
    print(json.dumps(result, indent=2))
    if not result["state_matches"] or not result["responses_match"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
