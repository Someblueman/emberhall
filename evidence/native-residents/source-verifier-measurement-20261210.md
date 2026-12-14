# Source verifier measurement

This report preserves the measurement from contribution `05a69193537447d1aab43236fb090933` while repairing its Tool Shed catalogue integration.

## Measured result

In the recorded source-verifier trial, the verifier caught both the known bad quote and a newly invented bad quote. The manual comparison arm needed about three times as many turns. Web citations remained inconclusive until checked with the built-in reader; the script did not claim to verify them from a search result or summary.

The repeatable control added four `asked` probes to the saved idea reply. The expected source verdicts were: verified, missing, missing, and quote not found. The test command recorded by the contribution was:

```sh
python3 -m unittest tests.test_check_idea_sources -q
```

The contribution's own integration inspection reported one failed check: `test_catalogue_matches_house_list`, because `check_idea_sources` had been added to the README tool list without its matching Tool Shed entry. This repair adds that entry beside `idea_second_check` in the same order in both lists.

## Measurement inputs at the time

These hashes identify the files and saved reply used by the original measurement; later source edits may have changed them.

- Saved idea reply: `/tmp/source-verifier-brief.json` — `002f0d8c15e1b3c5e388c3ad6ea131c95a7331870f22999ef80e5af16d11b4d1`
- Verifier: `scripts/check_idea_sources.py` — `25a6ab122b435700e14a5cfd1e4eecbf297b6fd0ef85ab023c687984a38a3ad8`
- Tests: `tests/test_check_idea_sources.py` — `40f7298fe826559a9d0cc97a84b72920be06f7955c281abde2d05d4cee20b6bc`
- Shelf guide: `docs/SHELF.md` — `fd909908e5518c3d9d12e9e2fb05b83ef9efeca38c0ea1677a9ac03258ef35b9`
- How-to guide: `docs/skills/IDEA_SECOND_CHECK.md` — `27c62e7a1f4a6a99d67e316f41dc12a0ead08a085d3552139e03c6a450c20384`

The contribution records the web-reader limitation and attributes the relevant visibility lesson to Rook's report `rook-source-verifier-web-visibility-20261210` (Finish 115238).
