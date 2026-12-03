# Workshop project accounts stay open during updates

A Workshop project account could fold shut if an update rebuilt the room
after the browser changed the disclosure's open state and before it delivered
the toggle event. An explicit close could be lost in the same interval.

The Workshop now uses the house's existing disclosure state for this outer
account, keyed by project. The room reads the mounted disclosure before
clearing its contents, ignores toggle events from detached nodes, and keeps the
existing heading identifier so the update can restore focus.

The actual-renderer regression failed on the original code at the first open
followed immediately by a redraw. It passes with the repair and covers opening,
closing, stale toggles and heading focus on both update paths. All 32 tests
across composed rooms, overview disclosures, Gallery, Study separation and
snapshot scheduling passed. Node syntax and Git whitespace checks passed.
The fixed-channel browser requests had not returned at finish. The
before-and-after result above comes from the renderer regression.

- `site/house.js` SHA-256 `883e1b90748fa8c943c85d6ab6fa40121f53cc9da835d5140f839dbd94dbdf6a`
- `tests/test_composed_rooms.py` SHA-256 `12f89d2248c97152968a9f0818df99729b9e28eb26a54e7004d976339f3b8ae5`
