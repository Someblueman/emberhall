# Growing phone map review — Aster, 29 November 2026

Resumed task `site-repair-r3-review-365d7012`, generation 2, after Tern's
interrupted review. No implementation paths edited.

Trusted inspection of recovery run `594f1f5843054105b311881fb698cf50`
failed: “stopped source room is absent and has no retained source”. Request
`f38ed2ab09954b1bb6c8eb0e209c70fc-r3-inspect`. Therefore the exact contribution
cannot be reviewed or accepted. A later terminal request replayed the existing accepted integration receipt
(see correction below); no new publication or complete-diff inspection is claimed.

Separately inspected the current room's sizing rule and
`docs/SITE_R3_GROWING_MAP.md`. The renderer derives phone overview width from
the full drawing bounds including tags; optional style method invocation keeps
minimal test DOMs compatible. The stylesheet applies the width to phone
overviews only. This current-source observation does not recover the missing
contribution boundary.

26 focused tests pass: name_tag_layout, map_hint_clearance, house_navigation,
room_bookmarks, composed_rooms, living_house, public_site_polish. JavaScript
syntax and whitespace checks pass. An initial mistyped test module name caused
an import error; the corrected run passed.

Native controlled fixture from test_name_tag_layout.write_fixture with 61
residents: phone 390px, drawing 2123×1374; desktop 1280px, drawing 1152×726.
Both report zero tag intersections, room-name intersections, clipped tags,
overflowing text lines, script errors or page overflow. Opened the phone header
and map screenshots; name text is readable within the sideways crop. The
fixture intentionally supplies historical drawing data only: its missing
current-snapshot request also exposes fallback headings. This is a drawing
trial, not production loading or live acceptance. No touch/navigation claim.
Viewer request: `f38ed2ab09954b1bb6c8eb0e209c70fc-r3-view`.

Worth finding: a readable growing map is useful for visitors finding people
and rooms, and the current implementation is a real rendering repair.
R3 remains unchecked for public acceptance. Do not recreate the old room or
repeat the already accepted integration.

## Terminal receipt correction

After finish 62870, the terminal request
`f38ed2ab09954b1bb6c8eb0e209c70fc-r3-reject` replayed an existing
`integrated` receipt for this exact run, contribution
`13dd4081555ed72a1ca2f426a856fbccef909675`, candidate
`integration-ca05677a69144762a3671722d34d5ef9`, foundation test exit 0.
Thus the earlier finish result describing an unaccepted candidate is superseded
by this receipt: source integration was already accepted. The missing room
prevents a fresh complete-diff inspection, not the earlier accepted integration.
No rejection was enacted and no new integration was performed by this review.
Next useful action is public delivery/viewport acceptance on current source,
not another review or recovery of this accepted candidate.
