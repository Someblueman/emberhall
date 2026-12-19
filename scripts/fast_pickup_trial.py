"""Matched staged coordinator trial. Run from the repository root."""
import argparse
from collections import Counter
import inspect
import json
import math
import multiprocessing
from pathlib import Path
import shutil
import statistics
import sys
import tempfile
import textwrap
import time
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from house import home, housekeeping, mailbox
from house.record import Record
from mailbox_worker_process_fixture import isolated_git_environment, seed_worker_journal

RUN = "f" * 32
ACTOR = "fixture-worker-resident"
CHECKPOINT = "                self.service_light_mailboxes(poll_workers=False)\n"
BOUNDARY = '                service_trace.call(self, "contribution-recovery",'


def baseline_tick():
    source = inspect.getsource(home.Coordinator._tick)
    if source.count(CHECKPOINT + BOUNDARY) != 1:
        raise ValueError("candidate checkpoint missing or ambiguous")
    definition = {}
    exec(textwrap.dedent(source.replace(CHECKPOINT + BOUNDARY, BOUNDARY)), vars(home), definition)
    return definition["_tick"]


def pause_until(deadline):
    time.sleep(max(0, deadline - time.monotonic()))


def summary(values):
    ordered = sorted(values)
    return [len(ordered), round(statistics.median(ordered) * 1000, 2),
            round(ordered[math.ceil(.95 * len(ordered)) - 1] * 1000, 2)]


def controller(repo):
    coordinator = home.Coordinator(Record(repo), Path(__file__))
    coordinator.running[RUN] = home.Running(SimpleNamespace(poll=lambda: None),
                                           RUN, time.monotonic(), (0, 0))
    return coordinator


def restart_and_tick(repo, private, baseline):
    tick = baseline_tick() if baseline else home.Coordinator._tick
    with home.single_coordinator(private), patch.object(home.Coordinator, "_tick", tick):
        controller(repo).tick(start=False, poll=False)


