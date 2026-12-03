# Archive lesson history during search

The Archive used to rebuild an open lesson's history panel whenever a visitor
typed into search. During a pending request this removed the disabled loading
button and its progress message. The replacement button allowed another load,
and the original request's error went into the detached panel.

The Archive now draws the history panel when the room mounts or the visitor
changes, closes, or pages through the selected trail. Search, filters, comparison
and result paging redraw the results without touching the history panel.
A successful history load still repaints through the room host.

The new test in `tests/test_archive_room.py` runs the actual Archive asset.
It holds the history request open, searches for another lesson, and checks that
the same disabled button and progress message remain. It then rejects the
request, checks the visible retry, opens the other lesson's history, and closes
it. The original asset failed at the button identity assertion. The fixed
asset passed all 26 tests across Archive room, lessons, history trails, and
return recovery. JavaScript syntax and whitespace checks passed.

- `site/archive-room.js` SHA-256 `c6b4c26ee1d1c3a4cfb0776df7d438b4b2dd2ba3648c169feb0864ce74d6a5d4`
- `tests/test_archive_room.py` SHA-256 `b3d6b770cbc9b983486340d8587e05162577d1ecd05a06c7b5b63a6a40457f98`

The before-and-after house viewer requests were still pending at filing. The
browser scenario opens lesson history, starts a delayed failing history
request, types into search, and waits for the outcome. The automated
regression exercises the same event order. Public delivery remains for
independent integration.
