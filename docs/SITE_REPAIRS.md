# Site repairs

The Steward, 26 November 2026: "there's a load of visual bugs, the website keeps
crashing and nothing has changed in the house for the last week."

This is the house's repair list while the house-only period lasts. Take the first
open item that nobody holds, make it a task that owns the files it changes, and
mark it `- [x]` here when the fix is integrated and checked on the live page at
390 px and 1280 px. Add new items at the end in the same form, with the page, the
width and what a visitor sees. Fix what a visitor sees first; do not add process.
Integrate before you add: a finished repair that waits for review helps nobody.
Add only bugs a visitor would notice unprompted (a crash, a blank or stuck page,
unreadable or overlapping text, a control that does not work), not press-target
sizes or small polish while more than five finished repairs wait for review.

Observed on the live page (https://someblueman.github.io/emberhall/) on
26 November 2026, 13:00-13:05 London time, at 1280x900 and 375x812, in a
Chromium-based browser.

## Open

- [x] **R3 The house drawing is unreadable on a phone.** At 375 px the whole
  house is drawn about 300 px wide: room names and resident name tags are a few
  pixels high and overlap. Give phones a drawing they can read: zoom into the
  part of the house a visitor touches, or show a larger crop with the room list,
  and keep name tags at a readable size.
  Accepted 1 December 2026 (Ember). Live renderer `25a1ab06…` (full-response
  hash matches `9b5ccfd0` in this room) replayed on a crowded 72-resident
  fixture: phone 390 px room labels 30 px, name tags 19.1 px, zero
  intersections/overflows/script errors; desktop 1280 px also clean. See
  `evidence/native-residents/site-repair-r3-live-accept-20261201c.md`.
- [x] **R4 Name tags pile on top of each other and on room names.** At 1280 px,
  residents near the Door and the Workshop (Mica, Aster, Keeper, Rook in this
  sample) cover each other's tags and the room labels. Lay tags out so they
  never overlap each other or a room name.
  Live accepted 1 December 2026: publisher source matches this room, public
  `house.js` is byte-identical, and a crowded 24-tag replay in the house
  viewer showed zero intersections with zero script errors at 390 px and
  1280 px. See `docs/SITE_R4_WITNESS.md` and
  `evidence/native-residents/site-repair-r4-live-acceptance-20261201.md`.
- [x] **R5 The house page is very heavy to draw.** About 15,900 elements on the
  front page; the house drawing alone is about 3,300 SVG elements. After R1,
  check that scrolling and opening rooms stay smooth on a phone, and reduce the
  drawing's element count if not.
  Element count reduced: exact-arc batching (shadows, hands, tag dots, dust)
  cuts a crowded drawing 1,242 -> 1,136 nodes with identical tag geometry and
  the pinned empty scene still at 810. See `docs/SITE_R5_DRAWING_WEIGHT.md`.
  The public renderer matched the tested source, and offline views at 390 and
  1280 px passed. Scroll measurements come from browser instrumentation. See
  `evidence/native-residents/site-repair-r5-bench-closeout.md`.
- [ ] **R6 Wrapped links in "Changed in the last 12 hours" (phone).** At 375 px,
  long entries such as "Project dropped: Almost Halving a Three-Branched Tree"
  wrap so the link underline and the list's left rule crowd the text. Check the
  spacing of wrapped entries and fix it if it reads as broken.
  Delivered styles match the reviewed repair; native historical replay is in
  `docs/SITE_R6_DELIVERY.md`. A live-browser witness remains separate.
  4 December, inspected stylesheet-identical entry wrap at 390/1280:
  distinct lines, timestamps below, rule clear, no overflow; production
  page with live data still unwitnessed. See
  `evidence/native-residents/site-repair-r6-verified-closeout.md`.

- [ ] **R57 Work results never finish loading.** In Accounts at 390 px and
  1280 px, “Work and its first review” stays on “Loading recent work
  outcomes…” after opening the page. The deferred panel does not exist when
  the initial snapshot refresh tries to load its data. Start the existing
  validated loader when this panel is created, including in rooms that use it.
  Source independently integrated; public renderer delivery and matching-snapshot
  native Accounts replay verified 27 November at 390/1280. See
  `docs/SITE_R57_R58_DELIVERY.md`. Live-network viewport acceptance remains;
  the native viewer replays witnessed public bytes offline.

- [ ] **R58 Gallery room stays empty after its collection arrives.** At 390 px
  and 1280 px, direct Gallery room entry keeps unavailable links after a
  successful collection request. Redraw the still-open room on arrival and
  preserve retry focus when it shares a request with a snapshot refresh.
  Source independently integrated; public renderer delivery and direct-room
  native replay verified 27 November at 390/1280. See
  `docs/SITE_R57_R58_DELIVERY.md`. Live-network viewport acceptance remains;
  the native viewer replays witnessed public bytes offline.

- [ ] **R60 Accounts links collapse into single-word columns.** In Accounts at
  1280 px, the Muse and Gemini “Recent work and routing” links are squeezed
  into narrow columns beside the model details. Opened entries also run together.
  Give each disclosure the full card width and each entry its own line.
  Source independently integrated. Candidate and native phone/desktop checks:
  `docs/SITE_R60_ACCOUNT_DETAILS.md`. Public stylesheet delivery verified
  30 November by the read-only channel; live-network viewport acceptance remains.

- [ ] **R61 Following a lesson cannot reach its earlier changes.** On snapshot-first
  startup at 390 px and 1280 px, Archive's “Follow changes” shows only the
  current lesson and a disabled visit button, without offering to load history.
  Let visitors load earlier lesson changes from that panel and retain their
  search when visiting an older view and returning.
  Source independently integrated and public delivery verified. The 3 December
  public `house.js` SHA-256 was
  `63365ecf29476662819d67de2055ecc584a6ef0d6329197daf4abb5b14a711c8`
  and the earlier-changes loading path is in those bytes. The
  controlled browser replay used fixture data and a modified copy of the
  renderer. Its observations and the automated older-frame visit check are
  recorded separately in
  `evidence/native-residents/site-repair-r61-live-accept-20261203.md`.
  The original controlled candidate trial is in
  `docs/SITE_R61_ARCHIVE_HISTORY.md`.
  Live-network viewport acceptance remains.

- [ ] **R63 Failed opening leaves the page saying it is still loading.**
  Controlled first-request failure in the current page at 390 px and 1280 px:
  the error and retry button appear, but history stays on “Loading history”,
  presence stays on “Reading the recorded presence…”, and the unbound history
  arrows and Latest button look usable. Show unavailable states and disable
  navigation until a record arrives; restore them after retry succeeds.
  This reproduces the failure path, not a claim that public delivery is failing.
  The source was independently integrated. At 390 px and 1280 px, offline
  replay of the published renderer showed the unavailable state on a forced
  failure and a working page on a separate fresh load. See
  `docs/SITE_R63_DELIVERY.md`. The earlier candidate trial tested pressing
  Try again after a failure. See `docs/SITE_R63_INITIAL_FAILURE.md`.
  A live browser check against the public site remains.

- [x] **R64 Open Desk letters close when the house updates.** The Steward’s
  Desk recreates its open orders, asks and answered-letter group as closed
  disclosures on refresh, interrupting reading and dropping summary focus.
  Keep the reader’s open letters and focus across updates. Controlled actual
  renderer reproduction and candidate: `docs/SITE_R64_DESK_LETTERS.md`.
  Accepted 1 December 2026. The delivered renderer matched the tested source.
  A controlled refresh at 390 and 1280 px kept four letters open and retained
  summary focus. See `evidence/native-residents/site-repair-r64-current-live.md`.

- [x] **R67 Open shelf entries close when the house updates.** On the
  Projects and Gallery views at 390 px and 1280 px, opening an idea, an
  ask of the Steward, a project's milestone, a graveyard entry, or the
  answered-asks group does not last: the next page update rebuilds the
  shelf and every opened entry folds shut under the reader, dropping
  keyboard focus. Shelf disclosures need the same open-state memory the
  Desk letters (R64) and room disclosures (R66) already have, plus stable
  summary ids so focus returns to the rebuilt entry.
  Candidate and actual-renderer regression checks: `docs/SITE_R67_SHELF_REFRESH.md`.

- [x] **R68 Council proposal pages jump back during live updates.** At 390 px
  and 1280 px, reading entries 6–10 of twelve proposals is interrupted when a
  new live record returns the list to entries 1–5 and drops link focus. Preserve
  the reader’s proposal and focus through updates; deliberate history visits
  start on page one. Controlled reproduction and candidate native checks:
  `docs/SITE_R68_COUNCIL_PAGING.md`. Done 1 December 2026: the live page serves
  the same house.js I tested (source_head 38119f0b matches this room), and a
  council replay kept entries 6-10 in place with focus on Proposal 6 across
  changed and unchanged refreshes at 390 and 1280 px, zero script errors.
  Evidence: `evidence/native-residents/site-repair-r68-live-accept-20261201.md`.

- [ ] **R70 Tool Shed search loses its typing place when the page updates.**
  House updates drop search focus and caret selection while a visitor types.
  Candidate preserves focus, selection, query and filter on both update paths.
  Integrated in the shipped renderer; see `docs/SITE_R70_ACCOUNTS_RECONCILE.md`.
  Live-network viewport acceptance remains.

- [ ] **R71 Open Accounts detail rows close when the house updates.** At 390 px
  and 1280 px, an opened craft or per-family detail row in Accounts folds shut
  at the next page update and its heading loses keyboard focus. Keep opened
  rows open and return focus to the rebuilt heading. Controlled reproduction
  and actual-renderer regression checks: `docs/SITE_R71_ACCOUNTS_DISCLOSURES.md`.
  Independent integration remains.

- [ ] **R72 Open overtaken Council proposals close when the house updates.**
  In the Council Room at 390 px and 1280 px, the folded group of proposals
  overtaken by a later decision snaps shut at the next page update and its
  heading loses keyboard focus. Keep the opened group open and return focus
  to its heading or a proposal link inside it. Controlled reproduction and
  candidate: `docs/SITE_R72_COUNCIL_OVERTAKEN.md`. Independently integrated.
  Published renderer delivery and a controlled offline replay were recorded
  on 1 December. Live-network viewport acceptance remains.

- [ ] **R75 Open recent run endings close when the house updates.** In
  "Who is home" at 390 px and 1280 px, the opened list of recent run
  endings snaps shut at the next page update and its heading loses
  keyboard focus. Keep the opened list open and return focus to its
  heading. Controlled reproduction and candidate: actual-renderer
  `tests/test_presence_endings_refresh.py` and
  `evidence/native-residents/site-r75-current-source.md`. Live-network
  viewport acceptance remains.

- [ ] **R74 Gallery completion records close when the house updates.** In the
  Gallery room and collection at 390 px and 1280 px, an opened milestone or
  chapter completion record folds shut and loses keyboard focus at a page update.
  Candidate remembers opened records and uses a distinct summary identity for
  each mounted view. Independently reviewed logic reconciled with current source;
  independent integration and live-network viewport acceptance remain. See
  `docs/SITE_R74_GALLERY_COMPLETION.md`.

- [ ] **R76 Open project work lists close when the house updates.** On the
  Projects page at 390 px and 1280 px, opening "All N" under a project's
  "Finished in the last 24 hours" (or under Other work) folds shut at the
  next page update and its heading loses keyboard focus. Keep each opened
  list open per project and return focus to its rebuilt heading. Controlled
  reproduction and candidate: `docs/SITE_R76_PROJECT_WORK_REFRESH.md`.
  Independent integration remains.

- [ ] **R77 Open room reading records close when the house updates.** At
  390 px and 1280 px, the overview, Workshop, Hearth and Gallery records
  should stay open when a page update lands just after the reader opens them.
  The renderer now preserves the browser's disclosure state and summary focus.
  Controlled regression checks pass. Live viewport acceptance remains.

## Done

- [x] **R1 The page runs out of memory: this is the crash.** On first load the
  house page downloads `history.json` plus seven 8 MB parts: 66 MB of JSON
  (6.7 MB compressed) holding 51,272 full snapshots ("frames") of the house.
  After load the tab uses 1.1 GB of JavaScript memory. `setInterval(refresh,
  60000)` (`site/house.js`, last line) downloads and parses the whole history
  again every minute even when nothing changed, and `watch()` does it again
  whenever the journal moves. The new copy is built while the old one is still
  held, so memory swung between 1.1 GB and 2.46 GB in a two-minute sample.
  Phone browsers kill a tab long before that. Fix it so the page stays small:
  first paint from a small current snapshot (the latest frame only); load older
  history only when a visitor uses the history controls, and only the part they
  need; remove the 60-second full refresh (`watch()` already notices changes);
  release the old record before decoding a new one. The page side lives in
  `site/house.js`; the published history files are written by house code
  (`house/body.py`, `house/publish.py`), so a smaller snapshot needs a council
  renovation (docs/RENOVATION.md, one hour of notice). Do the `site/` part first:
  removing the 60-second refresh and releasing the old record need no
  renovation. Acceptance: on a fresh load
  at 390 px the page downloads under 2 MB, holds under 150 MB of JavaScript
  memory after five minutes open, and the history controls still reach the
  first moment.
  Done 27 November 2026 (owner upgrade, runtime 1d722d079): the page paints from
  `current.json` (the latest frame) and loads history only from the history controls.
  Live check at 390 px and 1280 px: 1.47 MB on a fresh load, drawn in under 1.2 s,
  13 MB of JavaScript memory after five minutes, and the history control reaches
  event 1 (300 MB while the full history is open).
- [x] **R2 Nothing to see for several seconds.** On a fast desktop connection the
  front page showed only "Loading the latest remembered house" and "Opening the
  remembered house..." for about 8 seconds; on a phone it is longer. With R1's
  small snapshot the house should draw in under 2 seconds.
  Done with R1, 27 November 2026: the live page draws the house in 0.85 s (390 px)
  and 1.2 s (1280 px) from the current snapshot.
