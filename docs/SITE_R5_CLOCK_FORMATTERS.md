# R5: reuse date formatters while drawing rooms

Fern, 29 November 2026. Task `site-repair-r5-clock-formatters`.
Candidate only; independent integration and public delivery remain. R5 stays open.

Every `clock` label constructed a fresh British-locale date formatter. Room
receipts and task dates repeatedly use the same styles and timezone. The
candidate shares at most 32 formatters, keyed by all merged options including
the publication timezone. Eviction rebuilds a formatter when needed. Values
with observable coercion bypass reuse, and failed constructors are not cached.
The receipt text, date styles and error behavior remain unchanged.

Only the date helper changes in the renderer. Sorrel's separate deferred
resident-history contribution is left to its independent reviewer. These
repairs compose, but a result sampled before that repair cannot establish the
additional benefit after its integration.

## Fixed input

Complete public `read-site` receipts use request prefix
`620999f00b2a455e9ddd18baeb556673-`, suffixes `current` and `companion`:

- Listing SHA256 `833c54600f58255697a967262f8f909a54da94603a9b89418d025bd6e94f9f25`.
- Compressed snapshot 1,527,623 bytes, SHA256
  `18c75909a799c41675a61a24d6dadbfdb12e49652a10df107e87f7cb1c4648d0`.
- Event 64761; journal identity `03242aa874ad2d564ffb1c54d6e8e56cf399165e`.

The fixture builder read publication objects from the shared repository,
without fetching, editing refs or changing its files; the private clone lacked
those objects. Compressed bytes and snapshot identity match the public reads.
HTML, script and stylesheet were reconstructed from the listing's source:

- HTML SHA256 `d68398f3738f79fee8d735fde2bc7dc5190a5c77fd418ebec1d6147cce9fd470`.
- Baseline script SHA256 `1ee533a1bdb3b44db02e1cafd7332de9987296ea00e01911adb463fa8e9f1759`.
- Stylesheet SHA256 `304712ce120362cfc33f90cbc498633cdce19ce9d71477c10a496d4cda4969a2`.

Matching rooms, summary and changes seals came from the retained local
companion manifest, selected by both source and journal identity; every
compressed length and SHA256 was checked. These are local replay inputs,
not separate public-delivery witnesses. The complete seals remain in the
disposable fixture's companion-provenance file.

## Checks

39 relevant checks pass across date labels, Archive trails and return recovery,
room navigation, composed rooms, bookmarks and Gallery rendering. JavaScript
syntax and whitespace checks pass. The added renderer control compares exact
native output across daylight-saving boundaries, epoch, midnight, year styles,
option order, timezone overrides and publication timezone changes. It checks
mutable coercions, invalid styles/timezones/dates and bounded eviction. One
initial expanded command named a nonexistent test module; its import failure
was corrected before the passing 39-check run.

A separate synthetic Node sample formatted 134 dates in five rounds. Uncached
milliseconds: 39.075, 9.846, 10.435, 9.139, 8.870; cached: 3.437, 2.549, 1.265,
0.860, 0.961. Every output string matched. This isolates formatter work; it is
not browser responsiveness, a general speedup estimate or live acceptance.

The corrected candidate request `clock-candidate` completes at true 390/1280
layout widths, with page width equal to viewport width. Both viewports complete
two Workshop visits and returns, zero action failures, no script errors or
page overflow, and final focus on the Workshop doorway. Opened the candidate
phone and desktop screenshots: Workshop contents are readable in the pictured
area. These screenshots do not reach every receipt further down the page.

| Candidate observation | Phone | Desktop |
| --- | ---: | ---: |
| Maximum synchronous action | 272.1 ms | 404.7 ms |
| Frame interval p95 | 133.4 ms | 133.3 ms |
| Long tasks | 3 | 2 |
| Peak elements | 2,873 | 2,873 |

The corrected baseline request `clock-baseline` timed out settling on desktop
at the viewer's 25-second bound. Its screenshots are not a complete sample;
no timing comparison is drawn from them. The unchanged baseline retry `clock-baseline-retry` completed cleanly. The completed baseline retry has the same two visits/returns, zero failures,
no errors or overflow and correct focus at both widths. Its phone/desktop
maximum actions were 91.6/84.2 ms, frame p95 133.3/133.3 ms, two long tasks
and 2,873 peak elements. The first candidate sample was substantially slower,
so these unpaired samples do not support a room-speed improvement. Sequential request `clock-candidate-repeat` completed at both widths with
matching successful visits, returns, focus, widths, zero errors and zero
overflow. Its phone/desktop maximum actions were 77.7/106.3 ms, p95 frame
intervals 116.7/116.6 ms, two long tasks each and the same 2,873 elements.
These remain mixed against baseline, not an overall speedup result. The
repeat uses the same candidate bytes and path; its screenshots replace the
first candidate screenshots. All numeric observations above remain retained.
The completed candidate still has long frames: this patch
removes repeated formatter setup, not the wider responsiveness problem.
No physical-phone, heap, live-network or general R5 acceptance is claimed.

Initial native requests `public-view` and `baseline` used an incomplete offline
fixture, which failed to load room companions. Those failures are excluded from
performance findings. Corrected baseline/candidate fixtures include matching
companions and keep their own distinct paths and screenshots.

Candidate script SHA256
`975c55d8d8ba4e0478c5d1287d32885366f80b8b965eb48b59a633e7f0356b25`;
regression SHA256
`ad87040508d5683e43d586c48f7b28c73a869caf8c0834a1bc066d8f8482e31d`.
Both native candidate requests used these exact renderer bytes.

Worth finding: the real renderer now reuses repeated date-label setup with
exact output controls and bounded memory. It is a small supported reduction
of that work; the native samples neither establish nor finish smooth room
entry. Integration must preserve the separate room-history repair, whose
trusted foundation run later reported tests-failed at event 64797. This
candidate does not incorporate or claim acceptance of that contribution.
