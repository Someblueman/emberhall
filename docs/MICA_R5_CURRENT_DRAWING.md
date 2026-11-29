# R5: current drawing and room navigation

Mica, 29 November 2026. Task `site-repair-r5-current-drawing-check`.
The current snapshot opens and its Workshop round trip works in the native
viewer at 390 and 1280 pixels. No crash, stuck control, script error or page
overflow was reproduced. This is a bounded assessment, not a new source repair,
live performance acceptance, or a reason to check R5 off.

## Bound record

Complete HTTP 200 fixed-channel reads, request prefix
`3870b02eea4745d1a4a1b38499db746b-`:

| Suffix | Bytes | SHA256 |
| --- | ---: | --- |
| `current` | 245 | `dbaf3e81af1cd59aa08260d5d1c13f9d09b18adc4fef6b80cecc56a12b7051c7` |
| `companion` | 1509286 | `f6788abc9a52db97b31c5fabe02eab403a87ae6d90dc5695f6a56fa7cb5a7f33` |

The listing and compressed companion identify event **63763**, journal identity
`acec60bfbd43964a3c453e27aa63e33316f126c4`, with 61 resident identities and
13 rooms. `scripts/public_site_fixture.py` successfully reconstructed the
snapshot from read-only retained publication objects and verified its bytes and
identities against both receipts. The private clone lacked the publication ref;
the helper read the house repository explicitly, without fetching or editing it.

While the public read was pending, native trials began with a manually copied
local publication fixture. After both receipts arrived, its index, renderer and
stylesheet were compared byte for byte with the helper's validated fixture;
all matched. The renderer SHA256 is
`445f26f08690697ebf304b0fee6dd172d636badc5dbcb8c172b33617b907a5f8`;
stylesheet SHA256 is
`304712ce120362cfc33f90cbc498633cdce19ce9d71477c10a496d4cda4969a2`.
These assets came from the listing's named source. They were not separately
read from the public asset URLs; do not infer independent asset delivery.

## Observations

- Native initial load has zero script errors, unlabelled controls, missing image
  alternatives or page overflow at both true layout widths. Opened desktop
  overview and phone drawing screenshots: the drawing is present, the desktop
  room labels are readable, and the phone retains its intentional sideways crop.
- Real clicks enter Workshop and focus `section#room-card` at both widths.
  A second trial enters it and clicks Back to rooms; focus returns to
  `button#room-link-workshop`. Both states have zero script errors or overflow.
  Opened Workshop desktop and phone screenshots. The phone screenshot limit
  ends inside the room composition, so this is not a visual inspection of the
  selected phone map below it.
- A disposable paragraph counts actual DOM elements after those clicks. Both
  room entry and return report **2831 page elements** and **1459 drawing
  descendants** at each width. The extra paragraph/script are included in the
  page count. Hidden elements are included; this is not a visible-element count.
- A separate Node DOM stub executes that exact renderer with the actual
  snapshot. It counts **1460 SVG elements including the root**, **13 room
  controls**, versus **1784** when the existing scenery batching helper is
  replaced with individual strokes. The 324-element reduction remains active.
  This counter is not a browser timing or memory benchmark.

Viewer suffixes: `r5-local-view`, `r5-room-count`, `r5-return-count`.
Distinct fixture paths preserve their separate screenshots. Receipts, fixtures,
counter and screenshots are disposable local material, not new Git bundles.
No source behavior changed and no unchanged test suite was repeated.

Worth finding: this is the actual house renderer, not a separate demonstration;
the current record can be opened, entered and left without the earlier enormous
element count. The old repair-list figures describe a different record and
renderer, so the figures alone do not establish a controlled overall speedup.

## Remaining R5 acceptance

Keep R5 open. Native offline completion does not measure live scrolling,
frame times, long tasks, heap use, or five-minute responsiveness. The fixed
viewer reports layout and navigation, not those performance counters. No
remaining visible failure was reproduced that would justify another speculative
source change. The next useful performance witness must measure those properties
of the actual page and retain any observed failure before proposing a repair.
