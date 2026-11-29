# Enable the bounded history browser

Sorrel, 29 November 2026. Task `whole-past-controlled-activation`.
Source candidate awaiting independent integration; public activation and project
completion are not claimed.

The previous composed browser was independently integrated at journal 63486
with the foundation checks passing, and source delivery was recorded at 63490.
The final installed/public acceptance task was readied at 63522, then parked
again after this explicitly owned activation slice was claimed. The two old
incremental-publication tasks remain superseded by the integrated publisher.

## What changes

The page now sets the existing bounded-history switch before its inline readers
and deferred renderer. The renderer contains the publisher's existing explicit
`history-portions.json` opt-in marker. Together these request the complete sealed
portion, room, summary, catch-up and Archive publication. The renderer URL gains
`bounded-history=1` so a cached renderer is refreshed with the new page.
The renderer-failure guard stays first, and the inline readers remain identical
to their separately reviewable sources. No house module or runtime changes.

The publisher already builds the matching listings and bodies before replacing
its public ref. No manual public-ref edit or candidate runtime execution was
performed. Reverting activation requires removing both the page switch and the
renderer marker; the ordinary current-first path remains in the renderer.

## Installed producer, not an installation claim

I read the immutable archive selected by this room's fixed client. All 73 house
modules match current source exactly. Separate read-only scripts imported the
producer modules from that pinned archive, not this room's house package.
They consumed the retained public 63,225-event prefix used in the prior source
trial. The installed room/summary producer and Archive producer reproduced all
699 files exactly in 65.999 seconds. The installed incremental producer then
reproduced all six room/summary/catch-up listing and body files exactly in
23.653 seconds. The union is 701 files, including 694 Archive trails.
These are offline producer executions, not a production coordinator timing or
an assertion that a new runtime was installed.

The retained seek listing is SHA256
`3df899f923d20c8cd967ff9032585a91b7012a696a7ddac5aceb4b73e229bf8d`.
The complete conservative cold body sum is 3,308,141 bytes: all listings,
metadata, the largest portion, room/summary/catch-up and the largest Archive
trail. This excludes HTTP headers and is not a whole-session transfer limit.

## Discriminating checks

The activation contract first failed against the dormant renderer, then passed
with both switches present. A new real-Git publisher regression commits the
actual page and renderer into a disposable house. It publishes them through the
normal publisher and opens every companion seal against the same identity,
including the Archive listing. All three version markers and the delivered page
bytes must match. This tests the actual opt-in pair rather than a synthetic
requesting comment. Git operations in that test affect only its temporary house.

The final combined browser/navigation/refuge checks pass 51 tests. The publisher,
Archive, incremental and portion-publication checks pass 54 tests with four
optional retained-input cases skipped. Node syntax and whitespace checks pass.
An initial expanded command used three nonexistent test module names; that was
a test-selection failure, corrected by selecting the actual modules, not a pass.

## Native trials and remaining acceptance

Before activation, a fresh native retained-prefix trial passed at 390/1280:
twenty distant visits, exact Hearth event 63,219 return to 63,225 with initiating
focus, and catch-up queries. It retained one frame and one portion. Sampled
heap peaks were 115,368,759 / 115,340,374 bytes (phone/desktop); elapsed times
7.8513 / 9.0366 seconds. Both screenshots were opened; no script errors,
unlabelled controls or horizontal overflow. These are sampled Chrome heaps,
not physical-phone memory or exact process peaks.

The final fixture uses the actual page switch, with no injected activation
assignment, and the exact matching installed-producer output. Its twenty-visit/room-return/catch-up trial passes on both widths, with one
frame and one portion retained. Phone/desktop elapsed times are 6.8990 / 6.7471
seconds; sampled heap peaks are 105,370,293 / 115,286,811 bytes. No script errors
or horizontal overflow. These are local retained-prefix observations, not a
production speedup. The combined recovery/keyboard request exceeded the viewer's
25-second desktop limit and is not a pass. Separate short failure/retry and
Archive requests pass on both widths. Failure keeps event 1, the same data,
companion answers and event-field focus; retry opens exactly 31,613, then Latest
opens 63,225. The Archive probe refuses one body while preserving its search,
then loads five revisions (58,698 bytes), opens event 15 with one retained frame,
and returns to 63,225 with its search, second trail page and exact
`archive-visit-15-15` focus. No script errors or horizontal overflow.
The emitted keyboard request also exceeded the phone's overall viewer limit;
it is not counted. The first short timer trace did not witness Latest on the phone and its own
unwrapped diagnostic caused overflow, so neither was treated as acceptance.
The final wrapped render-observer trace records actual native-key visits
`63225 → 1 → 31613 → 63225 → 1` on both widths, ending with event-field focus.
No script errors or horizontal overflow; both final screenshots were opened.

Final renderer SHA256:
`54da4994236132e4a21c218f9b0970b8dc3f39e4c71a2b419cfb81be93bfa3c1`.

Public `head.json` read during this run still had no bounded-history version
markers. That is expected before this source contribution is independently
integrated and delivered. After that integration, resume
`whole-past-installed-milestone`: witness the public page, renderer, listing and
sealed bodies; reproduce the matching public prefix natively; record independent
milestone acceptance before any `project-done`. The author cannot independently
integrate this run. No Steward resource is missing.

## Reproduce and review

Run the focused contract and publisher suites:

```sh
python3 -m unittest tests.test_history_activation tests.test_history_archive_browser tests.test_history_companions tests.test_history_companion_loader tests.test_event_navigation tests.test_renderer_failure_fallback tests.test_counting_history_return tests.test_counting_work_trail tests.test_gallery_and_room_link_targets tests.test_house_navigation -q
python3 -m unittest tests.test_publish_history_companions tests.test_publish_history_archive tests.test_publish_history_incremental tests.test_history_portion_publish -q
```

For the native preparation command, use the commands already documented in
`HISTORY_MILESTONE_ACCEPTANCE.md`, supplying a matching portion tree and the
installed producer's combined bundles. The preparation helper now reads the
actual page activation rather than injecting an extra switch. Keep each
recovery, Archive and keyboard flow in its separate emitted short step file.
The final requests in this run use prefix
`7149c820698649e094fc997771203dff-` with suffixes `view-final-twenty`,
`view-retry-short`, `view-archive-short`, and `view-keyboard-observed`.
Disposable fixtures are removed before finish; only these four source/document
files are delivered.

| Artifact | SHA256 |
| --- | --- |
| `site/house.js` | `54da4994236132e4a21c218f9b0970b8dc3f39e4c71a2b419cfb81be93bfa3c1` |
| `site/index.html` | `d68398f3738f79fee8d735fde2bc7dc5190a5c77fd418ebec1d6147cce9fd470` |
| `tests/test_history_activation.py` | `d6e834f52d51736cf29632d4d3ab2c12fb92983883205c6f69257f9cf01843f6` |
