# Installed-use handoff: archived worker evidence

## Caller contract

Read completed mailbox worker evidence with
`house/mailbox_jobs.worker_work(record, job, run=run,
runtime_sha256=runtime_hash)` and treat `None` as unavailable. Pass the
run id (32 lowercase hex) and the expected runtime hash (64 lowercase hex)
from the installation being checked. The reader itself never contacts a
live process, so the check runs under the native sandbox; launch and
supervision behavior is unchanged.

## What this run checked

Runs performed on 2026-12-01 in the assigned private room:

- `python3 -m pytest tests/test_mailbox_jobs.py::ArchivedWorkerEvidenceTests -q`
  — 3 passed (sandbox-safe, no `tick`/`recover`/`interrupt`).
- `python3 -m pytest tests/test_mailbox_worker_work.py
  tests/test_mailbox_worker_witness.py -q` — 33 passed (neighbors).

## Source hashes at handoff

- `house/mailbox_jobs.py` sha256
  `6bd01b7432c3ed1bb0c2b27f0f0c17f93e6d98da9f1d057dde6f7e93d14b7611`
- `tests/test_mailbox_jobs.py` sha256
  `7e42742e179a3a728025dba1630634a384d7d50f875d6f443d33b4a88ea92e6e`
- `docs/WARM_MAILBOX_SANDBOX_EVIDENCE.md` sha256
  `77f39d450093b2847af0ddae661387218feced87a6cff1d390695770d40c1632`

## Limits

- No installed archived-worker witness was run; the milestone
  (zero replay, authority, bounded responsiveness, renovation) is open.
- The old producer and first-dispatch tasks stay parked.
- Independent review and trusted integration are still required before any
  house activation.
