"""Bound the inline run list and publish exact, optional pages of run revisions."""
from __future__ import annotations

from bisect import bisect_left, insort
from collections import OrderedDict
from fractions import Fraction
import gzip
import hashlib
import json
import marshal
import math
import re
import zlib

from .door_summary import _FrameReader
from .history_portions import Archive, decoded_work, json_bytes
from .public_history import CHUNK, Encoder

PREVIEW_RUNS = 32
PREVIEW_BYTES = 160_000
PAGE_BYTES = 500_000
PAGE_DECODED = 4_000_000
DIRECTORY_BYTES = 128_000
CACHE_BYTES = 64_000_000
CACHE_DECODED = 256_000_000
RETAINED_BYTES = 8_000_000
VERSION = 2
IDENTITY = ("house_id", "journal_head", "source_head")
HEX = re.compile(r"[a-f0-9]{64}\Z")
GIT = re.compile(r"[a-f0-9]{40}\Z")


def directory_path(identity, generation=None):
    journal, source = (identity[key] for key in IDENTITY[1:])
    if not GIT.fullmatch(journal) or not GIT.fullmatch(source):
        raise ValueError("Invalid run history publication identity")
    suffix = ""
    if generation is not None:
        if not isinstance(generation, str) or not HEX.fullmatch(generation):
            raise ValueError("Invalid run history generation")
        suffix = "-" + generation
    return f"history-runs/{journal}-{source}{suffix}.json"


def page_path(digest):
    return f"history-runs/{digest}.json.gz"


def validate_directory(raw, identity):
    if len(raw) > DIRECTORY_BYTES:
        raise ValueError("Run history directory byte ceiling")
    value = json.loads(raw)
    required = {*IDENTITY, "version", "pages"}
    if (not isinstance(value, dict) or set(value)-{"generation"} != required
            or ("generation" in value and (not isinstance(value["generation"], str) or not HEX.fullmatch(value["generation"])))
            or type(value["version"]) is not int or value["version"] not in (1, VERSION)
            or any(value[key] != identity[key] for key in IDENTITY)
            or not isinstance(value["pages"], list)):
        raise ValueError("Invalid run history directory")
    for index, row in enumerate(value["pages"]):
        if (not isinstance(row, list) or len(row) != 5 or row[0] != index * CHUNK
                or not isinstance(row[1], str) or not HEX.fullmatch(row[1])
                or type(row[2]) is not int or not 0 < row[2] <= PAGE_BYTES
                or type(row[3]) is not int or not 0 < row[3] <= PAGE_DECODED
                or type(row[4]) is not int or not 0 < row[4] <= 2_000_000):
            raise ValueError("Invalid run history page seal")
    return value


def bind_directory(files, path, generation=None):
    """Replace the heads-only URL with a directory bound to a run generation."""
    raw = files.pop(path)
    if generation is None:
        generation = hashlib.sha256(raw).hexdigest()
    directory = json.loads(raw)
    directory["generation"] = generation
    bound_path = directory_path(directory, generation)
    bound = json_bytes(directory)
    validate_directory(bound, directory)
    files[bound_path] = bound
    return bound_path, generation


def _recent(values, size):
    """Preserve launch order, within both a byte and item limit."""
    chosen, used = [], 2
    for value in reversed(values[-PREVIEW_RUNS:]):
        cost = size(value) + 1
        if used + cost > PREVIEW_BYTES:
            break
        chosen.append(value)
        used += cost
    return chosen[::-1]


def _target(run):
    assignment = run.get("assignment") or {}
    request = assignment.get("help_request") or ""
    prefix = "source-review-"
    if (assignment.get("lane") == "review" and isinstance(request, str)
            and request.startswith(prefix) and len(request) > len(prefix)):
        return request[len(prefix):]
    return None


def _valid_time(value):
    return type(value) in (int, float) and math.isfinite(value) and value > 0


def _target_view(run):
    return {key: run[key] for key in ("resident", "agent", "finished_tasks") if key in run}


def _adjust(counts, key, change, *, direction=1):
    if change:
        # Add and remove the recorded decimal amount exactly, in any order.
        if isinstance(change, float):
            change = Fraction(str(change))
        value = counts.get(key, 0) + direction * change
        if value:
            counts[key] = value
        else:
            counts.pop(key, None)


