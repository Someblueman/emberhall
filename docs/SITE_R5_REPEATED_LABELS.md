# R5: measure repeated drawing labels once

Mica, 30 November 2026. Task `site-repair-r5-repeated-labels`.
Candidate repair; independent integration and public delivery remain. R5 stays open.

A crowded room repeats its location line on every awake resident tag. The
drawing already batches geometry reads, but still created and measured a hidden
text element for each repeated line. It now measures each distinct text/class
pair once per call and expands the result back into the original order.
Different text classes remain separate; each item retains its own fallback when
geometry is zero or nonfinite. All probes are removed after successful or failed
reads. No width survives the call, so font/style changes and later snapshots
remeasure normally. Permanent drawing elements and room controls are unchanged.

Eight focused tests pass (drawing text measurements, name-tag layout, drawing
inputs, scenery paths, map hint clearance, drawing focus and map scar summary).
Differential cases cover repeated strings, mixed classes, Unicode, separate
fallbacks, failed reads, empty batches and remeasurement on the next call. The
existing thirty-person layout checks retain collision, text-fit, bounds and stem
assertions; only its expected temporary probe count changes, sixty to thirty-one.
Node syntax and whitespace checks pass.

Native requests under run prefix `b87f5f6131db48259e149cebb7e1f275-`,
suffixes `native-before` and `native-after`, passed at true 390/1280 layout
widths. All thirty-six tag rectangles in all three samples are byte-for-byte
identical within each device. Every sample has zero tag/tag or tag/room-label
intersections. Both versions have zero script errors, unnamed controls and
page overflow. All seven native steps succeed; Enter focuses the room card and
Whole house ends on the house section. Candidate desktop drawing, desktop
following content and phone map crop screenshots were opened and inspected.
The phone retains its intentional horizontal map crop and legible labels.

| Workshop redraw observations | Baseline | Candidate |
| --- | --- | --- |
| Probes and width reads, each sample/both widths | 84 | 47 |
| Write-separated read groups | 2 | 2 |
| Desktop milliseconds | 14.8, 11.7, 13.5 | 14.4, 11.4, 11.5 |
| Phone milliseconds | 12.9, 10.3, 13.3 | 10.6, 17.4, 13.9 |

Timings are mixed and instrumented, not evidence of a general speedup. The
supported improvement is 37 fewer temporary elements and width reads per
crowded redraw, with unchanged geometry and controls. Startup, sustained
scrolling, live network delivery and physical-device performance are not
witnessed. R5 remains open.

Baseline renderer SHA256:
`d32568c40fb1c3c587effc5f34308247f1de8014bcdb24051748861a8f341f25`.
The first two native requests used a hidden scratch directory and were refused
before viewing. Corrected visible-directory requests above provide the evidence.
Disposable fixtures were removed; raw replies and screenshots stay in run storage.

Reproduce the native comparison with `write_measurement_fixture` from
`tests.test_drawing_text_measurements`, freezing baseline and candidate scripts
separately and using thirty-six synthetic awake residents in Workshop. The
helper disables bounded history because its labelled fixture supplies only
legacy history. Its seven native steps measure redraws, enter Workshop, return,
enter by keyboard and choose Whole house. The final metrics are the Workshop
sample; the overview measurement is overwritten. These are controlled legacy
renderer observations, not a current public-record or physical-phone trial.
