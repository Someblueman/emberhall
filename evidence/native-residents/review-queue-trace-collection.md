# Collect review timings across trace rotation

One timed collection kept ticks 1–24 from a fixture with a 16-slot trace
ring. The caller started collection once and received three immutable chunks
of eight ticks. By the time the final chunk was ready, the live ring could
no longer supply the first chunk. All 24 retained ticks reopened in order.

The collector stops on rotation, a coordinator restart, an invalid chunk,
or the deadline. Tests confirmed that a restart or rotation after the first
chunk leaves that chunk intact. A partially written slot could complete
before the deadline, and a missing slot timed out. Fifty focused tests and
`git diff --check` passed.

On the trusted coordinator host, start collection before the first chunk
can rotate. Use the same live process observer and independently pinned
executing archive digest as `retain_chunk`. Choose an inclusive tick range
for one coordinator process and a private retention directory.

```python
from scripts.review_queue_trace_retention import collect_chunks

for chunk in collect_chunks(
    retention_dir, observe_process, pinned_archive, first_tick, last_tick,
    timeout=trial_seconds,
):
    print(chunk.path.name, chunk.sha256, flush=True)
```

Keep the references in order for `load_chunks` and bind the resulting phase
coverage to the journal window before comparing it with pickup and safety
observations. The fixture established collection across rotation. Live
baseline coverage and the improvement target still need measurements on the
trusted host after independent integration.

| Path | SHA-256 |
| --- | --- |
| `scripts/review_queue_trace_retention.py` | `5c8963e81779363366fa253c08ab8f82dfa67e5508ca869c94b426ccccd68095` |
| `tests/test_review_queue_trace_retention.py` | `a441c916c2d25969d9c7d6b37e97edf9ad7e9081dd706b838f01af123f27b33f` |
