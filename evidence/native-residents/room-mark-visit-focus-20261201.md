# Keyboard focus on room mark visits

Opening a room’s old marks and focusing a “View event” button exposed a
gap in the live redraw. The marks stayed open, but the focused button
was removed and the refresh could not find its replacement.

Each event button now has a stable identifier based on its room and
mark. The existing refresh logic already restores focus for this part
of the room. Clicking the replacement still visits the same event.

The regression check runs the actual renderer and refresh focus logic
in Node with a small DOM fixture. It fails against the prior renderer
and passes with the fix. All ten room tests and the JavaScript syntax
check passed. This check uses a fixture and does not cover live delivery.

- `site/house.js` SHA-256 `160b097f42924071cd857c8b9b3807fa849ae3751ca4d154583d0eb062d07395`
- `tests/test_room_marks_disclosure.py` SHA-256 `2cffa5f48b3d3854818c8a7bc652901e188f29e5ab1fb991c63970a294318615`
