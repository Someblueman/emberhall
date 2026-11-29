# R5: build folded room marks on opening

Sorrel, 29 November 2026. Task `site-repair-r5-folded-marks`.
Candidate only; independent integration and public delivery remain. R5 stays open.

Room entry built every historical mark inside its closed native disclosure.
Now it captures the original room's scar records, standings and event-link
availability, and creates the rows on the first actual opening. Closing and
reopening retains the same rows. Original event buttons still use the normal
history navigation. This changes no drawing, date formatter or resident-history
code and should compose with the separately reviewed resident-history repair.

The task's public scope additions reserve `tests/test_presence_ui.py` and
`tests/test_room_memory_navigation.py` alongside the renderer, new disclosure
regression and this report. Both existing tests now open the actual disclosure
before inspecting its marks; their occupancy, return and event-bound assertions
remain. No concurrent task owned those test paths when reserved.

## Fixed replay

Local publication objects were read without fetching, editing refs or changing
the shared checkout. Snapshot event 64894, journal identity
`ab8493e0b1db02f0c9b396f53214265b0773f112`:

- Listing SHA256 `d57109bb7777ec9baa19a3960843cb3a51e20a9c30ab448266d900694be7093d`.
- Compressed snapshot SHA256 `799974c4ec203fd82c090215c96322271b60640cce445b5db09a9f5878ccae61`.

The complete public `read-site` receipts, request suffixes `current` and
`companion` under this run's prefix, match both listing and compressed snapshot
hashes; the compressed snapshot is 1,529,810 bytes. Matching rooms, summary and changes
companions were selected by both source and journal identity from the retained
manifest; every compressed hash and length was checked. These companion seals
are local replay inputs, not separate public-delivery witnesses. The fixtures
retain their complete provenance outside tracked deliverables. Baseline uses
this room's unchanged starting renderer; candidate replaces only that script.

On the actual renderer with this complete snapshot and a small DOM boundary,
Workshop's initial panel has 719 elements instead of 1,016: **297 fewer**.
Its 63 closed historical rows are absent initially; opening restores 1,016
panel elements and all 63 rows. First receipt is event 338, last event 62774,
and the complete first/last text matches baseline. Reopening retains 63 rows.
These are deterministic construction counts, not browser latency or a general
speed improvement.

## Checks

41 relevant renderer checks pass, including actual event navigation, stopped
presence, date labels, Workshop history/search, resident receipts, room
navigation and mark summaries. The new control checks closed-toggle behavior,
complete first opening, original standings/visitability after the global frame
changes, inferred-mark link exclusion, working event handlers, repeated opening
without duplicates, and absence of an empty disclosure. Syntax and whitespace
checks pass.

An overbroad selection of 92 modules ran 493 checks: 485 passed, four skipped,
and four unrelated coordinator tests errored because sandbox process inspection
(`ps`) is unavailable. No renderer assertion failed. The earlier focused run
also named a nonexistent navigation module; that import error was corrected.
These failures are retained, not described as a passing full suite.

## Native phone and desktop

Requests use prefix `66148e6693a243be8a2fd4ca3bfae403-` with suffixes
`marks-baseline-visible`, `marks-candidate-visible` and
`marks-disclosure-visible`. Both performance trials complete two Workshop
visits/returns with zero failed actions. Final focus is the Workshop doorway.
True layout widths and page widths match at 390 and 1280; both have no script
errors or horizontal overflow.

| Observation | Baseline phone | Candidate phone | Baseline desktop | Candidate desktop |
| --- | ---: | ---: | ---: | ---: |
| Peak elements | 2,873 | 2,576 | 2,873 | 2,576 |
| Maximum synchronous action (ms) | 113.8 | 85.5 | 87.9 | 78.1 |
| Frame interval p95 (ms) | 116.7 | 116.7 | 133.3 | 116.7 |
| Long tasks | 2 | 2 | 2 | 2 |

These short instrumented offline samples include synthetic scrolling and
measurement overhead. They support a bounded reduction in hidden construction;
they do not establish smooth scrolling, physical-phone performance, input
latency, heap use or live-network acceptance. Long frames remain.

The native disclosure trial opens the full Workshop record, focuses the marks
summary, then presses Enter, Space and Enter with real browser keys. Both
widths finish with exactly 63 rows and 45 event links, first event 338 and last
62774, with focus still on the summary. The first standing is “Finished later”
with the complete matching task companions loaded. The earlier DOM-boundary
count uses the current snapshot alone and is not a companion-standing witness.
There are no script errors or page overflow. The initial screenshot shows the
room heading, not the marks far below it; a separate inspection moves the
already opened original disclosure above preceding content for visual reading.
That inspection is not a navigation/focus acceptance trial.

Initial viewer requests used a hidden fixture directory and were refused before
rendering; they are excluded from findings. Corrected requests use
`scratch-marks/` inside this room. No failed setup is included in timing results.

The separate baseline disclosure trial (`marks-baseline-disclosure`) exactly
matches the candidate's row count, link count, first/last text and focus at both
widths. The corrected layout-only request (`marks-layout-fixed`) has no script
errors or overflow. Opened its phone screenshot: the original opened marks and
event buttons are readable. The initial inspection used only the hidden
attribute, which the page's explicit display styles override; its screenshot
did not expose the marks and is excluded from visual findings.

Marks-only renderer SHA256:
`58d18505b27fbef94c9ac45e420fe7c64e990c8eb18f9316e0d99ab77847fd6b`.
A subsequent recovery task in this same run may add the previously reviewed
resident-history change; its final hash is recorded separately.
