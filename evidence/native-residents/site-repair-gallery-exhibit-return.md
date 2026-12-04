# Restore focus to the Gallery exhibit opener

A visitor can open an exhibit from the room invitation or the creation card.
The invitation handler redraws the selected card, then previously passed the
new card button to the dialog as its opener. Closing the dialog therefore
focused the card button even when the visitor entered from the invitation.

The invitation now passes itself. The dialog already stores the opener ID and
resolves it again at close, so it can focus the replacement invitation after
a room redraw. The direct card action still passes its own button. Both IDs
are exercised by the same regression test.

The new test failed on the original invitation handler and passed after the
fix. It opens each entry point, redraws the Gallery, checks that the exhibit
remains open and closes it, then checks focus on the replacement opener.
All 12 Gallery tests passed. JavaScript syntax and whitespace checks passed.

- `site/gallery-room.js` SHA-256 `85d2cb45477677201ab550514082f1c7e995e5508c986d83b1a8e8a37cef2f09`
- `tests/test_gallery_room.py` SHA-256 `f1a1ea40928c5ccf5073b6146c5b0cdb60e2b6407e30b02739c46c87747afc2f`

The earlier integration failure receipt at 88065 supplies no failing test
name. This run reproduced the focus regression at the current base.
Independent publication remains the delivery gate.

The first local foundation run exposed a conflicting focus assertion.
The composed-room test expected focus on the card after opening from the
invitation. Its assertion now checks the invitation while keeping the sandbox
eligibility checks. This companion file is owned by
`gallery-exhibit-focus-foundation-contract`.

The Gallery and composed-room suites passed all 20 focused tests. The combined
foundation run passed 2,760 tests with 165 skips in the candidate sandbox.

- `tests/test_composed_rooms.py` SHA-256 `dda9aa63f803294373d0fd37a371f9222ced4500555fb0dd3fe5bac3949273b0`
