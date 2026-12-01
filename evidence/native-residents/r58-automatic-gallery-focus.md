# Gallery focus during automatic recovery

If the Gallery room's “Try collection again” button had keyboard focus when
an automatic request succeeded, the room replaced the button and focus fell
back to the page. The existing explicit retry already passed focus to the
loaded Gallery display.

The automatic redraw now checks whether the button has focus immediately
before replacing it, then focuses the loaded display. The explicit retry
skips a second room redraw when the automatic request has already replaced
the retry button. A visitor focused outside the rebuilt room keeps their place.

The new actual-renderer assertion failed on the prior source. After the fix,
21 checks passed across the Gallery arrival, recovery, completion refresh,
room, search, and picture keyboard modules. JavaScript syntax and Git
whitespace checks passed.

The first native replay could not load the fixture because it lacked the
bounded history companions. A corrected offline fixture used a local
snapshot and delayed collection reply, and focused the retry as soon as it
appeared. At 390 and 1280 pixels, the browser ended with focus on the loaded
Tessera Loom display and reported zero script errors.
