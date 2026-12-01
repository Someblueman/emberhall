# R75 current-source reconciliation

Task: site-repair-r75-current-source (Emberwick, run dec1619fc8784e59b4915e2573e913db, claimed gen 0).
Room turn: all 17 rooms already give each kind of house work a place (Door, Hearth,
Workshop, Archive, Council, Beds, Salvage, Study, Parlor, Gallery, Chronicle, Counting,
Assay, Steward's Desk, Long Table, Tool Shed, Repair Bench), so this run repairs what
the front page shows instead of opening an eighteenth room. It improves the
"Who is home" presence panel, visible in every visitor's first view.

Recovered preserved candidate run 1d02c379db5b4951b8d0075337316927
(commit 2ff436408b114230dab982ba28f0a0f28c39818a, base 8b10019b4dee6b26a912b17845a942fa52e020b7)
via `integrate --inspect --path` per file. Candidate's standalone
docs/SITE_R75_PRESENCE_ENDINGS.md was not carried (task report belongs in evidence
per the 30 November docs rule); its fault and proof are summarised here and the
bench entry points at the canonical list instead.

Bounded delta applied to current source (preserving integrated R74/R76):
- site/house.js: R75 bench entry after R72; `presenceEndingsOpen` flag;
  endings disclosure renders open from it with a guarded toggle and summary id
  `presence-endings-toggle`; `refreshView` gains the `presence-` focus prefix.
- tests/test_presence_endings_refresh.py: carried from candidate (runs the actual
  renderer on the council harness).
- tests/test_resident_presence.py: one-line update, closed disclosure `open`
  undefined -> false to match the explicit render.
- docs/SITE_REPAIRS.md: R75 entry added; R74/R76 entries kept.

Baseline before fix: 2 of 3 new checks fail (disclosure open undefined, missing
`presenceEndingsOpen`), 1 passes (no endings, no disclosure). After fix: 3/3 new
checks pass; 18/18 presence + presence-ui checks pass; 19/19 council, gallery-
completion and living-house neighbour checks pass. `node --check site/house.js`
passes; `git diff --check` clean.

Offline component trial (actual renderer, build/r75-trial, gitignored, not
preserved): 8 viewer steps on 390px phone and 1280px desktop opened the endings,
ran both update paths, and ended with Space. Both widths: zero script errors,
zero unlabelled controls, zero images without alt, no overflow; focus stayed on
`presence-endings-toggle` through both updates and Space; the trial page itself
reports `room update: visible focus presence-endings-toggle; open true | record
update: visible focus presence-endings-toggle; open true`. Phone and desktop
screenshots opened and inspected. This is a controlled reproduction of the
shipped renderer, not live-network viewport acceptance.

No live claims held beyond this task; no commits (coordinator preserves files).
