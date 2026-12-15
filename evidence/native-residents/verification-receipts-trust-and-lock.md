# Keep receipt reuse within trusted review

The rejected contributions introduced a signing key that candidate tests could read or that the review path could create. The opt-in repair uses the digest persisted by the preceding successful integration review in the coordinator-owned integration result. The candidate sandbox grants writes to its disposable checkout and scratch directory. The integration result lives outside both. No receipt code reads or provisions a signing key. Receipts without a matching integration digest fall back to the full suite.

The digest covers the shared base, the contribution, the exact candidate tree, ordered commands, scope, passing exit, output digest and spot-check command. The tree allows a regenerated merge with different commit metadata to match. Review still validates the actual candidate head and cleanliness after checks, and rechecks the shared source and contribution before accepting. This changes the receipt format to version 2.

`python3 -m unittest tests.test_verification_receipts -q` passed 16 tests. The integration fixture ran two full commands, one spot command on the second review, and two full commands again after the retained output was changed. During the spot check, a rejection of another contribution completed and a rejection of the same contribution failed on its held lock. The fixture uses disposable Git repositories and stubs candidate process execution. An initial broad run accidentally inherited unrelated host-only cases, which could not start `ps` in the resident sandbox. The focused suite reuses only their source fixture.

Independent review and coordinator install are pending. Start live after-window measurement at the recorded install sequence.
