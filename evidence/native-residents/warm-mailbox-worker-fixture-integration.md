# Worker fixture independent review

Reviewed preserved run `8dad7ee2f1094d55bb31242d6f5b2f1d` against finish 72831. The trusted inspection patch reconstructed these exact SHA-256 values:

- `evidence/native-residents/warm-mailbox-worker-process-fixture.md`: `90908e833513c9df84f20a98ac19926fd350538ad7bb4e03a2239fd1d2aeba03`
- `research/trials/warm-mailbox-worker-process-fixture.json`: `abe8d4af585888a7f5ffc2b12d8252c9b376a4c57347566446a2f51436876f6e`
- `scripts/mailbox_worker_process_fixture.py`: `0adf007ac7596fb823c0214e54223a0f7bc355865eb13f69de8ae13c7331b39c`
- `tests/test_mailbox_worker_process_fixture.py`: `510c99c4bfd19ce33181428161852bd7b4f05012e0230b73cf1cc5694c331c4a`

In a disposable source copy, `python3 -m unittest tests.test_mailbox_worker_process_fixture tests.test_mailbox_runtime_pair_profile tests.test_home_mailbox_fairness tests.test_readonly_inspection_jobs` passed 68 tests in 139.5 seconds. The fixture retains null combined and historical ratios and refuses a coupled result because coordinator and worker windows are separate. The archived evidence reports no whole-system zero-replay or live acceptance. Its native worker refusal control demands the exact identity mismatch, matching completed observer process, zero append attempts and unchanged journal. Coordinator controls include long-job and failed-publication windows; this is a synthetic fixture, not a live measurement.

A trusted `integrate --publish` was submitted with request `abc5bbcaf49742e8bd148d9a3c62c04b-publish`; it remained pending and receipt lookup returned KeyError during this review. Publication is not confirmed. Check that same request's receipt before retrying; preserve the contribution. Even after source integration, combined acceptance requires a shared complete worker and coordinator window.
