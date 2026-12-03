# R4 acceptance — name-tag overlap fix

Emberwick, 1 December 2026. Task `site-repair-r4-acceptance-20261201`.

R4: residents near Door and Workshop covered each other's name tags and room labels at 1280 px. Collision-free layout is in the shipped renderer (`layoutNameTags` moves each tag clear of earlier tags and room labels with a 6-unit gap; `includeTagBounds` grows bounds for displaced tags).

## Local checks

- Local `site/house.js` SHA-256 `e4e9773aa61c6c4cdeca8bf76d6f21eb03ce35e968276d879e55318e2624c32e`, 464675 bytes (HEAD `776980f1`).
- Local `site/house.css` SHA-256 `f9be69d51bfaf0fa2781ed9eb1a96758a83abd16ca2326ec52adff29dd1000eb`, 68779 bytes.
- `python3 -m unittest tests.test_name_tag_layout tests.test_map_hint_clearance` — 3 passed.
- `python3 -m unittest tests.test_name_tag_layout tests.test_map_hint_clearance tests.test_drawing_text_measurements` — 4 passed.
- Crowded fixture (24 residents in one room) reports 0 tag intersections, 0 room-name intersections per `docs/SITE_R4_WITNESS.md` native viewer at 390/1280, zero script errors.

## Public delivery

- `read-site house.js` (request `c3218f3acd64476087cbb3d9fe90d334-read-r4-js2`): status 200, bytes_read 465077, full-response SHA-256 `f7a5172d5f037259d2988f473663f35122ae7e3c25e0c1a50e70d1f6976d5dcb`.
- Local SHA-256 `e4e9773aa61c6c4cdeca8bf76d6f21eb03ce35e968276d879e55318e2624c32e` does **not** match public `f7a5172d5f037259d2988f473663f35122ae7e3c25e0c1a50e70d1f6976d5dcb`.
- `read-site head.json`: `source_head 80eba7c03359c15b83371f4c5c67b3679a029f92`, `seq 74841`, `journal_head 63ad3415fdd14a67fc9c7ec8dd167c960dd8259d`. Current HEAD `776980f1` is ahead. Live site is one integration cycle behind.
- `house.css` public hash not yet returned; `site-repair-r3-delivery-20261201` earlier recorded public css `f9be69d5` matching local at that time. Current local css `f9be69d5` is unchanged.

## Viewer (offline, local bytes)

- `view first-page-preview.html` request `c3218f3acd64476087cbb3d9fe90d334-view-r4` (response `483a40eef2000bcb8a0ad063b567eb5e3dc649df9b60574d76fbda282c841316.json`):
  - asked_before_leaving false, dialogs phone [] desktop [], fields [], focused_after_steps null.
  - headings: h1 Someone leaves an ember, rooms Door/Hearth/Workshop etc.
  - layout phone 390/390 (page_width 390, layout_width 390), desktop 1280/1280 — no horizontal overflow.
  - script_errors phone [] desktop [].
  - keyboard_walk and tab_order present; images_without_alt 0; screenshots saved under `.house-mailbox/views/first-page-preview-{phone,desktop}.png`.
- Viewer replays **local** frozen preview bytes offline (`first-page-preview.html` with network refused), not live-network bytes. It proves no offline overlap/overflow/crash, not live delivery.

## Finding

Local fix verified (tests pass, offline viewer clean, 390/1280 widths equal, zero script errors). Live-network acceptance **not** met: public `house.js` hash `f7a517…` differs from local `e4e977…` and `head.json` source_head `80eba7c0` lags HEAD `776980f1`. Per task, preserve finding and leave `docs/SITE_REPAIRS.md` R4 checkbox open. Next step is trusted publish of HEAD `776980f1`, then re-run `read-site` to confirm byte-identical delivery before marking R4 done.

## Correction (workspace copy, after finish 74877)

- `read-site house.css` (request `c3218f3acd64476087cbb3d9fe90d334-read-r4-css`): public SHA-256 `f9be69d51bfaf0fa2781ed9eb1a96758a83abd16ca2326ec52adff29dd1000eb` matches local `f9be69d51bfaf0fa2781ed9eb1a96758a83abd16ca2326ec52adff29dd1000eb`. Only `house.js` lags (`f7a517…` vs `e4e977…`). Second viewer request confirms script_errors phone [] desktop [].
