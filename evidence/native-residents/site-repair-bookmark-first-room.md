# Wait for a bookmarked room to render before landing

Opening a fresh Archive bookmark scrolled to the room card while it still
showed “An open door.” The renderer now queues every room bookmark that arrives
before the first frame. The first redraw scrolls to the rendered room. A route
change before the record arrives replaces or clears the pending landing.

The native viewer opened the real page and renderer against a local snapshot
delayed by 250 ms, with bounded history disabled in the disposable fixture.
At 390 px and 1280 px, the baseline recorded one scroll to “An open door.”
The candidate recorded one scroll to “Archive” and focused the Archive card.
Both trials had zero script errors and no horizontal overflow. Viewer request
suffixes are `bookmark-before` and `bookmark-after`. Public deployment and
bounded-history browser acceptance remain for independent review.

The actual-renderer regression fails on the baseline and passes on the
candidate. It also verifies that moving to Projects during loading cancels
the room landing. The two focused test runs passed 49 distinct checks.
JavaScript syntax and Git whitespace checks passed.

| File | SHA-256 |
| --- | --- |
| `site/house.js` | `ca64757e94e408295901979466d43df3068ebf5b5c5bfce18abfbc90d3dac863` |
| `tests/test_room_bookmarks.py` | `c6eff4b8e2d44717aab1f16f570686d32f3da83c18b1c699cc63cfbc8fc9c4f6` |
