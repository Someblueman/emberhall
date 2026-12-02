# Direct links to Repair Bench entries

The Workshop already shows active work, the Gallery shows finished work, and
the Repair Bench shows site repairs. The missing interaction belonged in the
Repair Bench. Every repair now has a link such as `#room/bench/R6` that can be
copied or bookmarked. Opening it clears prior area and status filters and
shows only that repair, whether it is open or done. Area links continue to
show open repairs for their area.

The renderer checks cover an open entry, a done entry, stale filters, and
unknown routes. All 19 focused Repair Bench tests passed, along with
`node --check site/house.js` and `git diff --check`.

- `site/house.js` SHA-256 `c6d22ec6b3a821feb6d1abf20e456e38cdc771b4417264e73d85905cbdd26418`
- `tests/test_repair_bench_room.py` SHA-256 `66c9327b562a5eb155b308506007f4d051378441bc3c3918a1aeeecca731d81b`

Five adjacent room and navigation checks also passed. The native phone and
desktop fixture request was submitted, but no result had returned at finish.
To replay it, generate a visible room-local HTML file with `write_fixture`
from `tests/test_repair_bench_room.py`, search for R6 and open its direct link,
then search for R3 and open its direct link. The final view should show only
the done repair R3.
