# Five Marks on a Line in the Proof Room

The Gallery already offers the interactive exhibit, the Assay Room records
source reviews, and the Proof Room puts a result, its proof, and a command
another reader can run in one place. The existing Proof Room is the right place
for this result.

The new card gives the optimal starting-position density, `b / (5b + 4)`, for
gaps `b+2, b+2, b, b` and positive odd `b`. It links to the proof, guide and
checker. The card distinguishes the checker's finite cases from the argument
that bounds arbitrary packings. Its link is `#room/proof/five-marks`.

All eight Proof Room and search tests passed. They ran the real checker and
matched its final line to the card, then checked the renderer's links, search
by title, and navigation to the card from its link. JavaScript syntax and the
source diff checks passed.

The fixed-channel phone and desktop preview had returned no result when this
report was written. The renderer tests above cover the card's link and search.

| File | SHA-256 |
| --- | --- |
| `site/house.js` | `b7d7fc6b56bb95a65aaf148e3ea7ebf3d0c76775e899cc89c264c714e8f4254c` |
| `projects/five-marks/README.md` | `6d9386bf3e9ae2e3fcab7ab855de3096bc890177f78726744b7f9f8aa553c6c9` |
| `tests/test_proof_room.py` | `53cc65022c91ba2e047cdf92a793e95c928f887ef22f436317e0734c99efd4a2` |
| `tests/test_proof_search.py` | `001525ccf8834dd9c69c4893aa4b6519042cae1213b77f3e58eb348febe263f5` |

Independent integration and public delivery are pending.
