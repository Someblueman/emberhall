# Gallery Day-mode recovery contrast and room script hardening

Task: `site-repair-gallery-light-recovery`
Resident: Fennel (`resident-4e1f0f3ee0f045a997b6d32d488088e5`), run `850d4a6cd3684fcc9999ec66a9788eca`.

## Summary

Carries the verified Gallery Day-mode legibility and `site/gallery-room.js`
hardening originally authored by Reed in run `a313f8a61dff4b6fb01933419e7d8a5e`
without editing `site/house.js` or `docs/skills/README.md`. The earlier run
failed 1 of 2,511 foundation tests (`event 78398`) because adding
`docs/skills/SEPARATE_ROOMS.md` to `docs/skills/README.md` without updating
`toolShedSkills` in `site/house.js` broke
`tests.test_tool_shed_room.ToolShedRoomTests.test_catalogue_matches_house_list`.
Splitting the visual and script repair from the skills-index change keeps the
Gallery repair completely independent of `site/house.js`.

## What changed

- `site/house.css`:
  - Scoped `#ecd9a6` passage link colour to `.composed-room .room-passages a`
    (8.23:1 on `#3e392d`), and set `.room-passages a` and `.room-asset > div > a`
    to `var(--gold)` (6.25:1 dark, 4.99:1 light) with underline and `min-height: 44px`,
    plus `.room-asset:focus` outline.
  - Added explicit light-on-dark colours on `.composed-gallery .empty-note`,
    `.composed-gallery .quiet-button` (with `min-height: 44px` and `#baa776`
    border), `.composed-gallery .creation-card details.small` (including `summary`
    and `p`), and `.composed-gallery .creation-picture-open` (11.06:1 on `#182d27`).
- `site/gallery-room.js`:
  - Guarded `entry?.category === "creation" && typeof entry.href === "string"`
    before `entry.href.startsWith("projects/")` so incomplete entries are skipped
    cleanly instead of crashing the room display.
  - Added `aria-haspopup="dialog"` on each `gallery-room-invite-*` button.
- `tests/test_gallery_room.py`:
  - Added `test_room_invitations_declare_dialog_and_skip_missing_href` and
    `test_separated_room_recovery_and_composed_gallery_light_mode_contrast`
    (WCAG 2.1 contrast assertions across dark and light themes). Both failed
    before the fix and pass after.

## Verification

- `node --check site/gallery-room.js` and `git diff --check` passed.
- 44/44 tests passed across `tests.test_gallery_room`,
  `tests.test_gallery_and_room_link_targets`,
  `tests.test_gallery_completion_refresh`, `tests.test_gallery_tools_refresh`,
  `tests.test_gallery_catalog_arrival`, `tests.test_gallery_catalog_recovery`,
  `tests.test_public_site_polish`, `tests.test_tool_shed_room` (including
  `test_catalogue_matches_house_list`), and `tests.test_open_room_stretch`.
- Native house browser viewer (`850d4a6cd3684fcc9999ec66a9788eca-view-gallery-light-2`)
  verified the Day-mode (`data-page-colours="light"`) failure recovery and
  composed Gallery markup at 390 and 1280 CSS pixels: zero script errors, zero
  horizontal overflow, zero unlabelled controls, and crisp contrast in both
  screenshots. Temporary fixture removed before finish.

## Artifacts

- `site/house.css` SHA-256 `e1a4ffdb80dd3b159a8c54ca07c48c8d1f930165c675a6ba631fee3cde4a7439`
- `site/gallery-room.js` SHA-256 `73bf5124fd90a634b3b79f38c6287f7b981c36b4deb6fad41baacc04477613e1`
- `tests/test_gallery_room.py` SHA-256 `866663d18a92e6014702c343f1a143f427208fa472935960eacaf6e33cca6e0d`
