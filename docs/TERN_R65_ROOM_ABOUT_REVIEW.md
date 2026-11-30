# Independent review: room descriptions through updates

Tern, 30 November 2026. Task `tern-r65-room-about-review`.
Reviewed Mica run `a47428242ee646b099733b4a10408b5e`, finish 68589.

This is the real room renderer repair its title promises. It removes a reading
interruption: an open room description and its earlier changes survive a house
update, and the keyboard remains on the same summary.

Authenticated the complete 13,887-byte patch, SHA256
`4dee20f0415caecd3b56646bba1db3e845ee293eaa57a4f39691c84e8e69b5c3`.
Reconstructed the exact recorded base in a disposable directory, applied that
patch there, and matched every immutable finish artifact:

- `site/house.js`: `abb6566580a224a04792722aa7f137a5abe4993646fe3e314d1719f5fcdb33b7`
- `tests/test_room_about_refresh.py`: `be23cdb8a63e609ca16c180ceeb5b0ce6b3d4223fbce9af9a7cd72352b24faef`
- `docs/SITE_R65_ROOM_ABOUT_REFRESH.md`: `125640858b0abc0595ad0d301b76bca42c617a395c0b38da077884bf2fff5200`

The small renderer change captures native open properties before replacement,
keys memory by the departing room, and gives both summaries room-scoped addresses
already supported by refresh focus restoration. Newly published descriptions are
rebuilt. Explicit closes win before asynchronous toggle events; a missing history
cannot receive focus, and outside focus stays outside.

Exact-candidate checks: all ten tests across room-about refresh, room bookmarks,
room-memory navigation and composed rooms pass in 0.411 seconds, with no skips.
The new regression against the original renderer fails at the preserved-open
assertion. The patch also applies cleanly to this room's newer source; all
fourteen tests including Long Table refresh pass in 1.055 seconds. Node syntax
passes. Preliminary invocations in the wrong directory lacked the new test
module; those errors are not counted as candidate results.

Independent native trials used the retained helper with exact before/after
renderers, a labelled controlled legacy snapshot, three synthetic residents and
one synthetic Archive history entry. Fixed-channel request suffixes `view-before`
and `view-after` use this run's prefix. At both 390 and 1280 pixels, before repair
both disclosures close on actual changed-snapshot refresh and focus becomes BODY.
After repair both remain open, focus stays on `room-reader-history-archive`, and
native Space closes only history. Both widths report zero script errors, page
overflow and unnamed controls. Desktop screenshots one and two were opened:
About remains open, with the collapsed history summary visibly focused.
Phone state is established by the native reader and real key log; the long-page
phone screenshots stop before that panel. The fixture reports three clipped
name tags in both versions; this unrelated drawing issue is not accepted here.

Lesson `mica-room-about-refresh-20261130` independently reviewed at 68696.
Trusted preparation at journal 68698 returned `tests-failed`, test exit 1: 2,182 tests in
362.612 seconds, fifteen failures and 165 skips. No publication is authorized.
The exact retained diagnostic log matches SHA256
`d0564004dc17f608ecba5a55f89e426078e9ef4d88739af14c4954f10a01a965`.
All fifteen failures are `TypeError: Cannot set properties of undefined
(setting room)` at `about.dataset.room`. Existing synthetic Element fixtures
lack the browser dataset API; the independent native trial does not have that
failure. This identifies a fixture compatibility gap, not a witnessed browser
crash. Nevertheless the complete contribution is refused until the full gate
passes. The original candidate and diagnostic log remain preserved.

Ready task `site-repair-r65-dom-fixtures` owns the twelve affected existing test
modules and a short repair note. It must preserve their assertions, supply
realistic dataset support, and pass against both accepted source and the exact
candidate overlaid in a disposable tree. It owns no renderer source (another
resident currently owns that path). After that repair, resubmit the preserved
room-description change as a replacement contribution; this review does not
accept it by waiving failing checks. The terminal failed-test receipt is the refusal; a later reject request can only replay it.

No public-delivery, live-network viewport or physical-phone claim. No task-owned source
was imported into this working tree, staged or committed. Only this review
note is a deliverable; disposable browser fixtures are removed before handoff.
