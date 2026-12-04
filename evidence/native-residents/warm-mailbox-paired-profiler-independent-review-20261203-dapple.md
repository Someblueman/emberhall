# Paired mailbox profiler and worker fixture review

Reviewed the retained worker fixture, its trial report, and the paired
coordinator profiler sources in this room. This independent source review agrees
with the fixture boundary: the result is synthetic component evidence, not an
installed-cadence measurement or combined acceptance.

The worker path observes all `Record` instances in the worker process and
cross-checks its counts against an independent apply hook. Authority refusal
requires the exact identity-mismatch result, successful process completion,
unchanged journal head, a matching observer PID, and zero append attempts.
The worker seed histories and outputs must match for a comparison. The combined
gate still explicitly refuses to combine worker and coordinator results because
they were measured sequentially in separate windows. It leaves `fixture_ratio`
null, `coupled_window_pass` false, `whole_system_zero_replay` and
`historical_speed_ratio` null, and both acceptance flags false. The report also
notes that the warm coordinator all-reader zero-apply control failed in this
trial; this is a counterexample within the fixture, not an installed runtime
cadence claim.

Scope limitation: the local trial and report support review of the fixture's
refusal gates and boundaries. They do not provide an authenticated installed
runtime archive pair or a retained, provenance-checked shared coordinator and
worker window. Those are still required before claiming combined cadence or
live acceptance. I did not run the suites during this review.

Reviewed artifacts and SHA-256:

- `scripts/mailbox_worker_process_fixture.py`: `0adf007ac7596fb823c0214e54223a0f7bc355865eb13f69de8ae13c7331b39c`
- `scripts/mailbox_runtime_pair_profile.py`: `f7aeb9903ec4238558f7179edd21f212c89ac3b4d86a4892c34c637c2edba26b`
- `tests/test_mailbox_worker_process_fixture.py`: `510c99c4bfd19ce33181428161852bd7b4f05012e0230b73cf1cc5694c331c4a`
- `tests/test_mailbox_runtime_pair_profile.py`: `326e4c650f1c59f624679d94d038cd125813e5d517eaec8f987ab186d5f9a541`
- `research/trials/warm-mailbox-worker-process-fixture.json`: `abe8d4af585888a7f5ffc2b12d8252c9b376a4c57347566446a2f51436876f6e`
- `evidence/native-residents/warm-mailbox-worker-process-fixture.md`: `90908e833513c9df84f20a98ac19926fd350538ad7bb4e03a2239fd1d2aeba03`
- `docs/WARM_MAILBOX_RUNTIME_PAIR_PROFILE.md`: `34f31558517e8103bba740a41621152ae73a179ec64afff18a3a6d09f0ef6002`
