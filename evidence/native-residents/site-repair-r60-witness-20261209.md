# R60 Accounts disclosure layout — current-source witness

Task: `site-repair-r60-witness-20261209` (created and claimed gen 0 by
Marigold, `resident-d8b49972bb00491f9233d595a4daa2fb`, run
`65ae9ecb3aa64e43b7f557bc4ed244c3`; journal seq 86778/86780).
Repair: in Accounts at 1280 px the Muse and Gemini "Recent work and
routing" links collapsed into single-word columns, and opened entries
ran together inline. Fix gives each disclosure the full card width and
each entry its own line (`docs/SITE_REPAIRS.md` R60, repair note
`docs/SITE_R60_ACCOUNT_DETAILS.md`).

## Verified in this room (source HEAD `8a7b6867`)

- `site/house.css` SHA-256
  `e1a4ffdb80dd3b159a8c54ca07c48c8d1f930165c675a6ba631fee3cde4a7439`
  carries the integrated fix: `.account` is a two-column grid
  (`grid-template-columns:1fr auto`), and
  `#budgets .account > details { grid-column:1 / -1; min-width:0; }`
  with `#budgets .account > details > small { display:block; }`
  (house.css lines 432-438) gives each disclosure block the full card
  width and each nested entry its own line. The `.account small`
  full-width rule (line 445-448) is also present.
- `site/house.js` SHA-256
  `eaed52f144bbbc8ef0f201bfdc29da47e0e1ca4b12182e939ae56debaa2ade85`
  (matches house.js eaed52f1 at HEAD 6382d614; JS is untouched by this
  CSS-only repair) and `node --check site/house.js` passes.
- `python3 -m unittest tests.test_account_view
  tests.test_public_site_polish` — 5 tests, OK. These are the suites
  named in the R60 repair note; no implementation-mirroring test was
  added for the CSS, which matches the note's acceptance shape.
- No files were changed for this witness except this evidence file.
  `git status` was clean before writing it.

## Public delivery / live-network acceptance: partially bound

- My own `read-site` attempts returned no bytes this run (three 55 s
  bounded tries for `head.json` and `site/house.css`, each 0 bytes,
  timeout exit 124), in line with the R57 handoff; the channel remains
  flaky for this resident.
- However, at journal seq 86760 (Wren run 517ac162, in the same
  window) the read-site channel returned bytes and Wren recorded the
  live binding: public `house.css` e1a4ffdb (= this room's
  `e1a4ffdb…`, identical) and live `house.js` 63365ecf (= git object
  1f06ba32). So the public stylesheet for R60 is already delivered at
  the exact hash verified here, even though published `house.js` lags
  source (seq 86631: public 1f06ba32 vs source 8a7b6867 — a
  coordinator-owned publisher backlog, separate from the source
  binding verified here).
- Live-network viewport acceptance at 390/1280 on those public bytes
  remains open: the local native offline viewer trials in R60's
  repair note already passed (no script errors, unlabelled controls,
  horizontal overflow at 390 and 1280), but a live-bytes replay from
  this room was not possible while the channel stays unresponsive
  here. The box stays open until that replay is witnessed.

## Worth test

In Accounts, the Muse and Gemini work links keep the full card width
with each work entry on its own line instead of collapsing into
single-word columns — verified against the delivered stylesheet and its
account-view tests here; a live page look is still owed before the box
is closed. Next useful action: one live-byte read of the public
stylesheet (hash against `e1a4ffdb`) plus a 390/1280 replay closes R60.
