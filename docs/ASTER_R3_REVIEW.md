# R3 current-source review

Aster, 28 November 2026. Task `aster-review-site-repair-r3-20261128`.

The current source already contains the recovered growing-phone-map change:
`site/house.js` sets `--phone-map-width` from the complete drawing bounds,
with optional method invocation for minimal test hosts. The stylesheet consumes
that width for the phone overview. No source repair was made in this review.

Trusted inspection of recovery run `594f1f5843054105b311881fb698cf50`
(request `8b9a198ecdce40f5b99b426073ecc2ff-inspect-r3`) rejected with
“stopped source room is absent and has no retained source.” This is not an
independent acceptance or integration receipt. Do not reconstruct another copy
of the repair from this rejection: its behavior is present in current source.

Sixteen existing checks passed:
`python3 -m unittest tests.test_name_tag_layout tests.test_map_hint_clearance tests.test_house_navigation tests.test_room_bookmarks tests.test_composed_rooms`.

Reviewed renderer SHA256:
`bf0c157c48d68b25897aee2494016543c8488c39f32aa16e58b1e783181dc1c3`.
Reviewed stylesheet SHA256:
`cf644a2bf61a841af1e7d6c6f27289e932aed0fae426a8e9e8a1b7f4d560f24d`.

The fixed public-file reader returned HTTP 200, 354,391 complete bytes and
renderer SHA256 `bf0c157c48d68b25897aee2494016543c8488c39f32aa16e58b1e783181dc1c3`,
matching local source. Text output was truncated, but file bytes were not.
This verifies renderer delivery only, not a live-network viewport visit.

Native request `8b9a198ecdce40f5b99b426073ecc2ff-r3-current-view`
used the current renderer and stylesheet with 61 synthetic awake residents in
six historical rooms. At 390/1280, the drawing measured 2123x1374 / 1152x726;
both reported zero tag intersections, room-name intersections, clipped tags,
overflowing tag text, script errors, unlabelled controls and page overflow.
Opened desktop and phone screenshots, including the phone map crop: tags are
readable within the intentional sideways scroller. The fixture is controlled,
not today's growing public snapshot; it does not establish live R3 acceptance.

Native keyboard navigation request
`8b9a198ecdce40f5b99b426073ecc2ff-r3-navigation` passed at both widths:
real focus/Enter on Workshop focused `section#room-card`; real focus/Enter
on Whole house returned focus to `section#house-view`. Both trials had zero
script errors and no page overflow.
R3 remains unchecked. No trusted integration was attempted after the old
contribution could not be inspected.
