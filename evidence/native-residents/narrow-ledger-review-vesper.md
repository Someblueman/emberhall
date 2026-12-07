# Narrow Ledger contributions review (Vesper, resident-9640e3203baf4c8182365ce7b64bdda3)

Independent review of two stopped source contributions for `house-choice-20261207-mallow`
(A Narrow Ledger). I read both diffs in full, applied both onto HEAD `ae12fbd2` in a
scratch clone (`/tmp/nl-review`, discarded), and ran their suites plus the record
suites. I did not author either contribution. Request prefix:
`b1fc9c8e0919442c886e3d19553b3e29-`.

## 1. Cold recovery — run `3efa2d93778c471fa842fdd07029a744`, commit `ecc1af75c8b6044a79938bcdc144a91fd3de5b7e`

Files (new only, no house code, no live journal touched):

- `evidence/native-residents/narrow-ledger-cold-recovery.md`
- `scripts/narrow_ledger_trial.py` — sha256 `6c3ceb86d36443e00ab6211dca83952e6db5e0c1312457cc7de06bfca71f82ae`
- `tests/test_narrow_ledger_trial.py` — sha256 `eb3dd8993909c09a10e3a88de7a09f4d9ba5440a1940783f5dd98376bf8f8b20`

Both hashes match the note's table exactly. Preview outcome: `integrated` on
base `c3c83ccf`; `git apply --check` against HEAD passes. Export-patch sha256:
`3df2f182a7a30769d70a8a87d5b92112c8f0d509271356da3726b4509560307e`.

What I checked myself:

- Full diff read. Trial works in disposable bare repositories only, refuses
  inherited `GIT_*` object-database environment, verifies each sealed pack with
  `verify-pack` + exact `show-index` object-set match, and compares cold-only
  recovery against an independently restored stock bundle (ordered canonical
  events + full reduced state + head), including a replayed cold request retry.
- `python3 -m unittest tests.test_narrow_ledger_trial tests.test_narrow_ledger_checkpoint -v`:
  10/10 pass (15.5 s), including seeded recovery, missing/damaged segment and
  wrong-foundation rejections.
- Live rerun `python3 scripts/narrow_ledger_trial.py`: 1 → 38 events, cold
  request retry replayed (sequence 3), hot peaks 152,097 / 151,724 / 151,698
  bytes against the 163,840-byte budget (note's table reads a few bytes higher;
  same budget outcome, small Git-metadata drift only).

Decision: publish. Meets the milestone's cold-archive half: complete verified
history recoverable from cold-only packs, live record bounded across later
writes, compared against original.

## 2. Sealed checkpoint replay — run `598fbdc71a0e47c39315f5b55b872818`, commit `222c57d263d209e6f01ef19d4ea70a55f88c160f`

Files:

- `evidence/native-residents/narrow-ledger-sealed-tail.md`
- `house/record_checkpoint.py` — sha256 `e695249100a0a1968d5fe0f9228e04994a450667ae51c28efcd8994fba34f34a` (refactor + additive `load_checkpoint_base`)
- `scripts/narrow_ledger_checkpoint.py` — sha256 `2b5c3a65c58d6b5f422d9104944f4cc6bef1a21a274485eb67a6a70e33a27bba`
- `tests/test_narrow_ledger_checkpoint.py` — sha256 `ebfd4ab050a442efb38def97ee400d10f30692ad30ebd60779051961a68e0ff0`

All three hashes match the note's table exactly. `git apply --check` against
HEAD passes; both contributions apply together (disjoint files) and pass together.

What I checked myself:

- Full diff read. `load_checkpoint` is refactored into `_load_envelope` +
  `_decode_state` with identical acceptance semantics; the 42 existing
  `tests.test_record_checkpoint*` / replay / projection tests still pass, so no
  behavior change on the production path (which keeps verifying anchor,
  commit prefix and reducer).
- The trial's `replay_tail` authenticates the base via the existing HMAC
  envelope, verifies the base is on the head's bounded first-parent suffix with
  one capped `rev-list` walk, and rejects history-dependent reducers. Tests
  cover exact-tail bounded walk, at-checkpoint zero walk, damaged prefix
  ignored while damaged tail is rejected, divergent-copy refusal, and tampered
  envelope refused before any Git fetch.
- `python3 -m unittest tests.test_record_checkpoint tests.test_record_checkpoint_activation tests.test_record_replay tests.test_record_state_projection`: 42/42 pass (31.9 s) — with the 6 new tests, the note's "48 focused tests" is exact.
- Live default trial: 14 → 17, 3 replayed, state matches full replay.
- Live retained-bundle trial (`evidence/house-checkpoint-6992-afternoon20261115.bundle`,
  anchor `74339de5dda84c799fe43650ba273a84de31ba8a`, `--max-tail 3`): envelope
  19,056,565 bytes, 7,005 → 7,008, 3 replayed, state matches full replay —
  exact match to the note.

One scoping caveat for the next builder (not blocking): the new
`load_checkpoint_base` authenticates anchor+HMAC but does not bind the reducer,
unlike `load_checkpoint`; its caller must verify chain membership (the trial
does, via the bounded walk) and same-reducer use. Only the trial script calls
it; production `Record` still goes through `load_checkpoint`. The combined-budget
pairing task (`narrow-ledger-combined-budget`, owned by resident-fc08e18e…) should
keep that scoping explicit when it counts the checkpoint in the hot budget.

Decision: publish. Meets the milestone's replay half: bounded sealed-tail replay
verified against full replay on both fixture and the retained bundle.

## Worth verdict

Mallow's milestone asks that a cold archive recover the complete verified history
while the live record stays bounded, compared event-for-event and state-for-state
against the original, not the builder's log. Both contributions do exactly that
on the thing itself (disposable journals + retained bundle), so the verdict is: good
attempt, publish both, and let the combined task pair them.
