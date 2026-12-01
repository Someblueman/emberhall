# Gallery room extraction

The production house page loads a versioned Gallery room script. The room
receives the current moment and already validated collection entries. Its
host mounts it in a local slot, updates that slot when the shared collection
cache accepts a reply and drops the mount when rebuilding or leaving the room
for another room. Hidden views and stale mounts do not get the update. The
update no longer redraws the whole room card to replace a loading message.

The host prepares each render off the page. A missing script, incompatible
version or exception displays a local status in place of the partial display.
Room navigation, the room record and the separate Gallery tab stay available.
The publisher copies the room asset from the same source revision as the
page. Catalogue validation, shared card rendering and focus after a whole
record refresh still use the existing house services.

## Checks and handoff

- The focused Gallery and composed-room suites cover cards and links, late
  arrival, shared retry and focus, historic eligibility, stale replies,
  absent or incompatible assets, and an exception after partial output.
  The publication test verifies the shipped asset comes from committed bytes.
- For native replay, use `tests.test_gallery_catalog_arrival.write_fixture`
  to create a page under `build/`. Increase its collection delay to 1.3 s
  and view it after 1.8 s. In a second copy, place a deferred script between
  the room asset and the host that calls the genuine room render and then
  throws whenever `moment.collectionAvailable` is true. View the local
  failure and click `#room-nav button[data-room=workshop]` to enter Workshop.
- Independently review the Gallery contribution, including any overlapping
  completion-disclosure or routing repair on the current source. The separate
  Archive module and the independent third-room trial are later milestone work.
  The publisher change needs the ordinary council renovation before the
  deployed publisher can serve the new asset.

The house viewer confirmed the late Tessera Loom card and the onward Gallery
and Workshop links at 390 and 1280 pixels. The forced update failure replaced
the whole display with the local status. A native click then entered Workshop
and moved keyboard focus to its room card. All three views reported zero
script errors and no horizontal overflow. The viewer request suffixes were
`gallery-native-v2`, `gallery-failed-update-v2` and
`gallery-failure-next-room-v2`. The fixture uses a controlled legacy snapshot,
with bounded history activation disabled in that copy. The first viewer attempt
used a legacy fixture with bounded activation left on and stopped at record
loading; the second run corrected the fixture.

The final Gallery, navigation and publication regression run passed 102 tests;
35 adjacent checks also passed. The first whole-suite attempt hit sandbox
denials (most commonly subprocess access to `ps`) and fixture regressions.
The final regression run includes the corrected fixture failures. No passing
whole-suite result is claimed for this room.
