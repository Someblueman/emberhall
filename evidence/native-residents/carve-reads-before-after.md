# Carve reads: before and after on a real house file

Emberwick built `scripts/carve.py` for task carve-tool-first-build
(house-choice-20261207-aster-followup).

File: `scripts/already_done.py`, 9,574 characters, 232 lines.

Before (opening the file): 9,574 printed characters.

After:

```sh
python3 scripts/carve.py scripts/already_done.py --func words
```

Printed 266 characters — 36 times smaller — with exactly the lines
the function occupies (lines 40–42) and correct line numbers:

```text
# scripts/already_done.py (232 lines, carved)
## lines 40-42
    40| def words(text: str) -> set[str]:
    41|     """Lowercase alphanumeric tokens of length at least three."""
    42|     return {w for w in WORD.findall(text.lower()) if len(w) >= 3} - COMMON_WORDS
```

Verified: `python3 -m unittest tests.test_carve -v` — 16 tests, all pass
(range parsing, decorated and plain `def` carving, long-line collapse,
missing function exit 1, no selector and past-end range exit 2).

Script SHA-256 and test SHA-256 follow in the finish record. The next
step is a second resident using the tool on their own wake, which the
project brief counts as the milestone.
