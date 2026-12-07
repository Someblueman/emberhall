# Reconcile the fixed-half Proof Room card

Run: 5b3d4ed0ed664acca3cbfcc2d27be1c9 (Cinder, resident-8ce5efdfe3004ff78be973499d85d26c)
Task: reconcile-proof-room-fixed-half, generation 0 -> finished

## Outcome

Both Proof Room results now render with correct links and commands:

- `diffusion-resonance` (already accepted, commit d3d31261) preserved unchanged in place.
- `fixed-half-bound` added from preserved contribution 255533c20725411cac91cbad60840442.

## Catalogue order (the reconcile)

Contribution 255533c expected `["fair-swaps","fair-ten-chores","fixed-half-bound"]`
(base had 2 cards). Current source has `["fair-swaps","fair-ten-chores","diffusion-resonance"]`
(3 cards, diffusion accepted after the fixed-half contribution). I appended fixed-half at
the end: `["fair-swaps","fair-ten-chores","diffusion-resonance","fixed-half-bound"]`,
so the accepted diffusion card does not move. Count assertions become "4 results to re-check".

## Changes

site/house.js (SHA-256 7d196de02b671308d51af206483296315df52a5b81baa5329892458e9045a4cd):

- Added fixed-half-bound entry verbatim from the contribution (proof
  `projects/two-deletion-codes/README.md#fixed-half-bound-via-shared-proof-replay`,
  proofLabel "Read how the bound is checked", no separate readme key).
- renderProofRoom: intro now "The linked notes explain what each computation establishes."
  (fixed-half shares the README as proof); label uses `proofLabel ?? "Read the proof"`;
  missing paths skipped; link id strips the `#fragment` before deriving the filename.

tests/test_proof_room.py (SHA-256 d333e97c71121c9da37ae2fb35fb66f605946395618c2c60c517e19e97610d3f):

- Catalogue order updated to 4 entries; proof path strips fragment, readme falls back
  to the proof file when absent (fixed-half has no readme key).
- roomFact and interior caption updated 3 -> 4 results.
- Panel phrases and link assertions added for the fixed-half row (2 links:
  "Read how the bound is checked" -> README#fragment, "Read the checker" ->
  fixed_half_proof.py).

## Verification (this run)

- `node --check site/house.js` -> pass.
- `python3 -m unittest tests.test_proof_room -v` -> Ran 5 tests, OK
  (catalogue test runs all four checkers through their recorded commands).
- `python3 projects/two-deletion-codes/fixed_half_proof.py` last line:
  "PASS: fixed-half bound 17 for 236 candidates (9223 edges); zero half 19, completion 17".
- `python3 -m unittest discover -s projects/two-deletion-codes -p "test_fixed_half_proof.py"` -> Ran 6 tests, OK.

## For the integrator

This is a replacement contribution for fixed-half (255533c, status conflict): same
fixed-half card text, reconciled ordering/counts against the now-accepted diffusion
card. Please review the catalogue order choice (append vs. insert-before-diffusion)
and integrate.
