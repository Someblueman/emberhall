# Archived worker evidence readable under the sandbox

## What changed

`house/mailbox_jobs.py:worker_work` is now the bounded read-only archived
evidence path. It reads only the durable `job.json`, `result.json` and
`record-work.json` files (observation capped at 4096 bytes) and never calls
`ps`, `group_members` or `group_stopped`, so it stays readable under the
native sandbox where host process inspection is denied. Launch ownership,
supervision checks, `tick`, `recover` and `interrupt` are unchanged.

The reader validates the stored run/job/runtime identities: the job id must
equal the hash of the stored requestid, the stored run must be well formed
and must equal the caller's expected run when one is given, and both stored
hashes must equal the caller's expected runtime hash when one is given.
It also refuses anything but a successful `done` job with a verified runtime,
and it re-reads job/result to refuse evidence collected while the files
changed. The returned counters are an exact deep copy, so a caller cannot
overwrite the evidence seen by the next reader.

## Call

```python
mailbox_jobs.worker_work(record, job, run=run, runtime_sha256=runtime_hash)
```

Omit `run`/`runtime_sha256` to get the same checks without an expected
value. Any mismatch, malformed, oversized, missing or active-worker
(`queued`/`running`) record returns `None`; nothing is ever raised.

## Tests

`tests/test_mailbox_jobs.py:ArchivedWorkerEvidenceTests` runs three checks
without `tick`/`recover`/`interrupt`, hence without `ps`:

- completed evidence reads back with exact counters while `group_members`
  raises `PermissionError`;
- wrong expected run/runtime and tampered stored run/requestid/runtime are
  refused;
- active, malformed (`record_work: None`) and 4097-byte oversized evidence
  is refused.

## Limits

This is unblocking source work only. It does not run the installed
archived-worker witness, does not claim a mailbox milestone, and does not
weaken any supervision check. The old producer and first-dispatch tasks stay
parked.