def _wire_count(value):
    if isinstance(value, Fraction):
        return value.numerator if value.denominator == 1 else float(value)
    return value


def unchanged(value, previous):
    # Marshal stores shared values once. These summaries have a fixed key order.
    return previous if value == previous else value


class RunFacts:
    """Update the compact views when a run changes, without scanning earlier runs."""
    def __init__(self):
        self.runs = {}
        self.open = set()
        self.ends = []
        self.residents = {}
        self.families = {}
        self.models = {}
        self.durations = {}
        self.presence_views = {}
        self.target_views = {}
        self.review_outcomes = {}
        self.links = {}
        self.pairs = {}
        self.pair_totals = {}
        self.task_sources = {}
        self.reviewed = {}

    def _count(self, position, run, delta):
        resident, family = run.get("resident") or "", run.get("agent") or "unrecorded"
        resident_runs = self.residents.setdefault(resident, [])
        if delta == 1:
            insort(resident_runs, position)
        else:
            resident_runs.pop(bisect_left(resident_runs, position))
            if not resident_runs:
                del self.residents[resident]
        end = run.get("end")
        if _valid_time(end):
            entry = (end, position, run["id"])
            if delta == 1:
                insort(self.ends, entry)
            else:
                self.ends.pop(bisect_left(self.ends, entry))
        elif delta == 1:
            self.open.add(run["id"])
        else:
            self.open.remove(run["id"])

        stats = self.families.setdefault(family, {})
        model = run.get("model")
        if model:
            row = self.models.setdefault(family, {}).setdefault(model, {})
            _adjust(row, "runs", delta)
            _adjust(row, "success", delta * (run.get("outcome") == "success"))
            _adjust(row, "finishes", delta * len(run.get("finished_tasks") or []))
            if not row:
                del self.models[family][model]
        elapsed = run.get("elapsed_seconds")
        if type(elapsed) in (int, float) and math.isfinite(elapsed) and elapsed >= 0:
            if isinstance(elapsed, float) and elapsed.is_integer():
                elapsed = int(elapsed)
            _adjust(self.durations.setdefault(family, {}), elapsed, delta)

        lane = (run.get("assignment") or {}).get("lane")
        if lane == "review":
            outcome = run.get("outcome")
            if outcome != "success":
                if run.get("status") == "launched":
                    outcome = "still running"
                else:
                    outcome = {"interrupted": "interrupted", "quota": "hit a usage limit", "failed": "failed",
                               "unconfirmed": "ended without a recorded result"}.get(outcome, "no outcome recorded")
            _adjust(self.review_outcomes, outcome, delta)
        if lane not in ("work", "review", "explore"):
            lane = "unrecorded"
        finishes = len(run.get("finished_tasks") or [])
        waiting = run.get("waiting") or {}
        measured = (waiting.get("measured_requests") or 0) > 0
        for key, value in (("runs", 1), ("finishes", finishes), ("with_finish", int(bool(finishes))),
                           (f"lane_{lane}", 1), ("measured", int(measured)),
                           ("mailbox", (waiting.get("mailbox_seconds") or 0) if measured else 0),
                           ("voluntary", (waiting.get("voluntary_seconds") or 0) if measured else 0),
                           ("unmeasured", waiting.get("unmeasured_requests") or 0)):
            _adjust(stats, key, value, direction=delta)
        if run.get("outcome") in ("success", "failed", "interrupted", "quota"):
            _adjust(stats, run["outcome"], delta)
        for key in ("input_tokens", "cached_input_tokens", "output_tokens", "total_tokens"):
            amount = (run.get("usage") or {}).get(key)
            if type(amount) in (int, float) and math.isfinite(amount):
                _adjust(stats, f"{key}_reports", delta)
                _adjust(stats, key, amount, direction=delta)

    def update(self, old, new):
        affected = set(old) | set(new)
        for versions, delta in ((old, -1), (new, 1)):
            for key, (pos, run) in versions.items():
                self._count(pos, run, delta)
                target = _target(run)
                if target is not None:
                    affected.add(target)
                    links = self.links.setdefault(target, {})
                    if delta == 1:
                        links[key] = (pos, run)
                    else:
                        del links[key]
                        if not links:
                            del self.links[target]
        for key in old:
            del self.runs[key]
            del self.presence_views[key]
            del self.target_views[key]
        self.runs.update(new)
        for key, (_, run) in new.items():
            self.presence_views[key] = {name: run[name] for name in
                ("resident", "agent", "model", "start", "end", "status", "outcome", "sequence") if name in run}
            self.target_views[key] = _target_view(run)
        for key in affected:
            for task in self.reviewed.pop(key, ()):
                sources = self.task_sources[task]
                del sources[key]
                if not sources:
                    del self.task_sources[task]
            for pairing, count in self.pairs.pop(key, {}).items():
                _adjust(self.pair_totals, pairing, -count)
            links = self.links.get(key)
            target = self.runs.get(key)
            if not links or target is None:
                continue
            pos, run = target
            reviewers = []
            counts = {}
            for _, review in sorted(links.values(), key=lambda item: item[0]):
                a, b = run.get("agent"), review.get("agent")
                if not a or not b or "unrecorded" in (a, b):
                    pairing = "unknown"
                else:
                    pairing = "same" if a == b else "cross"
                _adjust(counts, pairing, 1)
                resident = review.get("resident")
                if review.get("outcome") == "success" and resident and resident != run.get("resident"):
                    reviewers.append(resident)
            self.pairs[key] = counts
            for pairing, count in counts.items():
                _adjust(self.pair_totals, pairing, count)
            if reviewers:
                ids = list(dict.fromkeys(reviewers))
                tasks = {done["task"] for done in run.get("finished_tasks", ()) if "task" in done}
                for task in tasks:
                    self.task_sources.setdefault(task, {})[key] = (pos, ids)
                self.reviewed[key] = tasks

    def totals(self, previous=None):
        previous = previous or {}
        old_families = previous.get("families", {})
        old_residents = previous.get("residents", {})
        families = {}
        for family, stats in sorted(self.families.items()):
            if not stats:
                continue
            value = {key: _wire_count(amount) for key, amount in sorted(stats.items())}
            durations = self.durations.get(family, {})
            total = sum(durations.values())
            if total:
                # Find the middle ranks in the frequency table without storing all observations.
                items = sorted(durations.items())
                left, right = (total-1)//2, total//2
                rank = 0
                middle = []
                for duration, count in items:
                    for index in (left, right):
                        if rank <= index < rank+count:
                            middle.append(duration)
                    rank += count
                    if rank > right:
                        break
                value.update(timed=total, seconds=sum(d*n for d, n in items),
                             median=sum(middle)/2, longest=items[-1][0])
            old_family = old_families.get(family, {})
            old_models = old_family.get("models", {})
            value["models"] = {model: unchanged(dict(sorted(row.items())), old_models.get(model))
                               for model, row in sorted(self.models.get(family, {}).items())}
            families[family] = unchanged(value, old_family)
        outcomes = {key: self.review_outcomes[key] for key in sorted(self.review_outcomes)}
        pairs = {key: self.pair_totals.get(key, 0) for key in ("cross", "same", "unknown")}
        return {
            "runs": len(self.runs), "reviews": sum(outcomes.values()),
            "finishes": sum(group.get("finishes", 0) for group in families.values()),
            "residents": {key: unchanged([len(positions), positions[-1]], old_residents.get(key))
                          for key, positions in sorted(self.residents.items())},
            "families": families, "review_outcomes": unchanged(outcomes, previous.get("review_outcomes")),
            "review_pairs": unchanged(pairs, previous.get("review_pairs")),
        }

    def context(self, recent, at, tasks):
        ending = self.ends[bisect_left(self.ends, (at-3600, -1, "")):] if _valid_time(at) else []
        keys = self.open | {entry[2] for entry in ending}
        presence = [self.presence_views[key] for key in sorted(keys, key=lambda item: self.runs[item][0])]
        targets = {}
        for run in recent:
            target = _target(run)
            if target in self.runs:
                targets[target] = self.target_views[target]
        reviewers = {}
        for task in sorted(tasks):
            sources = self.task_sources.get(task)
            if sources:
                reviewers[task] = max(sources.values(), key=lambda item: item[0])[1]
        return {"run_presence": presence, "run_review_targets": targets, "run_task_reviewers": reviewers}


