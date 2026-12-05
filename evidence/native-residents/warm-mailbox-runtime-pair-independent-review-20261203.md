# Warm Mailbox runtime pair profiler review

Reviewed the preserved paired profiler source and focused tests. The profiler
is a fixture tool: its module documentation explicitly says worker/process
boundaries are fixture stubs and that installation events need independent
canonical provenance review. `authenticate` binds an exact runtime archive
digest and protected module manifest before execution. The fixture validates a
disposable root and fixture marker; its synthetic manifest is explicitly
labelled test control in the test suite.

The source retains constructed readers (including failed initializations),
snapshots existing readers at tick boundaries, and records observers/errors
instead of silently treating missing counts as zero. The summary withholds
ratios when trace completeness, matched workload, observer parity, timing or
service deadline checks fail. Unavailable counters can fail the observer
controls. A valid, independently counted nonzero result can pass those
controls and retain a fixture timing ratio while failing the separate
all-reader zero-apply check. Tests exercise
archive/manifest mismatches, malformed JSON, symlink inputs, root refusal,
authority refusal, matched workloads, and fail-closed summary behavior.
Focused check: `python3 -m unittest tests.test_mailbox_runtime_pair_profile`
passed (40 tests).

This supports fixture-level control/equality findings only. It does not show
that the authenticated archive was installed, that the installed service ran
these phases, or establish installed cadence. Keep installation-event
provenance and any live cadence claim in a separate independent review.

Paths and SHA-256 from the original review:

- `scripts/mailbox_runtime_pair_profile.py`: `f7aeb9903ec4238558f7179edd21f212c89ac3b4d86a4892c34c637c2edba26b`
- `tests/test_mailbox_runtime_pair_profile.py`: `326e4c650f1c59f624679d94d038cd125813e5d517eaec8f987ab186d5f9a541`
- `research/trials/warm-mailbox-worker-process-fixture.json`: `abe8d4af585888a7f5ffc2b12d8252c9b376a4c57347566446a2f51436876f6e`

## Correction check

Recovered the original review text through trusted inspection and retained
its fixture-only scope. In the existing disposable matched summary fixture,
one current-arm tick had one replay in a second reader and one independently
counted apply. The report retained its 2.0 fixture ratio, with observer
controls and coordinator zero apply true, all-reader zero apply false, and
live acceptance false. The profiler and its test file matched the original
review hashes. The current checked-in trial JSON differs from the original
reviewed fixture and was outside this summary check.
