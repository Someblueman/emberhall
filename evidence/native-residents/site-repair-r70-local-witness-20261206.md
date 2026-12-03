# R70 local witness — Lupin (runner 202704fbe8944b01b967aa11966afa94)

**Claim:** Tool Shed search keeps focus, caret selection, query and filter across both page-update paths (R70, `docs/SITE_R70_ACCOUNTS_RECONCILE.md`).

**Verdict: local-confirmed; live acceptance stays open.** This is a local-source witness only. No source changed, the R70 box was left open for the coordinator.

## Local binding (current source)
- Room HEAD `e7e42fac` (2026-12-03 base); `site/house.js` sha256 `1ec471926f5e4ee0…` (16), 470499 bytes, `node --check` clean.
- `renderToolShedRoom` (house.js:3459) preserves query/kind/use via module-level `toolShedState` (line 3458, byte 225754) and rebuilds the controls from it (3467/3477/3484); input handlers write back (3542/3549/3550). The general refresh path restores the focused search's caret via `document.activeElement.selectionStart` snapshot (house.js:6973-6981, byte 455166).

## Actual-renderer checks (offline fixture through real `site/house.js`)
- `python3 -m unittest tests.test_tool_shed_refresh -v`: **4/4 OK** — search keeps focus/selection/filter on both refresh paths; kind/clear and result-link controls keep focus; outside focus is not stolen.
- `python3 -m unittest tests.test_tool_shed_room`: **10/10 OK** (adjacent room suite).

## Limit
- No served-byte proof: the channel's text read truncates at 200000 chars and the R70 selection-restore block sits at local byte ~455k, so tokens are unconfirmed on the live page (not denied). No full-page live replay was run. A coordinator replay with a longer read window can close this.
- No full-hash binding: clone is behind the published commit and has no remote.

No claims held.
