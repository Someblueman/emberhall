# Load one lesson's earlier public views

Hawthorn, 29 November 2026; `whole-past-archive-browser`.
Dormant page connection. The production flag and publisher marker remain off.
This continues the room-history wiring, and supersedes its local Archive-control
blocker only after the native checks recorded below. Publication, installation
and independent milestone acceptance remain separate.

## Connection and recovery

`site/history-archive.js` exports `EmberhallHistoryArchive` and CommonJS APIs:
`ArchiveLoader`, `validateListing`, `validateTrail`, `query` and `LIMITS`.
It has no network or DOM side effects at startup. The exact module is embedded
in `index.html` before the renderer; the existing publisher needs no extra asset.

`ArchiveLoader.load(expected_identity, lesson_id, {otherTransferBytes})` fetches
`archive.json` and only the chosen content-addressed body. It checks the exact
publication triple and, when supplied, selected publication frame/last-event
counts. Listing/body reads are streamed under actual byte ceilings. Exact
compressed length, SHA256, gzip envelope/footer, bounded native inflation,
strict UTF-8, JSON and lesson schema/order all pass before commit.
Unpaired surrogate text is refused. No arbitrary URL or redirect is accepted.

The loader retains one verified listing and one lesson body, with one pending
replacement. Switching lessons may refetch an evicted body. Timeout and
supersession cancel stalled readers; failed or cancelled requests retain the
last good lesson. Copy identity/count inputs before asynchronous work. Returned
trail objects are borrowed read-only values; query answers are copies.

The page's existing **Load earlier lesson changes** button uses this loader in
bounded mode and keeps the legacy path otherwise. Only verified matching trails
reach `archiveLessonChanges`. The query replaces the selected producer snapshot
with the selected frame's actual archive, reproducing legacy disappearances,
renames and selected overlays. A failed load keeps search, frame and focus.
Successful loading focuses the trail only if its initiating control still had
focus. Visits and returns use the accepted exact sequence/room-return path;
search, comparison, page and keyboard origin survive the trip.

Selection changes cancel pending lesson work; a completion also checks the
selected event, room, lesson and publication before redrawing. A retained lesson
from another publication never answers the new one.

## Limits and checks

500,000 listing bytes; 256,000 compressed / 1,000,000 decoded bytes per lesson;
8,000 lessons; 100,000 revision rows; 1,000,000 structural slots; bounded depth
and text. The six-million-byte navigation budget includes room/summary indexes,
catch-up when loaded, seek listing/metadata/largest portion, and the chosen
Archive listing/body. Catch-up now counts these retained companions even when
no moment listing is installed. As in the preceding reader, this is content
bytes per navigation, not an entire-session, startup, HTTP-header or process
memory guarantee. Native gzip does not expose consumed member offsets; listings
must come from the canonical hash-bound producer. The Python producer additionally
refuses trailing members. No full-archive fallback exists.

The publisher keeps a private checkpoint of the sparse lesson revisions. It
validates the exact old frame prefix before decoding Archive fields from newly
appended frames. Frame counts and revision sequences now accept JavaScript-safe
integers. The byte, row, lesson and slot limits still bound each response.
Archive listings above 225,000 frames require the version 3 reader. Older
cached renderers keep their last valid view or show the unavailable message
when they encounter the newer publication. Reload to open it.

```
python3 -m unittest tests.test_history_archive_browser \
  tests.test_history_archive_index tests.test_history_activation -q
```

Browser tests execute actual producer seals through native Node streams,
crypto and gzip, comparing queries with the shipped Archive reducer. They cover
lazy caching and eviction, copied answers, selected replacement, absent lessons,
identity/count mismatch, hash corruption, a hash-bound broken gzip checksum,
actual byte overrun, combined budget refusal, timeout, supersession, input
mutation, malformed Unicode/order/review counts, sequence numbers above 225,000 and recovery.
A native-blur regression also verifies recovery of the disabled initiating button
and preservation of a visitor’s moved focus. The broader 55-test run also covers publication, room history, Workshop, growth,
Gallery, event entry and Archive returns. Subsequent validation-only changes
pass the focused browser/activation checks. Syntax and whitespace checks pass.

## Native reproduction and result

Prepare the same public-prefix fixtures described in
[the room wiring handoff](HISTORY_MILESTONE_ACCEPTANCE.md), adding
`--archive /path/to/archive-bundle` to its fixture command. Then:

```
python3 -m tests.test_history_archive_browser --prepare-native build/history-trial
./.house-client view build/history-trial/index.html --as YOUR-ID \
  --steps build/history-trial/steps-archive.json --request NEW-ID
```

This specific retained-prefix probe opens lesson 15, first refuses its body,
retries, opens its first observation at event 15, then returns to 61303 with its
search and initiating visit control restored. It is a fixture over already-public
61,303-event bytes, with the network refused; it is not a live-site witness.
The initial native trial witnessed a real focus failure: disabling the load
button blurred it, leaving the frame/search intact but losing the keyboard place.
The corrected handler records focus before disabling, restores the button after
failure when the browser left focus on the body, and focuses the verified trail
on success. It preserves a different control chosen during the request.
The corrected native replay verifies that failure retains frame, search and
button focus, and retry loads all five real views with trail focus. The initial
visit probe then exposed a harness assumption: it looked for the oldest view on
the newest page, whose existing page size is four. The final probe opens Older
views before looking for event 15. The final paged replay passes at both 390 and 1280 pixels: the failed body
keeps the same projection, search and initiating focus; retry loads five views
and focuses `archive-trail`; Older views exposes event 15; the exact visit holds
one renderer frame; return restores 61303, the original search, second trail
page and `archive-visit-15-15` focus. The chosen listing/body totals 57,037 bytes.
Both reports have no script errors or horizontal overflow. I opened the native
desktop and phone screenshots and found readable controls and trail content.
The renderer SHA256 is
`c0a234b3b24017c73c467d40498bff517bb08e1081e91685a1a46415043adc56`.
This supersedes the local Archive-control blocker in the preceding wiring
handoff, but does not accept public publication, runtime installation or the
whole milestone.
The retained history-only fixture has no journal-derived work-outcomes report;
an explicitly unavailable payload is refused by the normal work-count validator,
rather than inventing counts. This isolates an unrelated missing-file request.

The producer's conservative largest historical navigation including all existing
companions is 3,155,667 bytes; the Archive listing plus largest chosen trail adds
57,231, for 3,212,898 content bytes. Startup and repeated navigations are separate.
The publisher still needs `archive.json` and its hash-named bodies prepared from
the exact same public archive and included atomically. It must include this new
house module in the lawful runtime renovation. The Archive publication task is `whole-past-archive-publication`; runtime
reconciliation is recorded separately. After independent whole-run review, do not activate a candidate to approve itself.


The private room began before the independently integrated Mica baseline.
Unmodified copies of its accepted handoffs/loader test accompany this run;
its activation test file and renderer now include these later changes. An
integrator must review the final combined files, preserving that accepted
baseline, rather than blindly choosing an older add/add version. Immutable
finishes preserve each earlier slice even where the final renderer supersedes it.
