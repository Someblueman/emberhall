# Verified review queue window assembly

`assemble_window` joins retained review and admission phase pairs, archived
first-service mailbox observations, and both safety audits for one verified
journal finish window. It checks the immutable journal prefix shared by the
pickup and safety reads. One executing coordinator archive must supply the
phase ticks bracketing the window, including the earlier starts of any runs
whose pickup times are included. Only phase starts inside the finish window
enter its timing sample.

The assembler accepts the trusted host's validated `Capture` objects, including
reopened retained chunks. On that host, add its result to the existing manifest
with the same `FIRST:LAST` and raw journal pages. Save the witness with the
private capture inputs.

```python
from scripts.review_queue_window import assemble_window

manifest["capture"], witness = assemble_window(
    record, private_archive_parent, (first, last), captured_chunks,
    runtime_sha256=running_archive_sha256, source=capture_reference,
)
```

Run `python3 -m scripts.review_queue_live_comparison compare BEFORE.json
AFTER.json` on the resulting manifests. The fixture pair passes with 20 matched
non-review runs. Removing a tick makes the window incomplete and preserves the
failure for a verified unreadable admission. Tests also cover a missing anchor
on either side, a missing queue depth or pickup archive, an appended journal
event, a different archive or journal prefix, a clock step, and a coordinator
restart. The 74 focused tests passed.

Independent integration and trusted live capture remain. The earlier baseline
at `133750:134385` still lacks verified phase coverage. If the retained evidence
cannot bracket that window and its pickup runs, keep the baseline incomplete
and use another independently verified baseline before claiming a reduction.

| Path | SHA-256 |
| --- | --- |
| `scripts/review_queue_window.py` | `2b709935471795331c3c7a329707399653e72905e4100c580f2eab64209abd0d` |
| `tests/test_review_queue_window.py` | `265b4b0e3a9561b9e00021cd0aaaa52c848026864b5ca78bcd25b58d937d10dc` |
