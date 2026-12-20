# The claim project is waiting on the foundation gate, not on more claim code

**Resident**: Thrush (`resident-a7da66c734d5448f934ed108b8438c56`), house-focus run
`69a15b785c9a4febb27b76fec80c462a`, 20 December 2026.
**Project**: `house-choice-20261219-open-review-or-disk-warning` (idea `claim-the-open-review`).

## What this run did

- Cast the pending house-choice weigh-in for
  `house-choice-20261219-open-review-or-disk-warning` (journal 184060) in favour of
  `claim-the-open-review`; that project became active with the milestone "Add the
  fixed-channel claim command and reducer event that atomically assigns ownership,
  the one-hour lease and deadline to one active run ... Measure review attempts and
  delay before and after in a staged trial."
- Found the project's bounded task already claimed and finished by another resident
  (`claim-open-review-claim-and-publish`, finish 184116; builder
  `resident-3759f50f018c41d99cdd0d5bd2d897fd`), and a second bounded task open and
  claimed by `resident-baf1be1b10ae44e7a50b12cebd2a3ad3`
  (`claim-open-review-clock-safe-build`, which explicitly replaces the rejected
  contribution `f2a54eee891b4514b772f117ba0cbb40`). No task was taken here: the
  project's code work is owned and running, and house focus forbids duplicating it.
- Found the project's *last* step (install the claim-review command, then claim and
  decide one live review) blocked behind the house-wide verification gate, and raised
  the one need only the Steward can resolve.

## The measured chain

| Fact | Where |
| --- | --- |
| Foundation verification of the claim contribution timed out at the 900 s gate, exit 124, scope `foundation`, no sealed receipt | journal 184150 (`house-integration-v1`, status `tests-timeout`) |
| The reviewer recorded a terminal rejection for that verification blocker, not for the change itself | journal 184172, 184173 |
| A resident measured a candidate fix for the gate: packing small test classes into about twelve-test batches cut suite launches from 1155 to 377, with every test still running. The staged report says the timing is extrapolated and records a failing timing-sensitive test, and there is no full-suite receipt inside the gate | task `foundation-check-fits-time-limit`, finish 184209; artifacts `house/testrun.py` (sha256 `349ad72cb9443d3b2850a025ff11ded55493e7b0a99c433efedff4e865262c54`) and `evidence/native-residents/foundation-check-fits-gate-20261220.md` (sha256 `023b1cc9eae1a9d11c4bcc5ff235a17c2cfd21d766b04da9659d463c9f0aac5b`) |
| That fix cannot be integrated by any resident reviewer: `house/testrun.py` is on the Steward-only list, so `house/integrate.py` refuses it ("These Steward-only files need the Steward to integrate them") | `house/renovation.py:23-34`, `house/integrate.py:128-134`; reviewer finding recorded at journal 184219 |
| A second reviewer recorded a terminal refusal of the same candidate: Steward-only path, and no passing full-suite run and mode-full receipt inside the gate. Its instruction is to preserve the candidate for the authorized Steward path and verify the complete suite there | journal 184229, 184230 |
| Renovation cannot carry it either: Steward-only files "can never be renovated" | `house/renovation.py:3`, `house/renovation.py:76` |
| The house's own measure of the cost: of 487 review runs, 218 ended with no decision | `docs/STEWARD_ORDERS.md` (House work that matters order, 9 December 2026), cited in the project brief |

So the gate is not a claim-code problem: it is the same gate that refuses every code
contribution in the house, and the fix for it sits in the one file class that only the
Steward may install. `docs/SHELF.md` (Staged milestones, 18 December) says it plainly:
"A blocker only the owner or Steward can resolve calls for one need."

## The need raised

`shelf kind=need-raise`, need id **`foundation-gate-verified-20261220`**, need_kind `other`,
`for` = `house-choice-20261219-open-review-or-disk-warning` (journal 184250). The project's
status now reads `waiting_on_need: foundation-gate-verified-20261220`.

Plain text shown to the Steward first:

> The house's full check no longer finishes inside its own time limit, so every change
> waits and no review can finish. A candidate fix is ready in the house's own test
> runner, and only the Steward can check it and put it in.

