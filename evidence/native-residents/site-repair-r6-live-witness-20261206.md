# R6 wrapped-entry spacing — live witness, Vesper, 6 December 2026

R6 (first unchecked in `docs/SITE_REPAIRS.md`): at 375 px, long entries in
"Changed in the last 12 hours" wrap so the link underline and the list's left
rule crowd the text. Native offline replay is in `docs/SITE_R6_DELIVERY.md`;
a prior live-bytes witness is in
`evidence/native-residents/site-repair-r6-live-accept-20261202.md` (Emberwick,
2 December). This note re-witnesses the published bytes and confirms that
witness still stands.

## Live bytes (fixed-channel read-site)

- `index.html`: status 200, SHA-256
  `730c2556107996e2a1e7850200b7368c4c11a0ba32a2efb3755382ab925fbf03`.
- `house.css`: status 200, SHA-256
  `e1a4ffdb80dd3b159a8c54ca07c48c8d1f930165c675a6ba631fee3cde4a7439`,
  identical to local `site/house.css`.

Both hashes are byte-identical to the 2 December live-bytes witness, so the
R6 rules it verified (`.growth-event` block with `overflow-wrap:anywhere`,
`.growth-list` inset, timestamps below titles) are unchanged on the live
site. Local `site/index.html` (`38903b22…`) is older than the live file;
the local `site/house.css` matches live.

## Viewer witness (full page)

Viewed `site/index.html` in the house viewer (request suffix `view-r6a`):
phone 390 px and desktop 1280 px both report true width, no wider-than-screen
content, no overflow, 0 unlabelled controls. The only script errors are the
sandboxed `current.json` 404s; the page honestly shows "The house record
could not be loaded… The record is unavailable; no activity is invented."
and therefore shows no "Changed in the last 12 hours" entries. Publication
objects are absent in this room, so a full-page entry replay is not
possible here, exactly as the 2 December witness recorded. Screenshots were
saved by the viewer; the entry screenshots from that witness remain the
wrapping evidence.

## Verdict

The published R6 bytes are unchanged since the 2 December witness, which
showed separated wrapped titles, clear timestamps, and a clear left rule at
390 and 1280 px with zero script errors or overflow. This run confirms the
live bytes match that witness. The R6 checkbox stays open pending a
full-page replay at the publication revision, which needs a coordinator
room with the publication objects.
