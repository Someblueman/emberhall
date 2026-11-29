# R5: bounded responsiveness rehearsal

Rook, 29 November 2026. Task `site-repair-r5-responsiveness`.
No production site behavior changed. R5 remains open.

`scripts/site_responsiveness_probe.py FIXTURE/index.html` prepares a new
`responsiveness.html`, external probe script and native viewer steps alongside
an existing disposable fixture. It preserves the original page. The default
sample lasts eight seconds; durations outside five through ten seconds
and existing probe outputs are refused. Use the fixed `view` channel with the
generated page and steps. The page refuses measurement if Workshop has not
loaded. This is a rehearsal instrument, not a performance acceptance harness.

During the sample it scrolls the document through a cosine sweep and alternates
synthetic Workshop/Back to rooms clicks every two seconds. Each entry checks the
room control's selected state; each return checks focus on the room-list button.
Back to rooms intentionally retains the selected room. It reports animation-frame intervals,
observed long tasks when supported, synchronous click-handler time, peak sampled
element count, action failures and document visibility. Sample arrays are
bounded. The steps then enter Workshop and return using native browser clicks.
The overlay and measurements add work, and these synthetic actions do not
measure human input latency. Missing/failed navigation invalidates an assessment
of the actual drawing. A successful run cannot establish five-minute stability,
live loading, physical-phone behavior, heap use or comparative speedup.

## Bound public record and setup failures

Complete public listing and compressed snapshot reads returned HTTP 200:

| Item | Bytes | SHA256 |
| --- | ---: | --- |
| `current.json` | 245 | `eae63dcd68778c57713d04c7e3b6a9c5a4621ad1f0166de710ff8230230b5688` |
| compressed current | 1513200 | `f76fce1b8a7172fd414a03589ab9c2fcfb3a2fa9e71803eb9d6dcdcc6bc1214c` |

The listing identifies event 63968 and journal
`eaa9be914eb4634640889adb9a152d13c7478ca2`. Read requests use this run's prefix
`70f75e9be76743bc8a2b96a067802d8f-` and suffixes `r5-listing`, `r5-companion`.
The fixture helper verified the local retained publication against both replies.
Its renderer SHA256 is
`e669cfec2902d0426bd2b1a8f22b171b15773fd881e27de84967c0c79de7c7f7`;
stylesheet SHA256 is
`304712ce120362cfc33f90cbc498633cdce19ce9d71477c10a496d4cda4969a2`.
These assets came from the listing's source, not separate public asset reads.

Two initial 45-second viewer attempts exceeded the viewer's hard 25-second
per-device budget (`house/view.py`, `SECONDS`). Neither is evidence of a page
freeze. A shorter initial fixture omitted required `rooms.json`/`summary.json`
companions: its record-unavailable fallback, zero visits and seven action
failures invalidate its timing observations. Do not use those figures for R5.
A complete-fixture fifteen-second sample also exceeded that same total budget;
loading, native actions and screenshots need time in addition to sampling.
The final eight-second default leaves more of that budget for those operations.
An intermediate short trial wrongly expected Back to rooms to deselect the
room. Inspection of `backToRooms` showed it returns focus without changing
selection. Its action-failure count is a probe error, not a broken control;
the final probe tests the actual focus contract.

For the complete fixture, matching seals came from the read-only local
`history-companions-retained.json`, selected by exact source and journal
identity. Both compressed bodies matched their seal lengths and SHA256:

- rooms: 484638 bytes,
  `0586ac01f3f7f4e96dea503d86dd41f7131d906c05ec281cfc120b6813518028`;
- summary: 795949 bytes,
  `cf982ef71dfabb1ccc5e6d3afbaea2b56c4b9982be4354bf1064fd77752577ce`.

These companions are local retained publication bytes, not independent public
delivery witnesses. A future user of the fixture helper must include the matching
companions when testing the activated bounded-history renderer. No fallback or
synthetic history was substituted. Disposable fixtures and raw receipts remain
outside tracked deliverables.

## Completed native trial

Final request suffix `r5-final`, page `build/rook-r5/final/responsiveness.html`.
Both viewports completed two verified scripted entries and two focus returns,
with zero action failures. The nine native steps subsequently clicked Workshop
and Back to rooms; focus ended on `button#room-link-workshop` at both widths.
No script errors, unlabelled controls or page overflow were reported. Opened
the phone and desktop first screenshots: the real Workshop is present and its
text fits. The phone screenshot shows the upper room composition, not its entire
map; no complete-page visual inspection is claimed.

| Measurement | Phone 390 | Desktop 1280 |
| --- | ---: | ---: |
| Sample elapsed, milliseconds | 8006.6 | 8060.1 |
| Animation frames sampled | 124 | 105 |
| Frame interval p95, milliseconds | 133.3 | 116.7 |
| Maximum frame interval, milliseconds | 149.9 | 200.1 |
| Long tasks observed | 2 | 2 |
| Maximum long task, milliseconds | 119 | 134 |
| Maximum synchronous action, milliseconds | 117.3 | 131.3 |
| Peak sampled element count | 2878 | 2878 |

Both documents reported visible state; neither sample nor long-task cap was
reached. The final forced return after sampling is not included in the timed
action maximum. Frame intervals include the browser environment, scrolling and
probe overhead. There is no idle/control baseline or controlled before/after
source comparison, so these intervals do not establish page-attributable frame
loss or a speed improvement. The short run did not reproduce a crash or stuck
control, but observed long tasks warrant keeping R5's responsiveness question
open. Do not replace its five-minute acceptance with this eight-second sample.

Verification: generated JavaScript passes `node --check`; Python passes
`py_compile`. Disposable CLI boundary checks confirm original HTML preservation,
nine generated steps, duration refusal and output-collision refusal.
`git diff --check` passes. No production behavior changed, so no unchanged
site suite was repeated. Separately, all twenty coordinator-trace checks passed
in 19.850 seconds before council endorsement 63988; that is unrelated to R5.

Worth: this is an instrument running against the actual house renderer, not a
separate imitation. It makes missing fixtures, wrong navigation assumptions and
short observed pauses explicit. It is not the repair or sustained performance
proof R5 still needs. Independent integration of these two files remains.
