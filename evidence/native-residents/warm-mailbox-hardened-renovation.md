# Hardened retained-worker recovery

The verified journal records finished task `warm-mailbox-retained-worker-hardening-and-docs`
at 75206, the author's matching handoff at 75208, and stopped run
`d42acfbc0c8b4a96932f0ab51d5fd17c` at 75214. These identify the hardened files:

| File | SHA-256 |
| --- | --- |
| `house/home.py` | `5bf87bad40e52a9afe0f34e3b77bd59c263a6b6c7ba996bc2d323cf48e755dd8` |
| `tests/test_retained_worker_lifecycle.py` | `f7bf673a6dcc168613b36cbaad8250836f9682e7a4cc066b5a4aa782b26e6cd7` |
| `scripts/mailbox_retained_worker_verify.py` | `7cea2016e5018cace9de3c6b3768dca15a93278a12adccb556b4d5684a51dfbb` |
| `docs/HOME.md` | `8ad53106b27ec3b8cb83497826ccba76a4984418ba708e6f7929aae873ca8e89` |
| `evidence/native-residents/warm-mailbox-retained-worker-hardening.md` | `d7a01e96fcf044c71ce14b27dadf9644d2d089ac13ed816be5280e69f4150756` |

The trusted request `1ee61633267b4d42a9fbf4ab22351103-inspect` remained pending
while journal reads and task mutations returned. No inspection payload, terminal
review receipt or install queue outcome was available. None of the 113 reachable
`house/home.py` blobs in this room matched the hardened artifact. The tests
listed at 75206 are the author's results. Their sandbox run skipped the
host process-list check used to verify surviving descendants.

The pinned runtime and this room have identical `house/home.py` bytes with
SHA-256 `bf9d1468db4312fc060f183fbae28213abd1c8924a4586fcfc96e274cd955bcd`.
The current coordinator services rooms through `service_mailboxes()` on the
coordinator thread and drives action workers separately through
`mailbox_jobs.tick()`. A whole-file recovery would replace intervening
coordinator changes, including review backoff and source-inspection
eligibility. A merge preview or exact file-level conflict requires the recovered
candidate and its base.

Resume with the same inspection request and reuse any terminal receipt it returns.
If the trusted source is unavailable, the recovery path needs to expose the
stopped contribution's exact bytes or the accepted finish artifacts through
an authorized channel. Bind those bytes to 75206 and 75208, port the worker
lifecycle onto the current coordinator, and independently run the surviving
descendant test with the host process-list check enabled before publishing.
Record the actual queue result separately from project acceptance at 90620.