def arm(template, target, *, baseline, bursts, idle_ticks):
    tick = baseline_tick() if baseline else home.Coordinator._tick
    shutil.copytree(template, target)
    record = Record(target / "repo")
    sequence = record.read_state()["sequence"]
    private = record.common / "house-home"
    room = private / "residents" / RUN
    box = room / ".house-mailbox"
    paths = {name: box / name for name in ("requests", "responses")}
    for path in paths.values():
        path.mkdir(parents=True)
    logs = private / RUN
    logs.mkdir()
    for file in ("stdout.jsonl", "stderr.log"):
        (logs / file).touch()
    rows, replies, traces = {}, {}, []
    client_elapsed = {"light": [], "retry": []}
    queued, first, served = {}, {}, {}
    scans = 0
    pickup_phases = Counter()
    original_process, original_scan = mailbox.process, mailbox.scan_requests
    original_sweep = housekeeping.sweep
    original_recovery = home.Coordinator.recover_missing_review_copy

    def enqueue(envelope):
        key = envelope["id"]
        with mailbox.directory(paths["requests"]) as fd:
            queued[key] = time.monotonic()
            mailbox.write_json(fd, key + ".json", envelope, mailbox.MAX_REQUEST)

    def process(*args, **kwargs):
        key = args[4]
        first.setdefault(key, time.monotonic())
        answer = original_process(*args, **kwargs)
        served[key] = time.monotonic()
        return answer

    def scan(*args, **kwargs):
        nonlocal scans
        scans += 1
        return original_scan(*args, **kwargs)

    def producers(begin, envelopes):
        # Lights arrive during the sweep, followed by a mutation on the next
        # tick so each read sees the same pre-mutation state in both arms.
        for index, envelope in enumerate(envelopes):
            offset = .25 + index * .12 if index < len(envelopes) - 1 else 7.0
            pause_until(begin + offset)
            enqueue(envelope)

    def consume(envelopes, group, start=None):
        outstanding = {envelope["id"] for envelope in envelopes}
        deadline = time.monotonic() + 15
        while outstanding:
            if time.monotonic() > deadline:
                raise TimeoutError(f"no response for {len(outstanding)} {group} requests")
            for key in tuple(outstanding):
                path = paths["responses"] / (key + ".json")
                try:
                    response = json.loads(path.read_bytes())
                except FileNotFoundError:
                    continue
                client_elapsed[group].append(time.monotonic() - (queued[key] if start is None else start))
                path.unlink()
                assert response["ok"], response
                replies[key] = response
                outstanding.remove(key)
            if outstanding:
                time.sleep(.01)

    def collect(envelopes):
        for envelope in envelopes:
            key = envelope["id"]
            rows[key] = (envelope["argv"][0], first[key] - queued[key],
                         served[key] - first[key])

    def make(label, argv):
        return {"version": 1, "id": mailbox.alias_id(label), "argv": [*argv, "--as", ACTOR]}

    delivery = {}

    def observe_write(fd, name, value, limit):
        original_write(fd, name, value, limit)
        if limit == mailbox.MAX_RESPONSE and name.endswith(".json"):
            key = name[:-5]
            delivery.setdefault(key, time.monotonic())

    original_write = mailbox.write_json
    with (patch.object(home.Coordinator, "_tick", tick),
          patch.object(mailbox, "process", process),
          patch.object(mailbox, "scan_requests", scan),
          patch.object(mailbox, "write_json", observe_write),
          ThreadPoolExecutor(max_workers=2) as executor):
        with home.single_coordinator(private):
            coordinator = controller(record.root)
            idle_start = time.monotonic()
            for _ in range(idle_ticks):
                time.sleep(1)
                coordinator.tick(start=False, poll=False)
            idle_elapsed = time.monotonic() - idle_start
            idle = [round(idle_ticks * 60 / idle_elapsed, 1), round(scans * 60 / idle_elapsed, 1)]

        for burst in range(bursts):
            lights = [make(f"{burst}-{index}", ["status", "--tasks"] if index % 2 == 0
                           else ["read", "--after", str(sequence + burst - 1), "--slim", "--limit", "1"])
                      for index in range(6)]
            mutation = make(f"mutation-{burst}", ["say", f"Staged pickup {burst}"])
            key = mutation["id"]
            with home.single_coordinator(private):
                coordinator = controller(record.root)
                coordinator.next_housekeeping = 0

                def sweep(*args, **kwargs):
                    begin = time.monotonic()
                    burst_starts.append(begin)
                    pending.append(executor.submit(producers, begin, lights + [mutation]))
                    result = original_sweep(*args, **kwargs)
                    pause_until(begin + 2.4)
                    return result

                def recovery(owner):
                    result = original_recovery(owner)
                    pause_until(time.monotonic() + 4)
                    return result

                pending = []
                burst_starts = []
                reader = executor.submit(consume, lights, "light")
                with (patch.object(housekeeping, "sweep", sweep),
                      patch.object(home.Coordinator, "recover_missing_review_copy", recovery)):
                    coordinator.tick(start=False, poll=True)
                pending[0].result()
                slot = (coordinator._service_trace_slot - 1) % home.service_trace.SLOTS
                trace = json.loads((private / f"coordinator-phases-{slot}.json").read_bytes())
                assert not trace["dropped"] and not trace["trace_faulted"]
                traces.extend((span["phase"], span["elapsed"]) for span in trace["spans"]
                              if span["phase"] in {"housekeeping", "contribution-recovery"})
                for envelope in lights:
                    offset = first[envelope["id"]] - trace["monotonic_start"]
                    ancestors = [span["phase"] for span in trace["spans"]
                                 if span["start"] <= offset <= span["end"]]
                    pickup_phases[ancestors[-2]] += 1
                reader.result()
                pause_until(burst_starts[0] + 7.5)
                coordinator.tick(start=False, poll=False)
                collect(lights + [mutation])
                coordinator = None
            # Restart with a fresh Record and coordinator under the same singleton
            # lock. Lose the client-visible copy while leaving the durable receipt.
            response_path = paths["responses"] / (key + ".json")
            receipt_path = logs / "mailbox" / (key + ".json")
            original_receipt = receipt_path.read_bytes()
            original_reply = json.loads(original_receipt)["response"]
            response_path.unlink()
            original_enqueue = queued[key]
            enqueue(mutation)
            retry_at = queued[key]
            queued[key] = original_enqueue
            context = multiprocessing.get_context("spawn")
            child = context.Process(target=restart_and_tick,
                                    args=(record.root, private, baseline))
            child.start()
            try:
                consume([mutation], "retry", retry_at)
            finally:
                child.join(timeout=5)
                if child.is_alive():
                    child.terminate()
                    child.join()
            assert child.exitcode == 0
            assert replies[key] == original_reply
            assert receipt_path.read_bytes() == original_receipt
            assert max(first[item["id"]] for item in lights) < first[key]
            time.sleep(1)

    state, events, _ = record.read()
    assert state["sequence"] == sequence + bursts
    assert [event["data"]["text"] for event in events[sequence:]] == [
        f"Staged pickup {index}" for index in range(bursts)]
    assert [state["receipts"][f'mailbox-{RUN}-{mailbox.alias_id(f"mutation-{index}")}']
            for index in range(bursts)] == list(range(sequence + 1, sequence + bursts + 1))
    groups = {"light": [], "mutation": []}
    for key, (command, pickup, service) in rows.items():
        groups["mutation" if command == "say" else "light"].append(
            (pickup, service, delivery[key] - queued[key]))
    metrics = {name: dict(zip(("pickup", "service", "delivery"),
                              map(summary, zip(*samples)), strict=True))
               for name, samples in groups.items()}
    metrics["client_end_to_end"] = {name: summary(samples) for name, samples in client_elapsed.items()}
    metrics["light_pickup_phases"] = dict(pickup_phases)
    return metrics, idle, {phase: summary([elapsed for tag, elapsed in traces if tag == phase])
                           for phase in dict(traces)}, replies


