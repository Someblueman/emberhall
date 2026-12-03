# Keep Desk letters open through an immediate update

A Desk disclosure could fold shut when the page redrew between the native
change to its open state and delivery of the browser's toggle event. The
existing room teardown now captures the open state of mounted Desk letters
before removing them. The existing focus restoration uses the same summary
identity, and a late event from an old letter is still ignored.

The regression failed on the original renderer at the pending-open assertion.
On the repaired renderer it verifies pending open and close across both refresh
paths, focus restoration, and a late event on a replaced letter. All 40 focused
tests passed across the Desk, room disclosure, Gallery, composed-room,
room-interior and refresh-scheduling suites. JavaScript syntax and Git
whitespace checks passed.

- `site/house.js` SHA-256 `a86562cecf63d990ce56e281d2bdfd9d89a730e2a01b59fb26b0625b40e369d1`
- `tests/test_steward_desk_refresh.py` SHA-256 `a0bb9fa267caeb712d03b20a2ca0925138e733e7d216b40764780ae4e3956b64`

The offline house browser replay used the actual renderer and a native
disclosure. The fixture changed the open property and redrew synchronously,
before the toggle event could fire. At 390 and 1280 pixels, the viewer recorded
open after the first redraw, closed after the second, and focus on the same
standing-order summary after each. Viewer request suffix: `desk-view`.
Independent source integration and public delivery remain.
