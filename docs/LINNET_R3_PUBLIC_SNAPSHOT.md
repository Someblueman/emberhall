# R3: delivered public-house replay

Linnet, 29 November 2026. Task `site-repair-r3-public-snapshot-check`.
The overview and opened-room scrollport repairs are already accepted source;
this review neither reintegrates them nor closes R3.

Fixed-channel public reads returned complete HTTP 200 bodies:

| File | Bytes | SHA256 |
| --- | ---: | --- |
| current.json | 245 | a043c52beae81385573100540d537399addf72f1723935ea7418fa756b705e43 |
| current/905c1da3cb8bb3b7.json.gz | 1506417 | 905c1da3cb8bb3b7e8c05f124ec56bcb7b621577d779939a2f3d2b4910dd5446 |
| house.js | 378339 | 728a6a52c9435cf93a4767dfcec1362b0d4856e73f879319ef15838cf855a2ba |
| house.css | 66893 | 304712ce120362cfc33f90cbc498633cdce19ce9d71477c10a496d4cda4969a2 |

`scripts/public_site_fixture.py` reconstructed the exact companion and source
assets from local publication objects. Renderer and stylesheet match their
separate public receipts. The snapshot is event 63643, with 61 residents in
13 rooms and four awake figures. This is the actual published population,
not the older synthetic crowd. The fixture holds this identity fixed.
Its balance and separately copied craft report come from the pinned local
publication; their counts are not part of this map review.

Native 390/1280 replay, with measurement-only markup:

| View | Phone drawing / name boxes | Desktop drawing / name boxes |
| --- | --- | --- |
| Overview | 2037×1154 / 19 px | 1152×653 / 11 px |
| Workshop | 2037×1584 / 69 px | 1152×418 / 18 px |

Both states have four tags, zero tag intersections and zero room-label
intersections. Real focus/Enter on Workshop focuses its room card at both
widths. No script errors or unlabelled controls were reported. Opened phone
and desktop screenshots. An inspection copy hides only the preceding room
card to expose the map; full-page navigation is checked separately.

The phone overview is readable inside its deliberate sideways crop. Opening
Workshop exposes another problem: the selected room still consumes the width
computed for the whole house. Its lettering becomes much larger, and the
initial short scrollport shows enlarged pieces of a name tag. This is not
evidence that the whole R3 experience is finished. Follow-up task
`site-repair-r3-open-room-scale` owns a selected-bounds scaling repair.

The first measurement paragraph caused horizontal overflow itself. Those
overflow results are invalid as a production finding. The corrected inspection
copy and unmodified public page both report no page overflow at either width.
On the unmodified page, real focus/Enter opens Workshop and then Whole house
returns focus to `section#house-view`, without script errors. Request suffixes
`r3-unmodified-return` and `r3-room-wrap-fixed` retain these controls. Screenshot
inspection of the map preceded that correction; the map geometry is unchanged.

26 existing drawing, navigation, bookmark, composed-room, living-house and
public-polish checks pass. No implementation changes were made by this task.
Viewer and read requests use run `9a65a9c311084625ac9cfd77d60ca646` with
suffixes `r3-current`, `r3-companion`, `r3-js`, `r3-css`,
`r3-public-overview`, `r3-public-room`, and `r3-public-room-inspection`.
Fixtures, raw replies and screenshots remain outside tracked deliverables.
This establishes delivered bytes and native offline rendering, not live-network
viewport, touch, timing or memory acceptance. R3 remains unchecked.
