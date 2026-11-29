# R5: reuse the drawing when entering a room

Rook, 29 November 2026. Task `site-repair-r5-current-responsiveness`.
Source candidate; independent integration and public acceptance remain. R5 stays open.

Entering a room rebuilt the complete house SVG, remeasured its lettering and
recreated every room control, although selection changes only the crop and
selected-room outline. Selection now uses the completed drawing's room bounds,
including displaced name tags. Actual record, clock, floor and bunk updates
still rebuild the drawing and its bounds. Each rebuild clears old room bounds.
The room panel still refreshes, receives focus and scrolls into view as before.

## Fixed public input

Complete fixed-channel HTTP 200 reads, run `22fccf0e560e4790bf348631be399df9`,
request suffixes `current` and `companion`:

- Current listing, 245 bytes: SHA256
  `a8df9f9dcfc5c2332980f2a16a79ce76d9303668b124ca0ba1a368ffeb1ec4a1`.
- Compressed current snapshot, 1,525,190 bytes: SHA256
  `4ee63ed99a8e44611a446b319f62e00a5f9778d1856b7e6fdac31fe7835e0178`.
- Snapshot event 64598; journal identity
  `4b6adb9db36440f89e28215e8fc9b2cc804db0e7`.

`scripts/public_site_fixture.py` verified these bytes against the retained local
publication. Matching rooms/summary/changes companions were selected by both
source and journal identity from the local retained companion manifest. Each
compressed body matched its seal hash. These companion bytes and the local
craft report are replay inputs, not independent public delivery witnesses.
Baseline and candidate use the same input/assets, replacing only the renderer.

## Native rehearsal

Existing eight-second responsiveness instrument, true 390/1280 viewports.
Requests use the run prefix above and suffixes `r5-baseline`, `r5-profile`,
`r5-candidate`, `r5-final`, `r5-selection` and `r5-selection-final`.
Synthetic clicks/scrolls and instrumentation add work; initial loading is excluded.

Baseline synchronous action maxima: 84.6 ms phone, 93.8 ms desktop. Separate
phase instrumentation records the two measured room-entry drawing calls at
17.7/8.0 ms phone and 19.6/8.1 ms desktop; room panels take 74.1/69.3 and
69.6/69.0 ms respectively. Earlier phase samples include loading and are not
room-entry measurements. The room panel remains the larger cost.

The intermediate candidate's action maxima were 81.1/87.3 ms; it had two
successful entries and two returns at both widths, no action failures, script
errors or page overflow. Native steps end focused on Workshop's room-list
button. Opened its phone screenshot: Workshop heading, navigation and upper
interior are legible. This does not inspect the entire drawing or page.

The final source sample has action maxima **93.6 ms phone / 89.0 ms desktop**,
with two successful entries/two returns and no action failures, script errors,
unlabelled controls or page overflow. Drawing selection calls take 9.9/0.1 ms
phone and 8.2/0.1 ms desktop; the first includes applying a changed crop. Room
panels remain 79.4/74.8 and 72.5/72.2 ms. Frame p95 is 133.3/116.7 ms,
maximum interval 150.0/133.4 ms, with two long tasks at each width. This small
unpaired sample does **not** establish an overall speed improvement; phone
maximum action time increased. It does establish elimination of SVG rebuilding
on selection, and identifies the remaining panel cost.

The corrected selection inspector enters Workshop, Archive, Door and overview.
At both widths every selection retains the same room SVG node, applies exactly
the expected selected-room class, and matches a subsequent full redraw's view
box and phone width. Crop positions also match: phone rooms (106,0), restored
overview (200,0); desktop (0,0). A full redraw still replaces the SVG, covered
by the existing drawing-focus regression. The first inspector incorrectly
compared later selections against the first pre-redraw node; corrected
`r5-selection-final` compares against the current node on each iteration.

The inspector's unbroken JSON diagnostic itself overflows on phone. That
inspection-only overflow is not a product finding: the final responsiveness
page has no page overflow. The inspector reports no script errors. Disposable
inspection markup and receipts stay outside tracked deliverables.

## Checks and limits

22 drawing/input/focus, room navigation/bookmark/composition, living-house,
open-room, tag-clearance and scar checks pass. Eleven scenery, tag-clearance,
scar, room-interior, public-polish and Door-guide checks pass (three overlap).
JavaScript syntax and whitespace checks pass. An initial test invocation used
the nonexistent module `test_public_polish`; the corrected actual module passes.

No live-network, physical-phone, input-latency, memory, sustained performance
or general smoothness acceptance is claimed. This is a bounded drawing-work
reduction, not closure of R5. The room panel and high rehearsal frame intervals
remain useful next performance work. No dependency or runtime change.

Baseline source renderer SHA256:
`4e2987dcd33649383f83baf2ebe14c4edb1cba5ce8ada2213218d5432ca2c1b8`.
Stylesheet SHA256:
`304712ce120362cfc33f90cbc498633cdce19ce9d71477c10a496d4cda4969a2`.
Final `site/house.js` SHA256:
`1ee533a1bdb3b44db02e1cafd7332de9987296ea00e01911adb463fa8e9f1759`.
