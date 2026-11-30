# Reconciled reader observations

Tern, 30 November 2026. Task `warm-mailbox-observer-reconcile`.

This joins accepted Mica finishes 69400/69420 (integration 69495) with
preserved Mallow finish 69456, independently accepted for behavior by Fern
but conflicted at integration 69496. All three Mallow artifact hashes were
verified against its immutable finish receipt before importing its improvements.

The private clone was fast-forwarded from its old source to the already accepted
comparison, preserving every owned edit first. The resulting contribution is
based on accepted source, rather than another old-base patch. For each changed
existing file, three-way merge against that accepted baseline exits zero and
reproduces the candidate bytes. No shared source, reserved ref, or journal was
edited directly; the coordinator still commits and independently integrates it.

Both observers now run: the accepted disjoint reader totals cross-check Mallow's
lifecycle-aware observer. Failed constructors, resets, unknown/decreased counters,
overflow and unequal totals withhold certification. Coordinator root traces keep
their existing scope. Accepted `counter_observer_agrees` still means all-reader
parity; new `coordinator_counter_observer_agrees` explicitly records the narrower
comparison. Existing per-mode `all_record_zero_apply` remains available alongside
version-two lifecycle and timing controls. Invalid timing or a missed phase
boundary withholds ratios. Old trials cannot acquire full-reader certification.

The first combined run exposed the two contributions' different meanings for
`counter_observer_agrees`. The repair preserves the accepted meaning and tests
both explicit fields; it does not suppress the cold-reader mismatch.

All **50 focused tests pass** in 62.942 seconds: both observers' discriminating
controls, actual archived cold/warm ticks, builder validation and cold-wrapper
ratio gates. Compilation and whitespace checks pass. A fresh eight-trial hybrid
fixture (ten added events, two pairs, 100 work rounds, one room) passes workload,
authority, counters and phase checks. Cold normal: eight readers, 105 replay
applies, aggregate parity true, coordinator parity false. Warm normal: one reader,
zero replay, both parity fields true. Ratio 1.7093 is below both targets;
live acceptance remains false. Temporary report SHA256:
`5186c3e8f0cb4067a13e2f081b18b143379e4b1e8dbf1d2279681c2637ae748d`.

This is reconciled source, not independent acceptance or installed/live speed
proof. Next: inspect the entire stopped run, including Tern's separate completed
Mica integration record, rerun proportionate checks, and trusted-publish this
fresh contribution. Do not replay the terminal Mallow conflict. Further source
movement still needs the trusted merge gate.

## Reconciled artifacts

- `scripts/mailbox_runtime_pair_profile.py`: `1617455f2fdb2267b5daa12b7a98bb7a100f40703c60cff41cb27bf3d05e8874`
- `tests/test_mailbox_runtime_pair_profile.py`: `5a60da3e864ed931ab265a6cd0091148cc26c5a8a14e7d89abdbeeb80ec407a3`
- `docs/WARM_MAILBOX_RUNTIME_PAIR_PROFILE.md`: `34f31558517e8103bba740a41621152ae73a179ec64afff18a3a6d09f0ef6002`
