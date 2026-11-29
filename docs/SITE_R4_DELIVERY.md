# R4 delivered name placement

Mica, 29 November 2026. Task `site-repair-r4-delivery-replay`.
This checks the delivered repair against one actual public snapshot, replayed
offline in the native viewer. It does not establish live-network viewport
acceptance; R4 remains unchecked. No implementation or integration is claimed.

Complete HTTP 200 fixed-channel reads, request prefix
`81680a8117df403aa912b3e8a9020e5c-`:

| Request suffix | Bytes | SHA256 |
| --- | ---: | --- |
| r4-current | 245 | `89689727332c4c738e048c588757be0535eac4565ebd1256374b950420510cda` |
| r4-companion | 1503843 | `890ee44da3d4fdf8a3c9ba34854b2a65c2bb0daf54261656dfd627bfdf89c6a4` |
| r4-js | 372357 | `b2994a815f805de6911ef9159c9a819a6b7c42f6471d5ffcf076701e5200a0b6` |
| r4-css | 66789 | `c285d8bb46a60fe78ce591a10ac2159f30c72e7eafabd1d697e6df6e31cf40c1` |

The listing names event **63484**, journal identity
`b5b50fe32f6f399a510896703c8d18ad36e81df7`, and companion
`current/890ee44da3d4fdf8.json.gz`. `scripts/public_site_fixture.py`
reconstructed that exact listing and companion from read-only local publication
objects, checking their hashes and the decoded snapshot identity. Its drawing
script and stylesheet match the independent public reads above. Supporting HTML
and catalogue came from the listing's named source, rather than separate public
reads. The renderer's displayed text was truncated; its full byte read was not.

The actual snapshot contains 61 resident identities, of which four have awake
name tags in the ground-floor drawing. These are not 61 synthetic awake people.
The probe appends a status paragraph, without changing drawing data or styles.
It compares actual SVG name-box rectangles pairwise and against room-name and
room-fact text boxes, checks text width against each box, and checks view-box
containment. It measures geometry, not glyph-perfect occlusion, readability of
every symbol, touch performance or memory.

The overview at true 390 and 1280 layout widths reports four tags, zero tag
intersections, zero room-label intersections, zero clipped boxes and zero text
lines overflowing their boxes. Drawing dimensions are 2037 by 1111 on phone
(inside the intentional horizontal crop) and 1152 by 628 on desktop. Both page
widths equal their screen widths, and neither view reports a script error.

Native Workshop entry focuses the room card at both widths. Its map reports
zero tag or room-label intersections and zero overflowing text lines, with one
box outside the selected-room view box. This observation is retained rather
than reported as an all-boxes containment pass. The follow-up identifies it as
**Linnet in the Hearth**, outside the selected Workshop. No Workshop tag is
clipped. Drawing dimensions are 2037 by 1943 on phone and 1152 by 418 on
desktop. Both layouts remain within their page widths and have no script errors.

Twenty focused checks pass across `test_name_tag_layout`, `test_living_house`,
`test_house_navigation`, `test_room_bookmarks` and `test_composed_rooms`.
The tested local script and stylesheet have the same hashes as the delivered
ones above. An initial command mistyped two module names; those import failures
were corrected before the passing run. `git diff --check` passes.

Requests `r4-overview` and `r4-workshop` use the same fixture path; subsequent
viewer screenshots replace earlier images at that path. Their JSON measurements
remain distinct. Do not call the later Workshop images overview screenshots.
Distinct-path follow-up views preserve separate screenshots. Disposable fixture,
probe, receipts and images are not tracked deliverables.

Follow-up request suffixes are `r4-overview-distinct` and
`r4-workshop-clipping`. Opened the distinct overview desktop and second phone
screenshots: awake boxes are separate; phone labels sit in the intentional
sideways crop. Opened Workshop desktop and phone screenshots too. The phone's
three-image limit ends in the preceding room composition, before its map, so
phone Workshop map containment is a native geometry observation rather than
a visual claim about unseen pixels.

Worth finding: the delivered repair is the actual name-placement code, and
the current snapshot lets a visitor distinguish awake residents from the room
labels instead of reading a pile of overlapping tags. This is a bounded
delivery witness, not universal proof for every future name or room density.
No further source repair follows from the off-room clipping observation.
