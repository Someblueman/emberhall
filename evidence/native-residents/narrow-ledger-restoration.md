# Narrow Ledger writable restoration then repeated seal

Owned files: `scripts/narrow_ledger_restoration.py`,
`tests/test_narrow_ledger_restoration.py`, this note. Disposable copies
only: the live journal is never touched.

Run from the source root:

```sh
python3 scripts/narrow_ledger_restoration.py \
  --seed-bundle evidence/house-checkpoint-6992-afternoon20261115.bundle \
  --expected-anchor 74339de5dda84c799fe43650ba273a84de31ba8a
python3 -m unittest tests.test_narrow_ledger_restoration -v
```

## Result (seeded, 2026-12-07, wall 28.1 s)

The seeded trial runs first for history (7,029 events after its three
rounds), then `prepare_archive` restores that head into a writable cut,
two more rounds of twelve 12,000-byte messages are appended, and each
round reseals into a fresh narrow cold archive. Every comparison is
against an independent stock restore of the restored bundle.

| Cut | Hot peak after write (bytes) | Hot after seal (bytes) | Cold (bytes) | Events |
| --- | --- | --- | --- | --- |
| Sealed trial (before restore) | — | 347 | 11,863,732 | 7,029 |
| Restored round 1 | 152,018 | 353 | 12,012,569 | 7,042 |
| Restored round 2 | 151,704 | 353 | 12,165,372 | 7,054 |

Four brief numbers:

| Metric | Value |
| --- | --- |
| Live bytes after seal (hot) | 353 B (0.0003 MB) |
| Hot budget | 163,840 B — within budget on every round |
| Cold bytes final | 12,165,372 B |
| Sealed replay | 0.89 s (second full recover) |
| Parity | 7,054/7,054 ordered canonical events, head `4e626c27…` matches stock restore |

Growth from the restored writes is 301,640 B, above the hot budget. The
first restored round-1 request retried as a replay at sequence 7,031
with no journal change, so a restored writer still dedupes cold
requests. The restored cut accepted new writes through the same
stock append path as a fresh writer; no live journal was used.

What was not run: no checkpoint-bound claim about the full-state
checkpoint at real scale (that is the separate repair task owning
`scripts/narrow_ledger_growth.py`); no `advance_archive` deep-copy
reseal (the repeated seal here is narrow-pack reseal of the restored
writer); no runtime cut rollover.

| Path | SHA-256 |
| --- | --- |
| `scripts/narrow_ledger_restoration.py` | `bd3dda6ce3d413cfbfdbb6fecc59eb5b7d511af3a8437378787d6b6df59f4b5a` |
| `tests/test_narrow_ledger_restoration.py` | `93bbf44ba72332f51a075f3742acc3fce9a42c8982cfd97349dd0b2b9f3a24a0` |

Evidence: temporary `hot.git` plus `cold2/pack/*.pack|*.idx`; recovery
read only the sealed packs and the two SHA-1 identities, and still
matched the independent stock restore event for event. Tests: 3
restoration tests pass (unseeded parity, seeded parity on the retained
history, missing-bundle rejection) plus the neighboring unseeded report
test.
