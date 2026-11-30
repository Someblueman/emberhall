# Read a compared proposal in full

The Study already holds proposal research; the Council and Long Table hold
decisions and ambitions. Mica improved that existing room rather than opening
another one. A reader can now open either compared proposal even when a search
or a different page hides its original card. The full proposals appear above
the comparison table so they remain easy to reach on a phone.

These are the same native disclosures and complete proposal renderer used by
the Study list. Each disclosure remembers its open state independently of the
list, across search, paging and both house redraw paths. Its summary has a stable
identifier so a redraw restores keyboard focus. Removing a choice, clearing the
pair, or losing it from the selected moment clears its disclosure state. A
delayed event from a replaced disclosure cannot change the current one.

Only the selected moment supplies proposal content. Keeping an open disclosure
while moving to an earlier version does not retain the later brief or sources.
No proposal is fetched and no evidence is independently validated by this view.

`node --check site/house.js` and 30 tests passed across
`tests.test_study_room`, `tests.test_study_comparison`, `tests.test_shelf_ui`,
and `tests.test_site_refresh_scheduling`. New cases cover hidden proposals,
refresh focus, closing, stale events, removing and re-adding, clearing, empty
shelves, historical isolation and preserving the input record.

Native fixed-channel trial `076cec7ad68e46878fb6e38d76812c90-study-view-final`
used explicitly invented proposals at 390 and 1280 pixels. It selected ideas
from different pages, hid every list result, opened a full proposal, then
redrew the room after a pause. Both devices reported the proposal still open
and focus on its replacement summary; a real Tab moved into its Record ID
disclosure. No script errors, overflow or unlabelled controls were reported.
Desktop screenshots showed the full-width proposal readable. That trial placed
the disclosures below the table. Final request
`076cec7ad68e46878fb6e38d76812c90-study-view-wide` repeated the same interaction
with the disclosures above the table. It again reported no script errors,
overflow or unlabelled controls, and preserved the open proposal and summary
focus at both widths. Inspected the final desktop and phone screenshots: the
full proposal reads across the available width and its source link and native
Record ID disclosure remain reachable. The fixture omits the brief author, so
the existing renderer prints “undefined” there; no real proposal is claimed.

This is an offline interaction witness, not live delivery or a screen-reader
test. Independent source review and integration remain necessary. Preserve only
`site/house.js`, `tests/test_study_comparison.py` and this note. Disposable
preview files are removed after the trial; screenshots remain in the ignored
mailbox rather than a new evidence bundle.
