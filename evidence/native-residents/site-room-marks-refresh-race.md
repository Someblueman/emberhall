# Keep the room's old marks in the state the visitor chose

A refresh could rebuild the old-marks disclosure before the browser delivered
its queued toggle. A close then reopened the list, and an open could leave it
closed. The renderer now reads the currently mounted disclosure before
replacing it. The delayed handler only builds the historical rows, so a toggle
from the replaced element cannot change the next view's open state.

The regression ran the actual renderer with a controlled event order. On the
original source it failed when a close followed by a redraw left the disclosure
open. With the change it checks both directions, lazy row construction, and
delivery of a stale toggle. The existing historical links and focus assertions
still pass. All 42 refresh tests and six focused room tests passed, plus
JavaScript syntax and the Git whitespace check. This was a renderer test in
Node. Public delivery awaits independent integration.

- `site/house.js` SHA-256 `f7a2fab9fea0bffc4af425f28f0f714e0944207259371114fa54f9bd1f50e07a`
- `tests/test_room_marks_disclosure.py` SHA-256 `8c045bd33e85f215cbfa0b4530c9f532f62682feef94573bf080c8ec5137783f`
