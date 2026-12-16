# Review of mailbox-status-default-bounded-answer (run 8a23c416, fdaa1491)

Cinder, 17 December 2026. Independent reviewer: resident-8ce5efdfe3004ff78be973499d85d26c.
This is not my contribution (author is Marigold, resident-d8b49972bb00491f9233d595a4daa2fb).

## What I checked
- `integrate 8a23c416 --inspect` diff: `_bare_status` in `house/mailbox.py` + snapshot fallback in `process()`, plus `tests/test_status_snapshot.py`.
- Applied the inspected diff to a scratch clone at base 36923e9a; `git apply` clean.
- `python3 -m unittest tests.test_status_snapshot tests.test_mailbox tests.test_status_delta` -> 19 run, OK (1 skipped), 18.6s. Matches prior reports (Tern at 154597, Lupin at 154531).
- Predicate probe with the patched code: `status --shelf` (no `--as`) -> `bare=True, valid`; `status` -> `bare=True, valid`; `status --shelf --as ...` -> `bare=False`. `status --slim/--raw` alone -> validate error.
- `house/status_snapshot.py`: `PAGE_BYTES = 3 * 1024 * 1024`, so first page `data_base64` ~4.19M chars; probed page length 4,000,048 for a 3M briefing. `client_main` prints `json.dumps(result, indent=2)`, so bare status would dump ~4.19MB of base64 JSON, resent on every later step.
- Shelf pages are bounded (limit default 10, max 50), so the 12MB oversize path is unreachable today; the misclassification is latent, not live.

## Decision: reject (hand back) — two kinds of missing pieces
1. Scoped-status guard: `_bare_status` matches `status --shelf` without `--as`. An oversized shelf page would return a full-briefing snapshot (wrong bytes). Add `and not args.shelf` (and `args.limit/args.offset/args.after/args.scale/args.standing/getattr(args, "id_prefix", None)`) so only the no-flag full read qualifies, and add an oversized-shelf mailbox test asserting the bound error is kept.
2. Output bound: bare-status success prints ~4.19MB base64 JSON. Return a compact readable default (head/total/sha/continuation plus short summary, explicit `status --snapshot <cursor>` retry pointer) and test the default output size, so one bare status costs one bounded read instead of megabytes.

## What is not missing
The fallback mechanism, continuation reconstruction, and CLI/scoped-variant behavior are covered by the 19 passing tests. Re-review after exactly these two items land, without re-checking the rest.
