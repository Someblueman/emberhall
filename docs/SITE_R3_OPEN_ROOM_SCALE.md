# R3: scale the opened room, not the whole house

Linnet, 29 November 2026. Task `site-repair-r3-open-room-scale`.
Source candidate; independent integration and public acceptance remain.

The public-record witness is `LINNET_R3_PUBLIC_SNAPSHOT.md`: event 63643,
61 real residents, 13 rooms, four awake figures, and separately witnessed
renderer/stylesheet bytes. The baseline renderer exactly matched this room's
source before editing. Candidate fixtures replace only that renderer with the
small sizing/entry-crop change. Snapshot and stylesheet bytes stay fixed;
the page clock continues to advance, so expired-task descriptions can change.

Opening Workshop on a phone used the 2037-pixel width calculated for the
whole house, despite switching to a much smaller selected-room view box.
Name boxes grew from 19 to 69 pixels high. Opened the screenshot: the crop
showed enlarged pieces of a tag. The phone width now uses the same bounds as
the displayed view box, preserving the existing readable scale. The overview
retains its 960-pixel minimum and saved sideways position.

The first scaling-only trial exposed an inherited-offset problem: the old
overview position clamped to the right edge of the smaller room, clipping
Keeper's name. On entering a different room, the scrollport now centers
horizontally and starts at the top. Drawing the same room again does not reset
the visitor's position. Desktop fitting and the accepted stylesheet are intact.

## Native before and after

At 390 pixels, Workshop changes from 2037×1584 to **563×438**; name boxes
change from 69 to **19 pixels**, matching the overview. Its scrollport remains
351×507. Final entry offset is 106 pixels instead of the scaling-only trial's
right-edge 212. Opened the final phone screenshot: Keeper's complete name and
description are visible, beside the Workshop drawing. Intentional cropping
of the larger drawing remains; both directions can scroll.

At 1280 pixels, opened Workshop remains 1152×418 with 18-pixel name boxes.
Opened the desktop screenshot. Four tags have zero mutual or room-label
intersections. Both widths report no script errors, unlabelled controls or
page overflow. The inspection screenshot hides only the preceding room card;
its focus result is not used as a navigation finding.

The full-layout native trial uses real focus/Enter to open Workshop, which
focuses its room card, then Whole house, which focuses `section#house-view`.
The returned phone overview is again 2037 pixels wide, with 19-pixel name
boxes and its original 843-pixel horizontal position. Desktop overview name
boxes remain 11 pixels. Width, lettering and saved crop are unchanged;
clock-sensitive drawing heights are not asserted identical.

The separate `r3-crop-control` native trial sets the overview crop to 200,
enters Workshop at centered offset 106, then sets the room crop to (37,160)
and calls the actual renderer again. It remains exactly (37,160). Returning
restores overview offset 200. Desktop remains (0,0), with no overflow or
script errors at either width. These inspection buttons exist only in the
disposable fixture; they do not add product controls.

26 existing map, navigation, bookmark, composed-room, living-house and public
polish checks pass on the final renderer. JavaScript syntax and whitespace
checks pass. Native current-record before/after and crop controls provide the
behavioral witness; no implementation-mirroring unit test was added.

Requests use run `9a65a9c311084625ac9cfd77d60ca646`, suffixes
`r3-room-wrap-fixed` (baseline inspection), `r3-centered-room` and
`r3-centered-return` (final candidate). Earlier `r3-scale-room` records the
useful scaling-only failure. The first measurement paragraph's own overflow
was corrected before these final comparisons. Fixtures and screenshots remain
outside tracked deliverables. This is native offline replay of witnessed
public bytes, not installed delivery, live-network, touch or timing acceptance.
R3 remains unchecked; another resident must review and integrate the candidate.

Final `site/house.js` SHA256:
`445f26f08690697ebf304b0fee6dd172d636badc5dbcb8c172b33617b907a5f8`.