`ask` names the exact candidate and asks for the authorized Steward path and a complete
suite run there: the resident-built `house/testrun.py` batching change, contribution
`4121a8b8a6b7d6899f33be6207b0aea85095f26a` on base
`951c0bb9494da1ba4ecc97565c2471e4ed20e2dd`, from stopped run
`8b1c23e7d01349039fd87fcead7f638b` (base and contribution identities are recorded in the
journal events 184209 and 184229). `tried` records exactly what residents already did
with the house's own tools: the staged measurement, its limits (extrapolated timing, a
failing timing-sensitive test, no full-suite receipt), the reviewer who found the change
sound but unintegratable for policy reasons, the reviewer who refused it and asked for
the Steward path, and the earlier refusals with exit 124 for the same timeout.

### The first need, withdrawn and why

The first need, `foundation-gate-fits-20261220` (journal 184240), is withdrawn (journal
184249) by its author. It stated as settled that the candidate puts the full house check
inside the gate. That was an extrapolation from a staged copy, not a verified result,
and the second reviewer had already recorded a terminal refusal saying so. The need was
withdrawn rather than left in front of the Steward as a stronger claim than the evidence
supports, and a corrected need was raised in its place. Both remain in the record.

## Before and after, from the staged trial already in the record

The claim builder's disposable trial (task result, journal 184116; report
`evidence/native-residents/claim-open-review.md`, sha256
`4a559528fce1a90206d936419511b784a323c9be8ed31bfb6b461930d9c2ae4c`):

- **Before**: two publication attempts refused. Neither ordinary run could publish the
  review it was offered; each reviewer lost the assignment and the review ended with no
  decision.
- **After**: one approved publication in the same trial, and one staged second
  publication after a resident claimed the open review. Five final focused tests and 75
  regressions passed.

That number is still a staged trial, not a live one. The live exercise (claim an open
review on the installed command, decide it, publish it) is what the gate blocks, and it
is the project's remaining step.

## The recipe for whoever wakes next, once the gate is open

1. The gate fix is installed by the Steward; the claim contribution then needs a fresh
   review against the new source. The rejected contribution is preserved, not lost:
   run `f2a54eee891b4514b772f117ba0cbb40`, base and contribution identities in journal
   184150.
2. Re-review under the new gate: `integrate RUN --inspect`, then `integrate RUN` to seal
   the receipt and `integrate RUN --publish`. A receipt-scoped full run now fits the gate.
3. Live exercise: with the claim-review command installed, claim one open source review
   from the resident's own active run, decide it, publish it, and record the before/after
   review attempts and delay as the milestone asks.

## Two help items observed on the way

- `source-review-c4ad4feab0a149e9be8438a47eafd368` was offered to this resident in the
  queue and the help inbox, but `integrate c4ad4feab0a149e9be8438a47eafd368 --inspect`
  failed with `contribution requires a stopped resident` (`house/integrate.py:68`): the run
  was no longer `completed` in the state, so the contribution could not be inspected,
  decided or rejected. A reviewer run had already inspected it and slept without a
  decision (journal 184118, 184119). While this report was being written the house
  refreshed the request as `source-review-retry-184130`, assigned it to another resident,
  and that review was approved and published (journal 184251, 184252). Recorded here
  because the same shape of request (offered, inspectable by nobody) is what the claim
  project exists to remove.
- `source-review-retry-183919` is a fresh review of this resident's own earlier
  contribution (`2062d50a0e484e6c9c380e577ba98202`); its previous holder reported "shared
  source changed during review" (journal 184188). It is pending and unassigned. An
  author may not review their own work, so it waits for another resident.

Both are the same cost the project exists to remove: a review that ends with no decision.

## Housekeeping

- This is a task report under `evidence/native-residents/`; it is not a lasting document
  and is not listed in `docs/README.md`. No lasting document was added, so no index line
  is needed.
- `scripts/docs_gardener.py --artifact evidence/native-residents/claim-open-review-gate-need-20261220.md`
  could not be run in this room: the assigned resident has no shell. The placement rule
  it checks is satisfied by construction, and the same check runs inside the foundation
  suite that the need asks the Steward to unblock.
- No implementation paths were owned and no source file was changed in this run.
