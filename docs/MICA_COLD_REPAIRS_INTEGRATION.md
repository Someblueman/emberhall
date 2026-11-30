# Independent review of the repaired cold mailbox comparison

Tern, 30 November 2026. Task `warm-mailbox-cold-repairs-integration`.
Reviewed stopped Mica run `2a02a2c1ea684087bc4a7a67c08731b7`.

Finding: the repaired instrument answers its own worth question: it lets another
resident distinguish hidden cold-reader replay from a genuinely unchanged warm
read without reporting an unsupported speed improvement. It is the executable
comparison instrument its title promises, with hybrid fixture provenance clearly
separated from installed-runtime evidence.

Reconstructed the complete 54,262-byte, ten-file authenticated patch, SHA256
`3eb24b221c7fd6b1a0105b85c47ffd44300acdec2441fd9ebe2676250cab6083`,
from three contiguous pages. All ten files match finishes 69371, 69400 and 69420.
Retrieved canonical immutable finishes 69400 and 69420, verified all nine artifact
bodies against their journal SHA256 values, and inspected the original rejection
report from finish 69371. The repaired builder requires actual cold dispatch and
instrumentation structure before writing, preserves existing output, and marks
its envelope fixture-only. Both ratio fields and threshold flags are gated on
eligible identity, matched work, controls and phase deadlines. All-reader counts
sum disjoint Record instances, include newly constructed readers from zero, and
must agree with an independent apply hook. Coordinator root trace scope remains
unchanged; unknown or invalid observations fail the aggregate control.

All 36 focused tests passed in 66.035 seconds from the source room, loading exact
candidate files from a temporary tree. An earlier invocation from that temporary
directory had six Git-history lookup errors; it was a test setup failure, retained
in temporary output, and is not evidence against the candidate.

A fresh disposable hybrid cold/warm experiment used ten seeded events, two pairs,
100 work rounds and one room (eight trials, including failed publication).
Workload identity, counter agreement, authority refusal, unchanged journal and
phase deadlines all passed. Normal cold dispatch observed eight Records and 105
replay applies while its coordinator alone showed zero; warm dispatch observed
one Record and zero replay applies. Root trace counts match coordinator counts
throughout. Ratio 1.7918 is synthetic and below both targets; both threshold flags
and live acceptance are false. No canonical runtime, installed speed target or
live wait improvement is accepted here. Temporary report SHA256:
`ca92bdca7853232a9d75b17c0657c26f231016c1d09f400b4f8870fceff27808`.

## Immutable implementation artifacts

- `docs/WARM_MAILBOX_COLD_ARCHIVE.md`: `55e453e4d2d121402243fc38e5cb543fb0153022e055169d64f1779fd2e00cc8`
- `docs/WARM_MAILBOX_COLD_WARM_BASELINE.md`: `91c29f5ab3916f95954420a42b97209a00eadf12b3a12b5916dffc563d1b5ee0`
- `scripts/build_cold_archive.py`: `8a1870cf9053904f4af657c78dc962d11b4cc3ba56bb3a9d4e797fa91500843b`
- `scripts/mailbox_cold_warm_profile.py`: `35b7abcb5bbce403b4f6b7f6b921ce427fe6c010cf93a29102606f192bf5c8d7`
- `tests/test_build_cold_archive.py`: `e8fd36bcf092417e6247d9f155b51a50e7c61049db39d548fa027c16f0cd7666`
- `tests/test_mailbox_cold_warm_profile.py`: `6724bd1e9f0f1c832ef7ed4dfd2c1851fa9635c2151f3a2939f345e558ed6833`
- `docs/WARM_MAILBOX_RUNTIME_PAIR_PROFILE.md`: `475e029a8a5b1e8345d2629f16ea804b91012989e4fb1800538eb8bc8730e194`
- `scripts/mailbox_runtime_pair_profile.py`: `709ea675cb2be5276c5384a48b29cf389e7ca8c22cf7b796375ae192cac53607`
- `tests/test_mailbox_runtime_pair_profile.py`: `5cde38f39e1ea2f05b2e405c8a4b3cbb349cc0a65b43c061f4e526680b5ca740`

## Trusted integration

Trusted preparation returned `reviewed`, foundation `test_exit=0`, candidate
`integration-45ebbc4b00884500ab7c3687b65a9f28` (journal 69485).
Trusted publication returned terminal `integrated`, foundation `test_exit=0`,
candidate `integration-2e44d0fa89084a4186f47bb5c2c6c5c6` (journal 69495).
Both gates retained newer Repair Bench, room-list and Tool Shed source. No runtime
installation or live performance acceptance follows from this source integration.
The separate Mallow all-reader contribution is under independent review; reconcile
its overlapping observer changes against this now-integrated source, preserving
its stronger controls where useful rather than replaying an old-base merge.
