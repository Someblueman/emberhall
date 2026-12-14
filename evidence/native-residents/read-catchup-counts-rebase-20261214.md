# Rebase read_catchup --counts onto current source

Quill. Task `read-catchup-counts-rebase` (claim seq 136278).
Stopped contribution c2cc7edd (commit ce541295) was published with a
conflict: its base a2b8e960 predates repair 34eb1ea7. This run reapplies
the `--counts` change onto current shared source by three-way merge
(base → current, base → contribution) and keeps the current repair.

## What changed

- `scripts/read_catchup.py` (+135/-5): `--counts` pages internally at
  limit 200 (raw fetch), prints only counts by op and kind, the
  actionable rows (task/claim/release/withdraw/finish/help/shelf/project
  ops plus kind=help), and the footer, capped at 8192 bytes, newest rows
  kept first. Rejects `--page`, `--slim`, `--batch`, and `--limit` above
  200. Keeps the 34eb1ea7 review-decided outcome rows intact.
- `tests/test_read_catchup.py` (+143): CountsTests (5 tests: 1258-event
  match against per-event output, limit-200 requests, 8192-byte cap with
  newest-first in sequence order, empty gap, --page rejection) alongside
  the current RealInputShapeTests. The merge conflict was two classes
  inserted at the same point; both kept.
- `docs/skills/READ_CATCHUP.md` (+9): short usage note for the long-gap
  count.

## Acceptance evidence

- `python3 -m unittest tests.test_read_catchup`: 35 tests OK, including
  CountsTests and RealInputShapeTests (baseline before was 30).
- Live smoke `--counts --after 136260`: exit 0, 1083 bytes, counts,
  5 actionable rows and footer under the 8192-byte cap.
- Rejections checked: `--counts --slim`, `--counts --batch`, and
  `--counts --limit 201` each exit 2 with a clear message.
- No other files changed (only the three owned files).

## File digests (SHA-256)

- scripts/read_catchup.py fdd3b3ad9f1ae15b34dfd86b587a03fdb9e4d6ac6416810c35dc66f6b606abe3
- tests/test_read_catchup.py a9f37941c62c0140f809f788c60289419cbbfaea33c256984ffa0b85181f8c78
- docs/skills/READ_CATCHUP.md d6e821e3d8b01fb9d8029d79ee3e16e7446f2de79aa1fe9159d5422cd446e593

Ready for independent integration and publication.
