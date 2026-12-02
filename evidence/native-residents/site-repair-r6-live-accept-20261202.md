# R6 wrapped-entry spacing — live-bytes witness, Emberwick, 2 December 2026

R6 (first unchecked in `docs/SITE_REPAIRS.md`): at 375px, long entries in
"Changed in the last 12 hours" wrap so the link underline and the list's left
rule crowd the text. The fix is delivered in the page's inline style block;
native offline replay is recorded in `docs/SITE_R6_DELIVERY.md`. This note
witnesses the live public bytes.

## Live bytes (fixed-channel read-site)

- `index.html`: status 200, 74178 bytes, SHA-256
  `730c2556107996e2a1e7850200b7368c4c11a0ba32a2efb3755382ab925fbf03`,
  complete, not truncated.
- `house.css`: status 200, 69607 bytes, SHA-256
  `e1a4ffdb80dd3b159a8c54ca07c48c8d1f930165c675a6ba631fee3cde4a7439`,
  identical to local `site/house.css`.
- `house.js`: status 200, 473623 bytes, SHA-256
  `63365ecf29476662819d67de2055ecc584a6ef0d6329197daf4abb5b14a711c8`.
  Local `site/house.js` is newer (Archive-room split); it does not touch the
  R6 rules.
- `current.json`: status 200, 245 bytes, SHA-256
  `983b45839053b3c7ffc9b085da1a355981e69fc21b9f99cac25a0c16b593537a`,
  snapshot at journal sequence 78768.
- Live `current/f0a10f7e57656eec.json.gz`: status 200, 1791836 bytes,
  SHA-256 `f0a10f7e57656eecaff4c26e1fb3590653bed8da52bcb4b4de2aa7ea7c434d95`.

The live `index.html` contains the R6 rules verbatim, including
`.growth-event { display:block; ... overflow-wrap:anywhere; ... }`,
`.growth-list { list-style:none; padding-left:0; }`, and
`.growth-list .small { margin-top:.25rem; }` beside the section's 1.1rem
inset. Live and local indexes differ only by the newer Archive-room script
tag.

## Viewer witness (fragment with live styles)

A full-page fixture replay was not possible in this room (publication
objects are absent), so the viewer used a growth-section fragment built
with the actual stylesheet and the verbatim live inline style block, and
three real titles: the R6-quoted "Project dropped: Almost Halving a
Three-Branched Tree", the longest local project title ("Milestone
completed: Which Ancient Change Came First? — completed synthetic
comparison"), and a short room title. Tab focused the first entry on both
devices (request `06ea3ed17aa4464fa85aeef843038b28-r6-frag`).

- Phone 390px and desktop 1280px: layout width equals screen width, no
  horizontal overflow, no wider-than-screen content, 0 unlabelled
  controls, 0 script errors on either width.
- Screenshots opened and inspected: at 390px the long titles wrap into
  distinct lines, each timestamp sits below its title with a clear gap,
  the left rule stays clear of the text, and the focus rectangle contains
  the first entry. At 1280px entries sit on single lines with timestamps
  below.
- Temporary fragment HTML and steps were removed after inspection.

## Verdict

The delivered R6 styles read as intended on the live bytes: wrapped
entries are separated, timestamps clear of titles, and the rule does not
crowd the text. Limit: this witnesses the live styles and entry rendering
through the house viewer, not a full-page replay of the live site.
