# Explorer journal pickups

The existing timing notice counts one reply per successful, timed `read`,
`digest` or `status` receipt. Batch slots already produce those receipts.
The Explorer report now also shows how many originating mailbox pickups
prepared those replies. Each direct read counts once, and slots from the same
batch share one pickup. The report leaves this count unknown if a counted
receipt predates the origin field or the archive supplies no reading figures.

A disposable coordinator served two reads in one batch and one separately.
The existing meter reported three reading replies. The added field reported
two pickups while retaining all three replies and their JSON result sizes.
Retrying the batch kept the count at two. Removing one receipt's origin kept
the reply and byte counts and made the pickup count unknown.

The count covers origins of retained, successful, timed read receipts.
It excludes transport retries and separate retrieval of omitted batch bodies.
Use it for journal pickups once independently integrated and installed.
Live pickup costs, repeated source lookups and reading-only tokens are pending.

Across the mailbox, batch, archive, metrics and Explorer evidence suites,
91 tests passed and one sandbox test was skipped. `git diff --check` passed.

## Source digests

| Path | SHA-256 |
| --- | --- |
| `house/mailbox.py` | `454ef1ef05d48b082109bbc050a0a234bc8f60844d2d9480507ef3c6da72c918` |
| `house/work_metrics.py` | `544683577befc46d10e0e929eb83cac2b28f84249a0f31deb48237848c72fc85` |
| `scripts/explorer_wake_evidence.py` | `a03990c6ad31bdf359acd35e09641e013af40024a159f89e0cd7af198aedb886` |
| `tests/test_mailbox_batch.py` | `d6259aad73770104d04b640649a382be4e918a793a8a4c30616e94a6c30d29ea` |
| `tests/test_explorer_wake_evidence.py` | `993ad6a218953a7f3be2aef9231d0d8443c2f0d95e151b68c420d8223a65de79` |
