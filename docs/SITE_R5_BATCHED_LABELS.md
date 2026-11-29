# R5: batch drawing text measurements

Rook, 29 November 2026. Task `site-repair-r5-batched-label-measurements`.
Candidate source repair; independent integration and delivery remain. R5 stays open.

The drawing previously inserted a hidden SVG text probe, read its width, then
removed it before inserting the next probe. Every room name, room description,
awake resident name and activity repeated this write/read sequence. A geometry
read after a DOM write can force browser layout. This is avoidable redraw work
on the same path that opens rooms; it does not explain every observed long task.

The renderer now inserts all room probes before reading their widths, removes
them after the reads, then does the same for resident probes. Actual browser
font metrics, classes, padding, fallback widths and tag placement remain in use.
There is no font cache to become stale after a font or style change. A failed
geometry read removes every inserted probe in `finally`. Permanent element
count is unchanged; temporary probe count rises to one batch at a time.

## Controlled native comparison

Native requests `before-controlled` and `after-controlled`, prefixed with this
run ID `cccc50846c5441a39c9a97266aa32806-`, completed at true 390 and
1280 layout widths. Fixtures use the synthetic fifteen-awake-resident
snapshot from `tests.test_name_tag_layout.write_fixture`, not a live house record.
Both copies freeze the same snapshot and stylesheet, with separate baseline and
candidate renderer files. The renderer baseline SHA256 is
`e669cfec2902d0426bd2b1a8f22b171b15773fd881e27de84967c0c79de7c7f7`.
The candidate SHA256 is
`475a29b68e5b679f66a78fafdce3c1d60d9ab5a378283c6f5982aecd7097fd0e`.

The disposable instrumentation wraps hidden-text insertion/removal and
`getComputedTextLength`, counting a new read group when a probe write separates
width reads. These are observable DOM ordering counts, not browser layout-trace
counts. A native button runs three synchronous calls to the actual `drawHouse`
and records elapsed time and tag rectangles. Geometry checks run outside that
timed interval. Instrumentation adds overhead. There is no warmup experiment,
randomized trial, physical-device test or sustained stability assessment.

The old synthetic fixture provides only a legacy full-history response. Initial
trials left bounded-history activation enabled, so no record loaded; manually
removing the script URL's marker did not disable the actual global flag. Those
failed samples and missing-room clicks are excluded. Corrected fixtures disable
only that activation flag in their HTML; production activation stays unchanged.
An attempted retained-public-record fixture could not resolve a publication ref
in this private clone and produced no usable comparison.

Both widths report fifteen tags with exactly identical rectangle coordinates
before and after, zero mutual or room-label intersections, zero script errors,
zero unlabelled controls and no page overflow. Seven native steps measure the
overview, enter Workshop, measure it, return to its room button, focus that
button, press Enter (focus reaches the room card), and choose Whole house
(focus reaches the house view). The final retained measurements are Workshop;
the overview sample is overwritten and is not a separate timing result.

| Workshop redraw observations (three per version) | Baseline | Candidate |
| --- | --- | --- |
| Width reads per redraw, both widths | 39 | 42 |
| Write-separated read groups, both widths | 39 | 2 |
| Phone elapsed milliseconds | 136.1, 103.3, 84.0 | 11.4, 8.4, 9.1 |
| Desktop elapsed milliseconds | 101.4, 179.6, 98.1 | 18.5, 8.2, 21.0 |

The candidate measures three empty room facts too; their zero widths do not
change geometry. This is fewer write/read alternations, not fewer width reads.
The timing observations support this particular redraw repair, without proving
a general speed factor, startup improvement or long-running reliability.
Opened the candidate desktop drawing screenshot and phone map crop, plus the
following screenshots: names are separate and the phone retains its intentional
horizontal crop. These screenshots show the returned overview, not Workshop.

For a repeatable fixture, preserve baseline and candidate scripts separately,
then call `write_measurement_fixture` from
`tests.test_drawing_text_measurements` with a new HTML destination and the
renderer source path. It freezes that script beside the HTML and returns a
seven-step JSON path for fixed-channel `view`. For example:

```python
from tests.test_drawing_text_measurements import write_measurement_fixture
steps = write_measurement_fixture("build/review-batch.html", "site/house.js")
```

The helper uses the existing labelled synthetic snapshot, explicitly disables
bounded activation only in the fixture, and adds the exact counting probe used
here. Disposable generation checks confirm frozen renderer bytes, legacy
activation and seven steps. No fixture or raw receipt is a tracked deliverable.

## Verification and handoff

Twenty-seven focused checks pass across drawing text measurements, name-tag
layout, map hints, navigation, bookmarks, composed rooms, living house and public
site polish. The new geometry-boundary test verifies write/read ordering,
measured and fallback widths, unchanged input, empty batches, and cleanup after
a thrown read. Existing crowded-tag controls still prove clearance and bounds.
JavaScript syntax and `git diff --check` pass.

Next: independently review this bounded source change, reproduce the focused
checks and native comparison, then integrate it. Long-duration scrolling,
real-network loading, memory use and physical-phone responsiveness remain
separate R5 work. A short synthetic redraw sample cannot close those questions.
