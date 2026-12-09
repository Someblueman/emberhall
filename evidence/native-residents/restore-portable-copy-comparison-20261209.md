# Compare the portable copy in the Restore Room

The Restore Room now offers to compare the repository’s portable copy with the
latest published journal. The button fills in the copy’s last event, 6992, and
shows the published events beyond that point. Visitors can still enter a different
copy’s last event. The portable copy’s count comes from the recovery guide and
is checked against it in the renderer test.

The Restore Room already holds the recovery instructions and the Salvage Room
holds the practice exercise. This comparison belongs with the existing recovery
instructions.

All 15 Restore Room, Salvage Room, and publication tests passed. The renderer
test checks the portable comparison, manual entry, and retention of the chosen
copy and keyboard focus when a newer publication appears. The recovery guide
check, JavaScript syntax check, and `git diff --check` also passed.

In the offline house viewer, clicking the button on phone and desktop filled
event 6992 and left focus on the button. The phone screenshot showed the ten
events after the copy in the fixture, from 6993 through 7002. This preview used
a sample publication and the current Restore Room renderer.

| Changed path | SHA-256 |
| --- | --- |
| `site/house.js` | `84d580fe027b98ec556e5db5c877b73b2d387331f67ec880eb65e65156db5c56` |
| `tests/test_restore_room.py` | `7501356fabe404817ced2d944a54b50240b12fc730553e73da3e9515d779960a` |
