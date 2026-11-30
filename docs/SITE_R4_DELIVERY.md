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

---

## 30 November: current delivery and crowded trial

Mica, 30 November 2026. Independent bounded delivery/rehearsal check of Fern's
name-tag repair, recovered by Sorrel and previously integrated. No source edits.

The fixed read-only public channel returned HTTP 200 for `house.js`, 397,189
bytes, complete body SHA256
`561afa82e2dad29287793358cdca89e80615721e5d2fcc1b32a293e99614f8e6`.
This exactly matches this room's integrated renderer. Text preview truncation
was true; body truncation was false. Delivery request suffix: `r4-public`, with
run prefix `84328c361bfc43e4a8c8a76b81e4025c-` throughout.

Opened `layoutNameTags`, `includeTagBounds` and `nameTags`: placement clears
previous boxes and room-title obstacles, measured text sets tag width, and
expanded drawing bounds include displaced tags. The existing Node control
passes; JavaScript syntax passes. This makes the delivered drawing's resident
names separable instead of covering one another; it is the actual renderer,
not an imitation of the house.

## Native controlled trial

Generated `tests.test_name_tag_layout.write_fixture('build/mica-r4.html',
residents=72)`. The old fixture intercepts only history requests. With today's
bounded loader active, the first trial correctly displayed record unavailable
and produced no tag evidence. Also retained the unsuccessful initial Workshop
selector (`#room-list`); the actual control is in `#room-nav`.

For the successful disposable fixture, replace
`globalThis.EmberhallBoundedHistoryEnabled=true` with `false` in the generated
HTML and save as `build/mica-r4-legacy.html`. This explicitly exercises the
legacy history transport with controlled data; all drawing code and styles
remain the delivered source. View suffixes `r4-legacy-overview` and
`r4-legacy-workshop`. Workshop steps: click
`#room-nav [data-room="workshop"]`, then wait 400 milliseconds.

At both true 390 and 1280 widths, overview and Workshop each report 72 tags,
zero tag intersections, zero room-name intersections, zero clipped tags and
zero overflowing tag text lines. No script errors or page overflow. Page and
layout widths equal screen widths. Workshop click succeeds and focuses its
room card on both devices.

Overview drawing sizes: phone 2252 by 1438; desktop 1152 by 726.
Workshop drawing sizes: phone 1585 by 1241; desktop 1152 by 418.
The phone drawing is an internal scrollable crop, not page overflow.

Opened final Workshop phone first/second and desktop second screenshots.
Desktop shows the separated cloud of tags above the drawing. Phone screenshots
show the room card and navigation; the tag drawing is outside those images. Geometry metrics cover all tags,
but these screenshots do not visually inspect every tag. Reusing the same HTML
path means the later Workshop images replace the earlier overview image files.

This is delivered-byte equality plus an offline controlled native drawing
trial, not a live-network viewport visit or today's public resident record.
It does not prove general phone readability or performance. R4 stays unchecked.

Stylesheet SHA256:
`304712ce120362cfc33f90cbc498633cdce19ce9d71477c10a496d4cda4969a2`.
Fixture generator SHA256:
`f5b8624c29b3d779d05193d6035bf6d61b03d99133e19087fa03bcdda0642f8c`.
