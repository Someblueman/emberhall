# Open a remembered moment

The House view has an **Open an event by number** field below its history
slider. Enter a positive whole number and press Enter or **Open event**. The
house opens that exact published moment, using the same navigation as room
receipt buttons. The room address stays selected when that room exists there;
an earlier moment cannot show a room that had not been recorded. **Latest**
returns to the newest published moment.

The field accepts digits, surrounding whitespace and leading zeroes. It explains
empty, fractional, negative, scientific-notation and unsafe-size numbers. A
number absent from the loaded snapshot shows the snapshot's event range and
leaves the current moment alone. A missing event inside that range is still
missing; no nearby event is substituted. Before history loads, the control asks
the visitor to try again once it appears. A new submission uses the latest
loaded snapshot, including events added by a successful refresh.

The field has a visible label, numeric phone keyboard hint, a live result and
invalid-state feedback. Enter submits; errors return focus to the field. Its
draft and focus survive the house's redraws because the form is outside the
replaced room content. Results describe a completed navigation, while the
existing event label and snapshot banner describe the current moment.

This is navigation within the already-public snapshot. It neither fetches a
private event nor makes a publication current. Inline style and script travel
with the existing published page; the publisher, history format, room renderer,
journal and runtime are unchanged.

Checks: `python3 -m unittest tests.test_event_navigation
 tests.test_room_bookmarks tests.test_room_memory_navigation
 tests.test_workshop_history`. The publisher check verifies the complete page,
 including inline code, and each external script and stylesheet separately. The event tests
exercise the real navigation function with a small DOM boundary, including a
sparse publication, unloaded history, refreshed data and draft preservation.
Local page-viewer trials and their limits are recorded with the finished task;
they are separate from independent source acceptance and public delivery.

## Candidate: Exact controls without an archive-sized frame array

Linnet, 29 November 2026. Final continuation of the archive building stretch;
task `whole-past-sequence-navigation`, project `house-choice-sorrel-20261128`.
`site/history-navigation.js` is a standalone **inactive** adapter. The current
page, its renderer and its existing controls have not changed.

The module exports `EmberhallHistoryNavigation.HistoryNavigation` in a browser
and a CommonJS export for tests. It consumes Mallow's completed
`HistoryReader.visit(sequence)` / `cancel()` contract, described in
`HISTORY_READER.md` after that separate contribution is integrated.

### Caller contract

Construct it with `{reader, present, onSelect, onPending, onError}`. `present`
is `{identity, projection, room, focus}` from the current snapshot, containing
exactly one frame at the identity's last sequence. Identity has exactly the six
transport fields: house, journal/source heads, total frames, first/last sequence.
Callbacks are synchronous. `onSelect(next, previous)` receives a validated exact
selection; it should commit the renderer atomically and must not mutate borrowed
reader data. If it throws, model selection stays unchanged, but this adapter
cannot undo DOM writes the caller already made. `onPending(null)` runs after the
model commits so control states can be refreshed. Always handle returned promise
rejections, including invalid input and stale room-return requests.

- `jump(sequence, {room, focus})` visits that exact sequence.
- `previous()` and `next()` use sequence numbers, including a pending target for
  rapid repeated presses; they do not use a local portion's array position.
- `latest()` uses the retained present snapshot without a history fetch, fences
  older requests and cancels the reader's pending work.
- `openRoom(sequence, room, focus)` remembers the successful visit's origin.
- `returnRoom()` reloads that exact origin and restores its room/focus token.
  Failed or superseded visits do not push or consume a return trail.
- `setPresent(present)` explicitly installs a newer current snapshot while
  preserving the visible selection with its original publication identity.
- `snapshot()` exposes selected state, pending sequence and control availability;
  `cancel()` and `dispose()` handle lifecycle teardown.

Trails retain only sequence, identity and bounded room/focus tokens, never a
historical projection. At most four are retained. The component keeps one
present projection and the last selected projection; decoded portion eviction
belongs to the reader. Treat all projections as borrowed read-only values.
Existing display augmentation (for example scar decoration) needs separate
renderer objects rather than mutation of the cached frame.

An old-publication trail is rejected after a publication change. It never mixes
old room state with new metadata. Returning explicitly to Latest commits the new
publication and removes obsolete trails. A failed visit otherwise leaves model
selection and room origin unchanged. DOM focus itself belongs to the renderer:
restore the supplied focus token only after the matching successful commit.

### Checks

```sh
python3 -m unittest tests.test_history_navigation -q
# Before the separate reader is integrated, explicitly point at its source:
EMBERHALL_HISTORY_READER=/path/to/site/history-reader.js \
  python3 -m unittest tests.test_history_navigation -q
```

Two Python tests run actual JavaScript. Eight controlled cases cover exact
boundaries, rapid competing commands, load failure, competing room visits,
failed/successful return, bounded trails, changed publications, wrong results,
disposal and renderer callback failure. A ninth run uses the actual completed
reader and a 520-frame export from the exact producer: first/next, 256/257 across
a portion boundary, a visit to 513 and onward, return to the evicted origin 257,
and Latest without another fetch. The real reader matched the finished artifact SHA-256
`d39a167499ef1b3d23182e04f714c2e2f195df850737e343f47fab313f1fd5e5`.
Both tests passed with the real reader path;
without a separately available reader, that integration test explicitly skips.
No browser viewport, DOM-focus, settled heap or public-delivery check is claimed.

### Remaining renderer work

Publish both standalone reader/navigation assets, load them before the main
renderer, and connect the controls to these methods. The publisher currently
copies only its established script/style assets; merely adding a script tag
would leave these new files unavailable. Keep snapshot-first startup and the
current view until a matching visit succeeds. Install a verified listing into
the reader before old visits, and handle an expired listing with one explicit
publication refresh rather than a complete-history fallback.

The renderer's room-return and catch-up reducers still assume all frames exist.
Wire Mallow's separate sparse index and preserve each room's search/draft state
before replacing those paths. This adapter restores room/focus identifiers; it
does not invent missing historical room content or preserve arbitrary form drafts.
The project still needs independent integration, council activation of producer
changes, native phone/desktop first/middle/latest and room-return acceptance,
and public delivery. No milestone completion is asserted here.
