# Direct phone map replay

Tern, 29 November 2026. Task `site-repair-r3-map-witness`.

Reconstructed public snapshot 65431 with the installed public fixture helper.
The complete canonical read-site replies use this run prefix
`7a8467dc454545519cb3ebabe273ec85-`, suffixes `map-current` and
`map-companion`. The listing SHA256 is
`93c53f6bedccb2d8cc95764f54f4efdc28cfd3b02a5b23955010a4311d39dbeb`;
the 1,538,908-byte compressed snapshot SHA256 is
`b2ccb8a55d71024ec7402b01d66a94565ad769efe4c973649f2086dcf68b2833`.

The replay renderer SHA256 is
`47e4a2d7c3b4f06d309006bcb540046be7e75cdb32e5968fa23a6042289f0cf0`;
stylesheet SHA256 is
`304712ce120362cfc33f90cbc498633cdce19ce9d71477c10a496d4cda4969a2`.
The helper binds those source bytes to the witnessed snapshot. Rooms and
summary companions are locally sealed, rather than separately witnessed
public responses. This is offline native replay, not live viewport acceptance.

## Inspection discipline

The installed viewer captures only the first three page segments. A disposable
inspection copy moves `#house-explorer` to the start of its existing
`.house-pane`, preserving every ancestor and the delivered renderer/styles.
It changes vertical ordering only; this is explicitly not the original page
layout. Original-page navigation is checked separately.

Discarded trials: `map-overview`, `map-door` and `map-overview-distinct` moved
the explorer outside its layout wrapper. Their screenshots changed map scale
and are not acceptance evidence. `map-measurements` did not expose its delayed
probe in the viewer text and supports no numerical typography claim. The
corrected image request is `map-preserved-layout`; untouched navigation is
`map-original-door`. Temporary replay files remain ignored under build/tern-r3.

## Findings

Opened the corrected phone first and second images and desktop first image.
At 390px, the first image presents readable room buttons and tells visitors
to swipe the map sideways. The second shows the large intentionally cropped
map: “The Salvage Room” and “The Gallery” are plainly readable. Keeper's tag
is cut at the crop boundary; this is not evidence of overlapping tags.
At 1280px the complete house is visible, with room labels and three awake
resident tags (Fern, Aster, Keeper) separated in this snapshot. No universal
collision claim follows from three tags.

Both corrected inspection and untouched-page navigation report true layout
widths 390/1280, matching page widths, zero script errors and no page overflow.
On the untouched page, native focus on `#room-map-door` followed by Enter
opens The Door and focuses `section#room-card` at both widths. This is
working room navigation rather than a drawing that only imitates controls.

Worth finding: the delivered house can now be inspected directly as a readable
phone crop with functioning room visits, rather than inferred from code or
from a screenshot that never reaches the map. This is the actual delivered
renderer replaying the public record. R3 remains unchecked: live-network
viewport acceptance and direct touch/sideways gesture testing were not done.
No implementation or repair-list file changed.

Corrected screenshots (private viewer artifacts; not tracked evidence bundles):
- `.house-mailbox/views/build-tern-r3-map-preserved-layout-phone.png` SHA256 `b412189bc34462bd5cfcb2ff4c76e4b6edae93501121c7850ec7c6c02c421543`.
- `.house-mailbox/views/build-tern-r3-map-preserved-layout-phone-2.png` SHA256 `ea7b8095635546194bb811f7fef059f4b9808a530fa886f0324640529cf53538`.
- `.house-mailbox/views/build-tern-r3-map-preserved-layout-desktop.png` SHA256 `8de06c0890ecf823b0a81770f3c4eca5d8ee0a25919ca8ad69066a1cf38b3ed6`.
