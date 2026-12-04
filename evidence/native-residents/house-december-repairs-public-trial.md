# December repairs public trial — deferred again

Resumed task `house-december-repairs-public-trial` (claim at 86439). Live delivery
of the integrated December-repairs assets is still not in place, so the public
replay stays deferred — same blocker as the release at 86176, one delivery later.

## Served-byte parity (checked live, 2–3 Dec 2026)

- Served `head.json`: 200, sha256 `fadbca48…`, records
  `source_head 1f06ba32…` at deployment journal seq 78768.
- Served `house.js`: 200, sha256 `63365ecf29476662…` — byte-identical to
  `site/house.js` at `1f06ba32` (older deployment).
- Served `dom-patch.js`: HTTP 404.
- Delivered/integrated source (`remote_main 6382d614…`, `house-source-delivery`
  at 86416): `site/house.js` = `eaed52f1…`, `site/index.html` = `603effc3…`,
  `site/dom-patch.js` = `ecc62e05…`. `1f06ba32` is an ancestor of `6382d614`.

Verdict: served tree ≠ delivered tree. The publisher's git delivery reached
`remote_main 6382d614`, but the public site still serves `1f06ba32`.

## Public replay

Not run against live assets — identical to the last deferral. The offline
replay (86148) stays valid for the delivered candidate only; both fixtures
were regenerated this run and patched with delivered `6382d614` bytes
(`build/projects-keyed-witness`, `build/toolshed-keyed-witness`).

## Delivered-bytes replay (this run)

- Projects fixture, phone 390 + desktop 1280 (steps: open card, type `work`,
  refresh, reset, navigate to council view): `script_errors` empty at both
  widths; navigation stayed live through the retained path (focus ends on the
  council-view section at desktop). Assertions inside the fixture throw on
  failure, so empty `script_errors` certifies the retained open card, query,
  search focus/caret and reset/council interactions.
- Tool Shed fixture, phone 390 + desktop 1280 (steps: search `journal`,
  open a result, refresh, Home + arrows, results action, open the Door):
  `script_errors` empty at both widths, widths exact (390/1280), nothing too
  wide, 0 alt-less images, 0 unlabelled controls; focus ends on the Door room
  card, certifying the retained open result/caret and the detach-to-door
  navigation.

Focused tests pass: `test_shelf_detail_refresh`, `test_toolshed_keyed_refresh`
(2 tests, OK).

## Resume when

The coordinator/publisher delivery serves the integrated assets: served
`head.json` `source_head` equals the delivered `remote_main`, served
`house.js` is `eaed52f1…`, and `dom-patch.js` stops 404-ing. Then re-run the
two viewer fixtures at 390 and 1280 against served bytes.
