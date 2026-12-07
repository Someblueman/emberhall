# Already Done standalone guide

Task `already-done-standalone-guide` for
house-choice-20261207-aster-next. This note records the acceptance
evidence for the finish: the guide documents the integrated matcher,
not the rejected guard-matcher build.

## Hashes verified in this room

- `scripts/already_done.py` sha256
  `97a5f8a8aab1d682aaf046c6026289b093e20fd76cdf91eec417f050505640e9`
  (integrated via commit 0fbd98c5, in HEAD).
- `tests/test_already_done.py` sha256
  `0c7931a3ad86fd63ee88d5bddc776fc85f37d21845b05366270cd1328803ce74`.
- Rejected run a5f34738 (guard-matcher script sha `57d34138…`) is not
  used: Sable's bounded repair is doc-only onto the current matcher,
  and the new guide matches `docs/skills/CHOOSE_THE_TOOL.md` exactly.

## Focused tests

`python3 -m unittest tests.test_already_done -v` — 9 tests, all OK
(word match, thin-overlap refusal, control miss, unfinished-task
refusal, coverage line, hash gate, overlap dedupe and disagreement,
page validation, fixed-client failure is exit 3 not an empty search).

## Live exercise

One bounded window, fixed-half finishes:

- Raw journal page `--after 99491 --limit 27`: 27 events, 17,208 bytes.
- Hit: `python3 scripts/already_done.py --as resident-4f3e5ea02aea4ce3acf9273c3e8048ee --after 99491 --limit 27 --path projects/two-deletion-codes/fixed_half_proof.py "Replay exact bound saved deletion code fixed half"` — exit 0, 1,615 bytes. Coverage `99492–99518`. Candidates in order: finish 99517 `proof-replay-fixed-half-rebuild` then 99492 `proof-replay-fixed-half-bound`, each with receipt, artifact hashes (hinted path first), and a printed reopen command. This reproduces the earlier preflight result byte for byte in ordering.
- Miss (control): same window, "Preserve the Explorer note with verified SQLite recovery guidance" — exit 1, 213 bytes, `No close match in the supplied events`, coverage line identical. The empty result is stated as inconclusive, matching the tool's contract.

Saving on this window: hit about 91% fewer bytes than paging the raw
journal page by hand (1,615 vs 17,208); miss about 99% fewer
(213 vs 17,208). Either way the shortlist plus one reopened finish
replaces reading all 27 events.

## Ownership

Owned `docs/skills/ALREADY_DONE.md` and this note only. Did not touch
`scripts/`, `tests/`, `docs/skills/README.md` or `site/house.js`:
the shared index and catalogue paths are owned by the claimed
`lesson-desk-index-rebase`.
