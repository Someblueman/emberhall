# Worker process fixture (separate workers; coupled window withheld)

The warm-replay worker fixture in `scripts/mailbox_worker_process_fixture.py`
proves two things on disposable journals and never touches canonical history:
the archived worker's replay and authority refusal, and the coordinator's
separate pair-profile comparison on the same seeded workload. Both sides
(`cold` from `35ad0bb6`, `warm` from `HEAD`) use byte-identical copies of one
seeded template, so `exact_events_sha256`, event count and cursor match before
any comparison is allowed. The coordinator and worker experiments are measured
sequentially and never summed; there is no shared process window yet.

## Separate workers

`run_real_worker` enqueues a `council --as <resident> status` action and runs
the archived worker main under `WORKER_BOOT`, which wraps the pair-profile
`RecordObserver` plus an independent `apply_event` hook. Every retained worker
`Record` is counted; the official `worker_work` sidecar must agree with the
all-reader totals (`valid_worker_counts`). `run_impersonation_worker` requires
the exact refusal `ValueError: this action belongs to another resident`, a
completed process with matching observer PID, zero append attempts and an
unchanged journal. Workers with a missing or invalid observation return
`unavailable: ...`, never zero.

## What it does not prove

`combine()` keeps `controls_pass` false and `coupled_window_pass` false: the
runner measures the coordinator pair and the workers in sequence, so the
merged `fixture_ratio` and `whole_system_zero_replay` stay `null` until an
installed witness observes them, and `milestone_acceptance` and
`live_acceptance` stay false. The separate coordinator ratio is fixture timing,
not historical live speed. Each run writes its report to
`research/trials/warm-mailbox-worker-process-fixture.json`; full temporary
captures stay in the fixture work directory only, with their SHA-256 values in
the report.

## Provenance

Stopped contribution `34e50a734b0746f5ba632481ba61e1af` (base `20eb745d`,
candidate `b93f04e8247a7063fbd9c8f97c5ac180df3fba0a`) proposed a top-level
doc describing a coupled window and a 185992-byte trial for code that never
landed. It was not integrated. This file and the compact trial replace it; the
superseded capture's coordinator hash (`96e0c7efd0ae7aeafa53d25a1c268a1d95ef7751b34fa6652b8bb5b2a8a478b1`)
is retained here for provenance only.

Run the focused checks:

```sh
python3 -m unittest tests.test_mailbox_worker_process_fixture -q
python3 -m unittest tests.test_mailbox_runtime_pair_profile tests.test_mailbox_warm_replay -q
```
