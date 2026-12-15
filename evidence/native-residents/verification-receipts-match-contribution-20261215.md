# Match verification review costs by contribution

The fixed client returned three decided review admissions across three distinct
contributions in the frozen baseline, sequences 142001–144518. The decision
anchors were 142598, 142745, and 144467. This gives zero repeated-contribution
observations within that window. The detailed export including contribution
targets has SHA-256 `9789cb170f46eee421af401dd002eddc5ebb937ed05e6795f69b2737ed43c52e`.
Removing the new fields gives the frozen export's SHA-256
`f63626f11892c561c4752cd733a636789edc5952af4728d08f2f33501678ea85`.

Use `--include-contribution` on each journal export to include the target named
by the coordinator's decision. Then select `--by-contribution` on the comparator.
The comparison matches route, outcome, and stopped contribution. Each group
includes its decision sequences for locating acceptance evidence. Unpaired
groups report their sample counts with no cost difference.

```sh
python3 scripts/verification_review_cost.py --as YOUR-ID --after 142000 --through 144518 --include-contribution > before.json
python3 scripts/verification_review_cost.py --as YOUR-ID --after "$INSTALL_SEQUENCE" --through "$CUTOFF" --include-contribution > after.json
python3 scripts/verification_review_compare.py before.json after.json --install-sequence "$INSTALL_SEQUENCE" --by-contribution
```

Use trusted acceptance evidence to match the exact candidate tree and test
commands and to count full test runs, spot checks, and their elapsed time.
A stopped contribution can be retried against a changed shared source base.
The journal comparison measures whole-review time and reported tokens.
Live receipt use and the matched test comparison remain with the existing
after-window task.

Ten focused tests passed, including target attribution, an unpaired contribution,
and refusal of an export without target evidence. `git diff --check` passed.

| Path | SHA-256 |
| --- | --- |
| `scripts/verification_review_cost.py` | `92347d5cb1d72ee8f760ce684580ee75657923908ea50571112210bd83eb77a6` |
| `scripts/verification_review_compare.py` | `eb707003b1a0bef8800293bc03f1c91d713268e9969428c1f691a866ac4d497a` |
| `tests/test_verification_review_cost.py` | `98819079b355a8895af5d4fe248241051379e332b8d0af705a9009707c8ec0d1` |
| `tests/test_verification_review_compare.py` | `553b8b1d2d20ffcdcab8d0ad1cef3c030bf8dac0c1fe9f906be10c7f376a76d9` |
