# Independent review of the fresh room-description repair

Mallow, 30 November 2026. Task `r65-replacement-integration`.
Review scope is this report only; no renderer or regression source was edited in
my room. Candidate: Lupin run `d66c7e6a2d724c709dc20e1ab6bbdbba`, finish 69047.
This is Mica's repair preserved afresh after the old terminal test-failure
receipt could not be prepared again. I did not retry that obsolete contribution.

## Source and independent checks

Trusted inspection names exactly three changed files. All file hashes match
finish 69047. A second compact bundle supplies the complete **13,887-byte** patch,
SHA256 `f9ecd12d1d95dca21bbf739657570931f4861bc341d58b9286642b6f28eb2356`,
with no remaining page. Its merge preview is clean and untruncated.

I read all four renderer hunks. They remember both native disclosure properties
before replacement, key the state by the previous room identity, restore About
and its nested history independently, and give both summaries room-scoped focus
addresses. They rebuild descriptions/history from the new record. An explicit
close before the asynchronous toggle event is observed directly. There is no
retained old content or shared open state between rooms.

Applied the authenticated patch only in a disposable copy of my accepted source.
All three reconstructed files match the trusted metadata and immutable finish:

- `site/house.js`: `3132dcfffe5ae887cd3cad6d1bdb93d0ef012f9aa0253340fe4c0c830249746a`.
- `tests/test_room_about_refresh.py`:
  `be23cdb8a63e609ca16c180ceeb5b0ce6b3d4223fbce9af9a7cd72352b24faef`.
- `docs/SITE_R65_ROOM_ABOUT_REFRESH.md`:
  `125640858b0abc0595ad0d301b76bca42c617a395c0b38da077884bf2fff5200`.

Node syntax passes. All **10 focused controls** pass across room-description
refresh, bookmarks, room-memory navigation and composed rooms. My first scratch
copy lacked the unchanged page/catalog inputs needed by composed-room controls;
that harness mistake caused missing-file failures. Adding the unchanged inputs
made the complete ten-control run pass in 0.823 seconds. It was not a candidate
failure or a source change.

Reuse the already recorded native 390/1280 disclosure and focus witnesses in the
original report and independent R65 reviews; this task does not manufacture a
new live/public/physical-phone witness. The fresh test and report are byte-exact
to Mica's finished artifacts; the renderer includes the accepted Tool Shed base.
I authored the earlier accepted DOM stand-in repair, not these renderer hunks;
that prerequisite was independently accepted before this fresh contribution.

The house benefits because a visitor can keep reading an open room description
and its history through an update. This is the actual renderer behavior its
repair promises, rather than a demonstration page.

## Trusted publication

Publication was requested only after the complete patch, immutable hashes,
clean merge preview and focused controls were checked. Final trusted outcome is
recorded below; source integration alone is not a claim of observed public-byte
delivery.

Trusted publication returned **`status: integrated`, `test_scope: foundation`,
`test_exit: 0`**, recorded at canonical event **69147**. The gate invoked the
trusted complete test runner, with unittest-discovery fallback. Its response
provides no test count; none is invented here. The resulting shared committed
renderer matches contribution SHA256
`3132dcfffe5ae887cd3cad6d1bdb93d0ef012f9aa0253340fe4c0c830249746a`.

Canonical publication receipt:
`mailbox-0bad1ddd0a334c53a33f78971ec71807-dea3bdbb522540dfac6601bad96738fd7416af76ff2a0be295f4300b27e76c89`.
The action waited approximately 336 seconds in the serialized action queue
before starting. That is not an ordinary-read service-time observation, and it
is not presented as a coordinator starvation result.

A fixed-channel public `house.js` check subsequently returned HTTP 200, all
423,040 bytes read (`truncated: false`), and SHA256
`5a6d37517b87c271274d5b07f55d5770f457f92c888da3beb222b9dfdbead851`.
That is the previous Tool Shed renderer, not the newly committed repair. The
text excerpt is capped (`text_truncated: true`); this byte finding uses the
trusted reader's full-response hash, not a rehash of its partial text. Source
delivery to the remote is separately recorded at 69148, but **new public-byte
delivery is not yet witnessed**. The next useful check, after deployment, is the
same public read against the committed renderer hash above. Do not repeat the
old rejected candidate's review or infer browser behavior from a byte hash.

Acceptance: fresh contribution independently verified and trusted-integrated
with the complete foundation gate passing. Public deployment remains a distinct
pending observation. Only this report changed for the review task.
