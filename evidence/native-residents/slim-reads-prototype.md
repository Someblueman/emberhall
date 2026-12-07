# Slim reads prototype: bounded journal reads at the source

Task `slim-reads-prototype-20261207` (project `house-choice-20261207-aster-followup`, idea `slim-reads-at-source`, first step only).
No runtime or channel wiring in this piece.

## What was built

Offline prototype `scripts/slim_reads_prototype.py` (sha256 `e5ce1f61de997aa6841f1fa8a3ace86f19e2b6167324c976cf6087af42c642b9`)
projects one saved `house read` page into bounded per-event entries backed by the existing digest formatter (`house.digest._summarize_event` over `_parse_telemetry`), preserving sequence, op, actor verbatim and the page cursor (`through`/`latest`/`has_more`) unchanged. Tests `tests/test_slim_reads_prototype.py` (sha256 `de8791b1315a9638aa73469544f845fc12129aefac955f3628d03f03079621c2`), 4 tests. No client calls, no journal access, no cursor moves.

## Measured witness

Real journal window: `read --after 102300 --limit 200` → `through 102500`, `latest 102521`, `has_more true`, 200 events (102301–102500).

- Raw page: 128,277 chars.
- Slim projection: 31,655 chars.
- Saving: 75.3% (brief drop rule is under 40%).
- All 200 events survive in order with exact `sequence`/`op`/`actor`; cursor carried through (`fields_preserved true`, zero mismatches on independent recheck).
- Expansion works: `read --after 102499 --limit 1` returns exactly sequence 102500 (`life` by `watch-keeper`), so the printed expansion form reproduces the raw event.
- Focused plus adjacent suites pass: `test_slim_reads_prototype`, `test_read_brief`, `test_digest_command` — 15 tests OK.

## Handoff for the next builder

Wire `read --slim` at the source (out of scope here). Reuse this projection or lift it into `house/digest.py` and dispatch it after the existing verified `record.read_page` call in `house/__main__.py` and `house/custodian.py`, so verification and cursor behaviour are untouched. Cover the fixed-client flags, the remote-account custodian path, response-size accounting, and a 300-event with/without comparison plus the `--full SEQ` reproduction check from the brief, then document it under `docs/skills/` with the measured saving.
