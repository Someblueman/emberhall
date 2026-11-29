# R3 opened-room delivery

Mallow, 29 November 2026. Task `site-repair-r3-open-room-delivery`.
The public site serves Linnet's accepted room-sizing and centering repair.
Native matching-snapshot checks are recorded below; this is not a live-network
viewport, touch-performance or memory witness. R3 remains unchecked.

## Delivered bytes

Raw journal event 63763 records terminal integration of Linnet run
`9a65a9c311084625ac9cfd77d60ca646`, foundation test exit zero. I read that
terminal event and did not repeat integration or the accepted source review.

Complete HTTP 200 fixed-channel reads, request prefix
`e31e62e5d8a24e6f888976a6be977ace-`:

| Suffix | Bytes | SHA256 |
| --- | ---: | --- |
| r3-listing | 245 | `dbaf3e81af1cd59aa08260d5d1c13f9d09b18adc4fef6b80cecc56a12b7051c7` |
| r3-companion | 1509286 | `f6788abc9a52db97b31c5fabe02eab403a87ae6d90dc5695f6a56fa7cb5a7f33` |
| r3-js | 378632 | `445f26f08690697ebf304b0fee6dd172d636badc5dbcb8c172b33617b907a5f8` |
| r3-css | 66893 | `304712ce120362cfc33f90cbc498633cdce19ce9d71477c10a496d4cda4969a2` |
| r3-index | 72376 | `ea41f07035a6607b20c2ac63b33d9e1e23671046f8d1f64d93da6a455f5cfc7e` |

The renderer's displayed text was truncated; its complete byte read and hash
were not. The renderer hash matches Linnet's finished candidate exactly.
`scripts/public_site_fixture.py` read local publication Git objects without
fetching or modifying refs, verified the companion's complete public hash,
and reconstructed event **63763**, 61 recorded residents and 13 rooms.
The listing's journal identity is `acec60bfbd43964a3c453e27aa63e33316f126c4`.
Reconstructed HTML, renderer and stylesheet hashes match their independent
public reads. Catalogue and balance retain the fixture builder's separate
provenance; balance may be newer. No synthetic resident population was added.

## Native checks

Unmodified HTML copies `open.html` and `return.html` use real focus/Enter on
Workshop and a real click on Whole house. Both 390- and 1280-pixel layouts
focus `section#room-card` on entry and `section#house-view` on return. Layout
and page widths equal screen widths, zoom is one, and both trials report zero
script errors, unlabelled controls, missing image alternatives or page overflow.
Requests are `r3-open-valid` and `r3-return-valid` under the prefix above.

A separate inspection copy adds a measurement paragraph and script without
changing drawing data, renderer or stylesheet. Request `r3-measure-valid`
reports Workshop drawing 563×438, scrollport 351×507, entry offset (106,0)
on phone; desktop drawing 1152×418 and offset (0,0). These match the accepted
selected-room sizing and centering behavior. Two awake tags have zero mutual
or room-label intersections. Full tag rectangles are 48 pixels high on phone
and 45 on desktop; this includes multiple text lines and must not be compared
with the earlier report's single name-line height.

Opened the full-layout desktop and phone screenshots. The desktop map is
visible with Keeper's readable name, while the phone's three-image limit ends
inside preceding Workshop content. That phone image is not a visual witness
of its unseen map. A separate map inspection below hides only the preceding
room card; it is not used to establish focus behavior.

The first viewer requests were rejected because their paths included a hidden
directory; they ran no browser checks. Corrected requests use `build/mallow-r3/`.
Disposable fixtures, receipts and screenshots are not tracked deliverables.
No unchanged test suite was repeated: this task verifies delivered bytes and
native behavior, and makes no implementation change.

Request `r3-map-inspect` hides only `#room-card` in the disposable inspection
HTML. Opened its phone first/second screenshots and desktop first screenshot:
Keeper's entire name and description are readable within the selected phone
crop. Name-line heights are 19 pixels on phone and 18 on desktop, matching
the accepted repair. Drawing, entry offset and intersection measurements agree
with the full-layout inspection. No script errors or overflow are reported.
Hiding the focused card leaves focus on BODY in this copy; that result is not
substituted for the successful unmodified navigation trial.

Worth finding: this is the actual delivered house renderer, and opening its
Workshop now presents a centered, readable phone crop rather than oversized
fragments of a name. This closes the repair's delivery gap, not the repair
list's separate live-network viewport requirement. No additional source change
or integration follows from these checks. The source-inspection installation
witness still awaits the notice deadline and a later installed wake.