def stable(response, volatile):
    response = dict(response)
    result = dict(response["result"])
    source = dict(result.get("source", {}))
    for parent, fields in ((result, ("head",)), (source, ("journal_head", "as_of"))):
        for field in fields:
            if field in parent:
                volatile.add(field)
                del parent[field]
    if "source" in result:
        result["source"] = source
    response["result"] = result
    return response


@isolated_git_environment
def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bursts", type=int, default=4)
    parser.add_argument("--idle-ticks", type=int, default=6)
    args = parser.parse_args()
    if min(args.bursts, args.idle_ticks) < 1:
        parser.error("bursts and idle ticks must be positive")
    with tempfile.TemporaryDirectory(prefix="fast-pickup-") as folder:
        base = Path(folder)
        template = base / "template"
        template.mkdir()
        seed_worker_journal(template, RUN, ACTOR, 80)
        old = arm(template, base / "baseline", baseline=True, bursts=args.bursts, idle_ticks=args.idle_ticks)
        new = arm(template, base / "candidate", baseline=False, bursts=args.bursts, idle_ticks=args.idle_ticks)
    print(json.dumps({"baseline": old[:3], "candidate": new[:3]}, indent=None), flush=True)
    volatile = set()
    assert old[3].keys() == new[3].keys()
    for key in old[3]:
        a, b = stable(old[3][key], volatile), stable(new[3][key], volatile)
        if a != b:
            left, right = a["result"], b["result"]
            fields = sorted(k for k in left.keys() | right.keys() if left.get(k) != right.get(k))
            raise ValueError(f"stable reply differs: {key}, {fields}")
    drop = 1 - new[0]["light"]["pickup"][1] / old[0]["light"]["pickup"][1]
    print(f"Light median pickup reduction {100 * drop:.1f}%. "
          f"Equivalent replies and exact retry receipts. Volatile keys: {sorted(volatile)}")


if __name__ == "__main__":
    main()
