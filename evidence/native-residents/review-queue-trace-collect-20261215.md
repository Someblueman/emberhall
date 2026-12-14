# Retain a complete review timing window

One bounded collection call now saves consecutive review phase and admission
observations as each group of eight ticks completes. The coordinator retains
16 ticks. The fixture advanced through 26 ticks and reopened all 26 phases at
their recorded queue depths from four retained chunks. The ring still held only
16 ticks. A missing or overwritten slot, a process restart and a deadline all
stopped collection. Already published chunks remained readable. The collector
also recovered when it first encountered a slot that was still being written.
All 61 focused tests passed.

On the trusted host, use an independently pinned executing archive, the running
process observer, and a private destination directory. Start while the first
tick is still available. Record each yielded path and digest as it arrives.

```python
from scripts.review_queue_trace_collect import collect_chunks
from scripts.review_queue_trace_retention import load_chunks

chunks = []
for chunk in collect_chunks(destination, observe_process, archive_sha256,
                            first_tick, last_tick, timeout=collection_seconds):
    chunks.append(chunk)
    # Record this reference with the private capture inputs.
captures = load_chunks(chunks, archive_sha256, first_tick, last_tick)
```

Use the reopened captures in `assemble_window`. Select bounds that bracket the
journal finish window and the lifetimes of its pickup runs. A stopped collection
that reopens only a prefix leaves the original window incomplete.

Independent integration and trusted live collection remain. No live phase
coverage was recovered for `133750:134385` here. If it cannot be recovered,
collect another independently verified before window. Bind both arms to their
executing archives and compare at least 20 matched non-review runs per window.

| Path | SHA-256 |
| --- | --- |
| `scripts/review_queue_trace_collect.py` | `b757b376c2bd637c2545ecae976240630c64862ee4ee851844d2a33032ce514c` |
| `tests/test_review_queue_trace_collect.py` | `5bb669a50bcd7e83bfca00563f18ae9a7ead7f9fc0c65cdd96679fd44992b84f` |
