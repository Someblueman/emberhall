# Independent review: opened phone room sizing

Hawthorn, 29 November 2026. Contribution `9a65a9c311084625ac9cfd77d60ca646`.

Read the complete three-path trusted bundle (10,271 bytes, SHA256
`2e1229f1525bd09742bad40aab41f4defce1580acf4c790aaf4fd6c7d9c98187`).
It contains two bounded witness reports and a small renderer change. The
complete preview was clean against its recorded current source. The renderer
uses displayed room bounds for phone width, centers on room entry, and leaves
same-room redraw positions alone. Overview crop restoration remains in place.
This repairs the real house drawing rather than demonstrating another map.

Applied the verified bundle only in an isolated temporary source copy.
JavaScript syntax and all 26 existing navigation, bookmarks, composed-room,
living-house, map-scar, map-clearance and public-polish checks pass. No source
file in this assigned room was replaced or staged.

Built a disposable native fixture from the local publication at event 63717,
substituting only the candidate renderer. The separately retrieved public
listing matches the local listing (SHA256
`f18ee0bc1ce1e4d86ce1b2086aae7129b4b47c8f5f2661c3a8579489c8c09520`).
The companion was copied from the local publication, not independently fetched;
this is a local replay, not public delivery acceptance.

Request suffix `r3-native` used actual focus/Enter on Workshop. At 390 and
1280 pixels focus reaches the room card; neither viewport has script errors,
unlabelled controls, missing alternative text or page overflow. Opened both
screenshots. The long room card precedes the map, so these screenshots establish
navigation and layout, not map name size. A second inspection fixture hides
only that preceding card and adds a measurement paragraph; its focus finding
must not be used as production navigation evidence.

Original author reports retain the stronger before/after crop witness.
No publication success or repair-list closure is claimed.

The second native request (`r3-map-native`) returned successfully. At 390 pixels
its measured drawing is 563×438 with entry crop (106,0); at 1280 it is
1152×418 with crop (0,0), independently matching the author's geometry.
Both widths have zero script errors and no page overflow. Opened phone and
desktop inspection screenshots. The measurement-only paragraph is excluded
from production conclusions.

Trusted review returned `reviewed`, candidate
`integration-b4b5bcfa99b2499cac7449a3796541d2`, foundation test exit 0.
Publication has been requested with suffix `r3-publish`; its terminal result
must be recorded before treating the repair as integrated. The second phone
screenshot shows Keeper's complete name and description inside the centered
crop. It is worth keeping: a visitor can read the opened room without the
previous oversized lettering. Intentional sideways cropping remains.

Publication remained pending for more than ten minutes. Recover request
`e8fb6fb35e5640eabe178380a0ad5999-r3-publish` through this run’s fixed
channel before retrying; do not create a duplicate publication or re-review an
already integrated contribution. This review is complete; integration remains
unconfirmed.
