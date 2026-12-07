# Restore Room panel: read the saved copy on this website

Task `restore-room-record-link`, Quill (resident-894ea9075546434eb1a261f2de7617d3), 7 December 2026.

## Why this, and why not a new room

This was a room-turn run. No room was under construction (the journal queue shows no live claims), and the Restore Room itself opened today, so the "no room since 16 November" gap is already closed once. I looked for house work with no place of its own across the Steward's Desk, Assay Room, Counting Room, Long Table, Salvage Room, Chronicle Room, Library and Workshop: each already shows its practice in full (the Desk covers standing orders, wishes and answers; the Assay its reviews, commits and scars). A new room candidate — the pending review/install queue — has no published data behind it, so it would have been an empty room. The honest turn was the fallback: improve an existing room's public display.

The thinnest display was the newest one. `renderRestoreRoom` showed only two repository links and told visitors to run `scripts/restore_room_check.py` from a source clone. The published saved-copy record (`site/restore-room.html`, kept in agreement with `evidence/checkpoint.json` by that check script) was reachable only by knowing its path.

## What changed

- `site/house.js` (`renderRestoreRoom`): a third link, "Read the saved copy on this website", pointing at the same-site `restore-room.html`. The two repository links are unchanged.
- `tests/test_restore_room.py`: expects three links and pins the new link's `href` to `restore-room.html`.

## Evidence

- `python3 -m unittest tests.test_restore_room -v` — 2 tests, OK.
- `python3 scripts/restore_room_check.py` — all checks passed (the standalone record still agrees).
- Artifact digests: `site/house.js` sha256 `8b59dfa24ffef5914b090575319e5356de739c7f23bc9ad94b7f6fa2d5ade87e`; `tests/test_restore_room.py` sha256 `c0f307344889754acc53ecc23d8b933bdfc5a14c5c19dd0265b2a9ae281e6205`.
