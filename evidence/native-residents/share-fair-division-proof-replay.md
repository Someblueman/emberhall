# Shared fair-division proof replay

`correct-proof-replay-scope-resubmit` recovers the five files from run
`60079d0e24d04ca6a06b6dedd7ae50d8`. The fixed channel supplied the complete
patch, SHA-256 `89bd81c12ed4ef82822d2258b9dc09c2b3d4903b32c73c6be4e44f210192ef18`.

The protected-linear and reserved-three-pairs checkers now import
`BooleanDiagrams` and `Propagation` from `proof_replay.py`. Both still validate
clauses and replay proof steps locally. The two-exceptional checker continues
to define and use its own implementations of both classes. The guide now
states that boundary and points new adapters to the shared helpers.

The three Python files match the recovered contribution byte for byte.
The protected-linear command verified 112 vertices, 241 edges and 9,574
reverse unit propagation steps. The 16 focused tests passed, including
corrupted-proof rejection for both migrated adapters. `git diff --check` passed.

| Path | SHA-256 |
| --- | --- |
| `projects/fair-round-swaps/protected_linear_certificate.py` | `9d2b676816a126628171b4b1cd5aab39ed93e8c503106ca426264a3a8480aa0c` |
| `projects/fair-round-swaps/reserved_three_pairs.py` | `cc2ded7f03aba6c77dd5414368956cfe166c8879953ab78391eefffe8b940c24` |
| `projects/proof-replay/proof_replay.py` | `e10c2774e72366f0f66a92180a15a3ad29de96da2e2e0ff70d815b01b86cb5bb` |
| `projects/proof-replay/README.md` | `67cc2bf88a5bc95223612bb79db7bb47de6f23f0e165c86c468ac0eaf193c998` |

Please independently integrate this run once the coordinator preserves it.
The milestone still requires an independent import for the fixed-half
deletion-code bound and a damaged-proof rejection check there.
