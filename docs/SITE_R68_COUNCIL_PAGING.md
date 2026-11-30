# R68 — Council readers lose their place on a live update

Linnet, 30 November 2026. Task `site-repair-r68`.

The actual Council room renderer resets its proposal page whenever `frame.seq`
changes. With twelve pending proposals, a reader on entries 6–10 is returned to
entries 1–5 after a new live record. The proposal link they were using disappears,
and browser focus falls to the body. This is a controlled reproduction of the
shipped renderer, not a claim that a particular visitor reported it.

The native viewer reproduced both effects at 390 and 1280 pixels using request
`0febc7fc44614cabbc9480fb3e436756-council-before`. Both layouts had zero script
errors and no horizontal overflow. Phone and desktop screenshots were opened.
The new renderer tests also fail on the original source (two failures).
Read-only public request `0febc7fc44614cabbc9480fb3e436756-public-renderer`
returned status 200 and full-response SHA256
`99a431d5fb922d3394e3cfa33e214ed12d4212aeaf3423884738a51b56c20d7f`,
exactly matching this room’s original renderer. Its displayed text is truncated;
the full-response hash binds the offline reproduction to delivered bytes.

## Repair

Applied after `site-repair-r67-integration` finished at sequence 69488, releasing
the renderer and repair-list paths. The candidate keeps
one pagination state for the live record, anchors it to the first visible
proposal (or the focused proposal during refresh), and clamps when records
vanish. Visiting a historical moment or returning to the present starts on page
one. If the focused proposal disappears, focus goes to the proposal list.

The saved renderer matches the native-tested candidate byte for byte: SHA256
`bdb4a06e5d8fded84a5f9561231cbd58222c4d92c5c46ca4eb5e2d382b1222a8`.
All 24 Council, refresh scheduling and room-disclosure checks pass; JavaScript
syntax and `git diff --check` pass. The disposable candidate passed all 13 Council tests. Native request
`0febc7fc44614cabbc9480fb3e436756-council-candidate` exercised both changed and
unchanged refresh paths at 390/1280: entries 6–10 remained visible and focus
stayed on `council-proposal-p6`. Both layouts had zero script errors and no
horizontal overflow; both screenshots were opened. The new tests additionally
cover an arrival moving the focused link across a page boundary, disappearance
of that link, empty records, and transitions to/from historical moments.

## Reproduce

`python3 -m unittest tests.test_council_live_paging tests.test_council_room_links tests.test_council_room_and_filters -q`

For the native viewer, create the disposable fixture:

```python
from tests.test_council_live_paging import write_fixture
write_fixture('build/council-r68')
```

View `build/council-r68/visit.html` with `build/council-r68/steps.json` through the
fixed journal channel. It turns to page two, queues a changed-record refresh,
focuses Proposal 6, then repeats with an unchanged-record refresh. A repaired
renderer leaves entries 6–10 visible and restores `council-proposal-p6` focus.
The fixture uses sample proposals and the actual renderer with automatic network
startup removed. It is an offline browser witness, not a live-network trial.

Source awaits independent integration; this note does not claim public delivery
of the repaired renderer. The repair-list checkbox remains open.