def preview(frame, *, observed_at=None, finish_tasks=()):
    runs = frame.get("runs")
    if not isinstance(runs, list):
        return frame
    recent = _recent(runs, lambda run: len(json_bytes(run)))
    if len(recent) == len(runs):
        return frame
    facts = RunFacts()
    facts.update({}, {run["id"]: (pos, run) for pos, run in enumerate(runs)})
    ids = set(finish_tasks) | {task["id"] for task in frame.get("tasks", ())}
    # Direct current callers may not have the preceding frame events.
    if not finish_tasks:
        ids.update(done["task"] for run in runs for done in run.get("finished_tasks", ())
                   if "task" in done and done.get("sequence", 0) >= _workshop_start(frame["seq"]))
    return {**frame, "runs": recent, "run_totals": facts.totals(),
            **facts.context(recent, frame.get("at") if observed_at is None else observed_at, ids)}


def _workshop_start(sequence):
    from .history_companion_ranges import LOOKBACK, RANGE_FRAMES

    return max(1, (sequence-1)//RANGE_FRAMES*RANGE_FRAMES + 1 - LOOKBACK)


def _finished(reader, ordinal):
    event = reader.event(ordinal)
    if event.get("op") == "finish":
        return event.get("title")
    return None


def source_generation(parts, nodes):
    """Detect frame rebuilds under unchanged publication heads, apart from observation time."""
    from .publish import portion_identity

    sealed = sum(part["nodes"] for part in parts)
    stable_tail = json.dumps(nodes[sealed:], separators=(",", ":"), allow_nan=False).encode()
    digest = hashlib.sha256(portion_identity().encode() + b"\0" + stable_tail)
    for part in parts:
        digest.update(bytes.fromhex(part["sha256"]))
    return digest.hexdigest()


def _prefix(source, count):
    """Authenticate cached node IDs against the exact sealed frame prefix."""
    if hasattr(source, "prefix_digest"):
        return source.prefix_digest(count)
    digest = hashlib.sha256()
    end = source.frames[count - 1]["ref"] + 1
    digest.update(json_bytes(source.frames[:count]))
    for offset in range(0, end, 8192):
        digest.update(json_bytes(source.nodes[offset:min(offset + 8192, end)]))
    return digest.digest()


def _restore(source, path, revision, key=None):
    from .history_cache import seal

    try:
        if path.is_symlink() or path.stat().st_size > CACHE_BYTES:
            return None
        digest, raw = path.read_bytes().split(b"\n", 1)
        if digest != seal(raw, key, b"run-state").hex().encode():
            return None
        if raw.startswith(b"z"):
            inflater = zlib.decompressobj()
            raw = inflater.decompress(raw[1:], CACHE_DECODED+1)
            if len(raw) > CACHE_DECODED or not inflater.eof or inflater.unused_data:
                return None
        value = marshal.loads(raw)
        count = value["count"]
        if (value["revision"] == revision and type(count) is int and 0 < count <= len(source.frames)
                and value["prefix"] == _prefix(source, count)):
            return value
    except (OSError, ValueError, EOFError, TypeError, KeyError, zlib.error):
        pass
    return None


def _leaves(nodes, ref, leaves, cache):
    if ref in cache:
        leaves.extend(cache[ref])
        return
    node = nodes[ref]
    if len(node) == 1 and isinstance(node[0], list):
        for child in node[0]:
            _leaves(nodes, child, leaves, cache)
    else:
        cache[ref] = [tuple(item["ref"] for item in node[first:first + CHUNK])
                      for first in range(0, len(node), CHUNK)]
        leaves.extend(cache[ref])


def _references(node):
    if isinstance(node, list) and len(node) == 1 and isinstance(node[0], list):
        return node[0]
    values = node.values() if isinstance(node, dict) else node
    return [item["ref"] for item in values if isinstance(item, dict)]


def _page(source, encoder, first, timelines, targets=None):
    encoder.temporary()
    try:
        records = []
        target_ids = set()
        reader = _FrameReader(source.frames, source.nodes)
        for versions in timelines[first:first + CHUNK]:
            records.append(encoder.sequence([
                encoder.intern([seq, None if ref is None else {"ref": ref}]) for seq, ref in versions
            ]))
            for _, ref in versions:
                if ref is not None:
                    target = _target(reader._resolve({"ref": ref}))
                    if target is not None:
                        target_ids.add(target)
        root = {"version": 1, "first": first, "records": encoder.sequence(records)}
        target_views = {}
        for key in sorted(target_ids):
            history = []
            for seq, ref in (targets or {}).get(key, ()):
                target = None if ref is None else _target_view(reader._resolve({"ref": ref}))
                if not history or target != history[-1][1]:
                    history.append([seq, target])
            if history:
                target_views[key] = history
        if target_views:
            root["targets"] = encoder.value(target_views)
        pending = _references(root)
        ids = set()
        while pending:
            ref = pending.pop()
            if ref not in ids:
                ids.add(ref)
                pending.extend(_references(encoder.nodes[ref]))
        wire = source._wire(sorted(ids), root, None)
        slots = decoded_work(wire)
        raw = json_bytes(wire)
        if len(raw) > PAGE_DECODED:
            raise ValueError("Decoded run history page byte ceiling")
        body = gzip.compress(raw, mtime=0)
        if len(body) > PAGE_BYTES:
            raise ValueError("Compressed run history page byte ceiling")
        return [first, hashlib.sha256(body).hexdigest(), len(body), len(raw), slots], body
    finally:
        encoder.forget()


class FrameReferences:
    def __init__(self, ordinals):
        self.ordinals = ordinals

    def __len__(self):
        return len(self.ordinals)

    def __getitem__(self, index):
        if isinstance(index, slice):
            return [{"ref": ref} for ref in self.ordinals[index]]
        return {"ref": self.ordinals[index]}


class RunSource(Archive):
    """The run reducer needs frame references and a temporary encoding tail."""
    def __init__(self, view):
        from .history_run_blocks import Overlay

        self.nodes = Overlay(view.nodes)
        self.frames = FrameReferences(view.frame_refs)
        self.identity = view.identity
        self.prefix_digest = view.prefix_digest


def prepare(wire, private, revision, *, view=None, rebuild=False):
    """Reuse prior run timelines and page bytes after checking the raw public prefix."""
    from .history_cache import cache_key, seal
    from .history_portion_publish import atomic_write

    integrity_key = cache_key(private)
    blocks = None
    if view is None:
        source = Archive(wire)
        cache = private / "history-runs.cache"
    else:
        from .history_run_blocks import RunBlocks

        source = RunSource(view)
        cache = private / "history-run-state.cache"
        blocks = RunBlocks(private / "history-run-blocks", view)
    revision = f"run-facts-v2:{revision}"
    state = None if rebuild else _restore(source, cache, revision, integrity_key)
    if blocks is not None and state is not None:
        try:
            blocks.restore(state)
        except (KeyError, TypeError, ValueError):
            state = None
    if state is None:
        state = {"count": 0, "previews": {}, "active": [], "timelines": [], "pages": {},
                 "targets": {}, "dependents": {}, "facts": [], "last": None}
    previews, active, timelines, pages = (state[key] for key in ("previews", "active", "timelines", "pages"))
    targets, dependents, facts_at = (state[key] for key in ("targets", "dependents", "facts"))
    last = state["last"]
    touched = set()
    reader = _FrameReader(source.frames, source.nodes)
    info = OrderedDict()
    leaf_cache = OrderedDict() if blocks is not None else {}
    facts = RunFacts()

    def details(ref):
        if ref not in info:
            if len(reader._memo) > 32_000:
                reader._memo.clear()
            value = reader._resolve({"ref": ref})
            info[ref] = value, len(json_bytes(value))
            if blocks is not None and len(info) > 1024:
                info.popitem(last=False)
        info.move_to_end(ref)
        return info[ref]

    if blocks is None:
        initial = {}
        for page, leaf in enumerate(active):
            for offset, ref in enumerate(leaf):
                run, _ = details(ref)
                initial[run["id"]] = (page*CHUNK + offset, run)
        facts.update({}, initial)
    elif "accumulator" in state:
        facts.__dict__.update(state["accumulator"])
        for row in facts.families.values():
            for key, value in row.items():
                if isinstance(value, tuple):
                    row[key] = Fraction(*value)
    totals, previous = state.get("latest_facts", facts_at[-1] if facts_at else (None, None))
    selected = state.get("selected", [])
    finish_tasks = {}
    count = state["count"]
    for ordinal in range(_workshop_start(count+1)-1, count):
        task = _finished(reader, ordinal)
        if task:
            finish_tasks[task] = ordinal+1
    workshop_start = _workshop_start(count+1)
    for ordinal in range(count, len(source.frames)):
        if blocks is not None and len(reader._memo) > 32_000:
            reader._memo.clear()
        node = reader._raw(ordinal)
        seq = node["seq"]
        ref = node.get("runs", {}).get("ref")
        if ref != last:
            leaves = []
            if ref is not None:
                _leaves(source.nodes, ref, leaves, leaf_cache)
                if blocks is not None and len(leaf_cache) > 4096:
                    leaf_cache.clear()
            updates = [{}, {}]
            for page in range(max(len(leaves), len(active))):
                older = active[page] if page < len(active) else ()
                newer = leaves[page] if page < len(leaves) else ()
                if older == newer:
                    continue
                first = page * CHUNK
                for offset in range(max(len(older), len(newer))):
                    old = older[offset] if offset < len(older) else None
                    new = newer[offset] if offset < len(newer) else None
                    if old == new:
                        continue
                    pos = first + offset
                    for value, changed in zip((old, new), updates):
                        if value is not None:
                            run, _ = details(value)
                            changed[run["id"]] = (pos, value, run)
                    while len(timelines) <= pos:
                        timelines.append([])
                    timelines[pos].append((seq, new))
                touched.add(first)
            older, newer = updates
            for key in older.keys() | newer.keys():
                new = newer.get(key)
                new_ref = None if new is None else new[1]
                targets.setdefault(key, []).append((seq, new_ref))
                touched.update(dependents.get(key, ()))
                if new is not None:
                    target = _target(new[2])
                    if target is not None:
                        dependents.setdefault(target, set()).add(new[0]//CHUNK*CHUNK)
            facts.update(*({key: (pos, run) for key, (pos, _, run) in changed.items()} for changed in updates))
            active = leaves
            selected = _recent([item for leaf in leaves[-2:] for item in leaf], lambda item: details(item)[1])
            if blocks is None:
                previews[ref] = selected
            totals = facts.totals(totals) if len(selected) != len(facts.runs) else None
            last = ref

        task = _finished(reader, ordinal)
        start = _workshop_start(seq)
        if start != workshop_start:
            finish_tasks = {key: at for key, at in finish_tasks.items() if at >= start}
            workshop_start = start
        if task:
            finish_tasks[task] = seq
        context = None
        if totals is not None:
            ids = set(finish_tasks) | {task["id"] for task in reader.tasks(ordinal)}
            recent = [details(item)[0] for item in selected]
            context = facts.context(recent, node.get("at"), ids)
            if previous is not None:
                if context == previous:
                    context = previous
                else:
                    for key in ("run_presence", "run_task_reviewers"):
                        context[key] = unchanged(context[key], previous[key])
        if blocks is None:
            facts_at.append((totals, context))
        else:
            blocks.add(selected, totals, context)
        previous = context

    encoder = Encoder(source.nodes, chunked=True)
    for first in sorted(touched):
        pages[first] = _page(source, encoder, first, timelines, targets)
    directory = {key: source.identity[key] for key in IDENTITY}
    entries = [pages[first][0] for first in sorted(pages)]
    raw = json_bytes({**directory, "version": VERSION, "pages": entries})
    validate_directory(raw, directory)
    files = {directory_path(directory): raw}
    files.update({page_path(entry[1]): pages[entry[0]][1] for entry in entries})

    count = len(source.frames)
    state.update(count=count, prefix=_prefix(source, count), revision=revision, active=active, last=last)
    if blocks is not None:
        accumulator = dict(vars(facts))
        accumulator["families"] = {family: {
            key: (value.numerator, value.denominator) if isinstance(value, Fraction) else value
            for key, value in row.items()} for family, row in facts.families.items()}
        state.update(blocks=blocks.closed, tail=blocks.tail, selected=selected, latest_facts=(totals, previous),
                     accumulator=accumulator)
    payload = marshal.dumps(state)
    if len(payload) <= CACHE_DECODED:
        payload = b"z" + zlib.compress(payload, level=1)
        if len(payload) + 65 <= CACHE_BYTES:
            private.mkdir(exist_ok=True, parents=True)
            atomic_write(cache, seal(payload, integrity_key, b"run-state").hex().encode() + b"\n" + payload)

    if blocks is not None:
        return blocks, files

    frames = []
    encoded = {}
    for reference, (totals, context) in zip(source.frames, facts_at):
        if totals is None:
            frames.append(reference)
            continue
        node = source.nodes[reference["ref"]]
        ref = node["runs"]["ref"]
        recent = encoder.sequence([{"ref": item} for item in previews[ref]])
        fields = {}
        for key, value in (("run_totals", totals), *context.items()):
            if id(value) not in encoded:
                encoded[id(value)] = encoder.value(value)
            fields[key] = encoded[id(value)]
        frames.append(encoder.intern({**node, "runs": recent, **fields}))
    root = encoder.intern({**source.root, "frames": encoder.sequence(frames)})
    return {"version": 4, "nodes": encoder.nodes, "parts": [], "root": root}, files


CURRENT_RUNS = "current-run-directories.json"


def retain(files, read_previous, *, current=None):
    """Keep run dependencies of retained current snapshots and portion listings."""
    from .history_portion_publish import RETAINED_INDEX
    from .publish import CURRENT_RETENTION_INDEX

    remaining = RETAINED_BYTES
    current_listing = json.loads(files.get("history-portions.json", b"{}"))

    def keep(identity, generation=None):
        nonlocal remaining
        if generation is None and "run_generation" in current_listing:
            latest = current_listing["identity"]
            if all(identity[key] == latest[key] for key in IDENTITY):
                # A cached heads-only reader cannot distinguish these two revisions.
                return False
        directory = directory_path(identity, generation)
        active = files.get(directory)
        try:
            if active is not None:
                if validate_directory(active, identity).get("generation") != generation:
                    return False
                if generation is not None:
                    return True
            raw = read_previous(directory, DIRECTORY_BYTES)
            if raw is None or raw == active:
                return active is not None
            value = validate_directory(raw, identity)
            if value.get("generation") != generation:
                return active is not None
            additions = {}
            if active is None:
                additions[directory] = raw
            cost = sum(map(len, additions.values()))
            if cost > remaining:
                return False
            for _, digest, compressed, _, _ in value["pages"]:
                target = page_path(digest)
                if target in files or target in additions:
                    continue
                if cost + compressed > remaining:
                    raise ValueError("Retained run page byte ceiling")
                body = read_previous(target, compressed)
                if body is None or len(body) != compressed or hashlib.sha256(body).hexdigest() != digest:
                    raise ValueError("Missing or damaged retained run page")
                additions[target] = body
                cost += compressed
        except (TypeError, ValueError, KeyError):
            return active is not None
        files.update(additions)
        remaining -= cost
        return True

    if current is not None and CURRENT_RETENTION_INDEX in current:
        raw = read_previous(CURRENT_RUNS, 16_384)
        try:
            previous = json.loads(raw) if raw else {}
        except ValueError:
            previous = {}
        if not isinstance(previous, dict):
            previous = {}
        paths = json.loads(current[CURRENT_RETENTION_INDEX])
        manifest = json.loads(current["current.json"])
        latest = manifest.get("gzip")
        current_identity = current_listing["identity"]
        kept_paths, kept_directories = [], {}
        for path in paths:
            if path == latest:
                identity = {key: current_identity[key] for key in IDENTITY}
                if "run_generation" in current_listing:
                    identity["run_generation"] = current_listing["run_generation"]
            else:
                identity = previous.get(path)
            if identity is not None:
                try:
                    alive = keep(identity, identity.get("run_generation"))
                except (KeyError, TypeError, ValueError):
                    alive = False
                if not alive and path != latest:
                    current.pop(path, None)
                    continue
                kept_directories[path] = identity
            kept_paths.append(path)
        current[CURRENT_RETENTION_INDEX] = json_bytes(kept_paths)
        current[CURRENT_RUNS] = json_bytes(kept_directories)

    def portion_paths(listing):
        paths = {entry["path"] for entry in listing.get("portions", ())}
        if "metadata" in listing:
            paths.add(listing["metadata"]["path"])
        return paths

    used = portion_paths(current_listing)
    retained, dropped = [], set()
    for path in json.loads(files[RETAINED_INDEX]):
        listing = json.loads(files[path])
        identity = listing["identity"]
        generation = listing.get("run_generation")
        if listing.get("version", VERSION) == 1 or keep(identity, generation):
            retained.append(path)
            used.update(portion_paths(listing))
        else:
            if listing == current_listing:
                raise ValueError("Current portion listing has no matching run history")
            del files[path]
            dropped.update(portion_paths(listing))

    for path in dropped-used:
        files.pop(path, None)
    files[RETAINED_INDEX] = json_bytes(retained)
