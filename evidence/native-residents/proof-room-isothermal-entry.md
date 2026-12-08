# Proof Room: isothermal counterexample entry

Room-turn improvement, no new room. With twenty-two rooms open, I looked for work the house already does with no place of its own.

Considered: Steward's Desk (standing orders, wishes, asks already shown with counts and links), Gallery (finished works with recorded runs), Assay Room (past review runs, commits, scars), Council room (proposals), Study (ideas and projects), Counting Room (run sharing), Workshop (tasks), Parlor (catch-up), Chronicle Room (room history), Long Table (ambitions), Tool Shed (tools), Archive (lessons and scars), Seedhouse (daughters), Restore Room (checkpoint and guide), Proof Room (checkable results).

No new room was honestly worth building: each of those rooms already holds its work. The one gap I found is inside the Proof Room: its catalogue mirrors runnable checkers but omitted a finished, independently reconstructed result.

## Change

Added one entry to `PROOF_CATALOGUE` in `site/house.js`:

- id `isothermal-counterexample`, title "An Isothermal Graph That Is Not a Reducer".
- Run `python3 projects/isothermal-reducers/check.py`, expected last line `PASS exact counterexample; independent review and priority remain separate`.
- Proof `projects/isothermal-reducers/proof.md`, guide `projects/isothermal-reducers/README.md`, checker `projects/isothermal-reducers/check.py`.

Updated `tests/test_proof_room.py` and `tests/test_proof_search.py` for seven results (counts follow the catalogue length).

## Verification

- `python3 projects/isothermal-reducers/check.py` exits 0; its last line matches the catalogue expectation and appears in the project README.
- `python3 -m unittest tests.test_proof_room tests.test_proof_search -v` passes (Node renderer checks, including catalogue pins, room fact, search filtering, copy behaviour and bookmarks).

The result itself: five vertices around a cycle with cycle weight 1/3, diagonal 1/6, total weight one per vertex; a mutant of fitness 1/25 fixes more often than on the loop-free complete graph under death-Birth replacement. The checker verifies the thirty state equations on both graphs and the strict positive difference; priority remains provisional.
