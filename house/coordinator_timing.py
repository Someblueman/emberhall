"""Bounded, redacted timing windows built from private coordinator traces."""

import json
import math
from random import Random
import time


PREFIX = "house-coordinator-timing-v1 "
WINDOW_SECONDS = 3600
MAX_SAMPLES = 2048
MAX_BYTES = 8000

# Only these coordinator phase labels may leave the private trace.
PHASE_NAMES = frozenset({
    "reap", "help", "renovation", "allowance", "source_review",
    "source_review.discovery", "admission",
    "admission.start", "action_workers", "service_mailboxes", "mailbox.service",
    "service_mailboxes.cheap", "service_mailboxes.full", "service_mailboxes.light",
    "poll_and_publication_target", "source_delivery", "inbox", "publication", "housekeeping",
})
# Nested preemption spans billed to their own phases rather than to enclosing
# review/discovery spans in published timing windows.
REVIEW_ISOLATED_PHASES = frozenset({"source_review", "source_review.discovery"})
REVIEW_PREEMPTION_PHASES = frozenset({"service_mailboxes.light", "action_workers"})


class PhaseTiming:
    def __init__(self):
        self.count = self.failed = 0
        self.total = self.maximum = 0.0
        self.samples = []

    def observe(self, elapsed, failed, random):
        self.count += 1
        self.failed += bool(failed)
        self.total += elapsed
        self.maximum = max(self.maximum, elapsed)
        if self.count <= MAX_SAMPLES:
            self.samples.append(elapsed)
        else:
            # Uniform reservoir across the whole window, even for busy phases.
            index = random.randrange(self.count)
            if index < MAX_SAMPLES:
                self.samples[index] = elapsed

    def report(self):
        result = {"count": self.count, "failed": self.failed,
                  "total_seconds": round(self.total, 6), "max_seconds": round(self.maximum, 6)}
        if self.samples:
            samples = sorted(self.samples)
            for percent in (50, 95):
                rank = (percent * len(samples) + 99) // 100
                result[f"p{percent}_seconds"] = round(samples[rank - 1], 6)
        return result


class Window:
    def __init__(self, start):
        self.start = start
        self.runtime_sha256 = None
        self.ticks = self.dropped = self.faulted = self.admissions = 0
        self.waiting = None
        self.tick_elapsed = PhaseTiming()
        self.phases = {}

    def observe(self, batch, random):
        self.ticks += 1
        self.dropped += batch.dropped
        self.faulted += bool(batch.faulted)
        if batch.runtime_sha256 is not None:
            self.runtime_sha256 = batch.runtime_sha256
        by_id = {}
        for index, span in enumerate(batch.spans):
            span_id = span.get("id", index)
            by_id[span_id] = span
        preempted = {}
        for index, span in enumerate(batch.spans):
            if span.get("phase") not in REVIEW_PREEMPTION_PHASES:
                continue
            elapsed = span.get("elapsed")
            if type(elapsed) not in (int, float) or not math.isfinite(elapsed) or elapsed < 0:
                continue
            ancestors = []
            seen = {span.get("id", index)}
            parent_id = span.get("parent")
            nested_preemption = False
            while parent_id is not None and parent_id not in seen:
                seen.add(parent_id)
                parent = by_id.get(parent_id)
                if parent is None:
                    break
                if parent.get("phase") in REVIEW_PREEMPTION_PHASES:
                    nested_preemption = True
                    break
                if parent.get("phase") in REVIEW_ISOLATED_PHASES:
                    ancestors.append(parent_id)
                parent_id = parent.get("parent")
            if nested_preemption:
                continue
            for ancestor_id in ancestors:
                preempted[ancestor_id] = preempted.get(ancestor_id, 0.0) + elapsed
        for index, span in enumerate(batch.spans):
            name = span["phase"]
            if name == "source_review" and "waiting_reviews" in span:
                depth = span["waiting_reviews"]
                if type(depth) is int and depth >= 0:
                    maximum = depth if self.waiting is None else max(depth, self.waiting["max"])
                    self.waiting = {"max": maximum, "last": depth}
            if name == "admission":
                self.admissions += len(span.get("review_admissions", ()))
            elapsed = span.get("elapsed")
            if type(elapsed) not in (int, float) or not math.isfinite(elapsed) or elapsed < 0:
                continue
            if name == "tick" and span["parent"] is None:
                self.tick_elapsed.observe(elapsed, span["failed"], random)
            elif name in PHASE_NAMES:
                if name in REVIEW_ISOLATED_PHASES:
                    elapsed = max(0.0, elapsed - preempted.get(span.get("id", index), 0.0))
                if name not in self.phases:
                    self.phases[name] = PhaseTiming()
                self.phases[name].observe(elapsed, span["failed"], random)

    def encode(self, end):
        report = {"window_start": self.start, "window_end": end, "ticks": self.ticks,
                  "tick_elapsed": self.tick_elapsed.report(), "dropped_spans": self.dropped,
                  "faulted_traces": self.faulted, "review_admissions": self.admissions}
        if self.waiting is not None:
            report["waiting_reviews"] = self.waiting
        if self.runtime_sha256 is not None:
            report["runtime_sha256"] = self.runtime_sha256

        ranked = sorted(self.phases, key=lambda name: (-self.phases[name].total, name))
        phases = {name: self.phases[name].report() for name in ranked}
        report["phases"] = phases
        other = PhaseTiming()
        omitted = 0
        while True:
            encoded = json.dumps(report, separators=(",", ":"), allow_nan=False)
            if len(PREFIX) + len(encoded) < MAX_BYTES:  # json.dumps defaults to ASCII.
                return encoded
            if not ranked:
                raise ValueError("coordinator timing exceeds its byte cap")
            name = ranked.pop()
            del phases[name]
            phase = self.phases[name]
            other.count += phase.count
            other.failed += phase.failed
            other.total += phase.total
            other.maximum = max(other.maximum, phase.maximum)
            omitted += 1
            phases["other"] = other.report() | {"phase_count": omitted}


class Timing:
    def __init__(self, clock=time.time):
        self.clock = clock
        self.random = Random()
        self.window = Window(clock())
        self.pending = None

    def observe(self, batch):
        self.window.observe(batch, self.random)

    def due(self):
        if self.pending is None:
            now = self.clock()
            if self.window.ticks and now - self.window.start >= WINDOW_SECONDS:
                request = f"home-coordinator-timing-{round(self.window.start * 1_000_000)}"
                self.pending = (request, PREFIX + self.window.encode(now))
                # Keep the exact payload until its receipt is seen. Ticks after
                # this boundary accumulate in the next window during retries.
                self.window = Window(now)
        return self.pending
