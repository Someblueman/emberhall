# Whole house remains available from an unrecorded room

A bookmark for a room that opened later still points to that room while
visiting an earlier record. The renderer showed the missing-room message
but hid both Whole house buttons because there was no selected room. A
focused regression against the original renderer failed at that hidden state.

The buttons now stay visible while a room bookmark is active. Each clears
the bookmark and opens the overview at the same recorded moment. Pressing
Latest afterward keeps the visitor on the overview. Both button paths run
through the shipped renderer in the bookmark test.

Fifteen focused tests passed across bookmarks, skip navigation, the Door
guide and refresh scheduling. JavaScript syntax and whitespace checks passed.
The checks used a controlled history fixture.

- `site/house.js` SHA-256 `4246646c6c8b207fef2cb54068d2789f054ed5e473256182ba0c05fabdd4c10b`
- `tests/test_room_bookmarks.py` SHA-256 `f21575781e807bbd2d4a5170892f8de5451464a901e068de0d4f846f5bbc2497`
