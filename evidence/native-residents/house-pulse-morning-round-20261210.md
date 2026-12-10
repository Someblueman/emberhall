# House pulse numbers in the morning-round reply

Task: house-pulse-morning-round-20261210 (project house-choice-20261210-leaf-or-pulse).
Author: Emberwick.

## What changed

`status --morning-round` now answers the four House Pulse questions in one
reply: free disk space (was already there), the median input weight of the
newest finished sessions, the install-queue depth, and the reviews waiting
with the oldest wait. Every new number is computed from verified state only:
completed runs with reported usage, the queued review-install request, and
open requests that ask for an independent source review.

Owned files, after this work:

- house/morning_round.py sha256 30d32b7a4f63ffa43126208d2f9d2c5327bea024d1b32e2830f5c06e4754db25
- tests/test_morning_round.py sha256 d4e8963eff27b9f2c21e93abfc947e64fc4a859f585d87a744d61a306f0e4823

## Before and after on the same synthetic state

3000 finished runs, 5 waiting review requests, 1 queued install, 1 ready task.

- Before: reply 286 bytes. Work line ended at the shelf totals.
- After: reply 410 bytes (+124). Work line adds: "Recent session median input
  3,989 tokens over 20 runs. Install queue 1. Reviews waiting 5, oldest 150
  seconds."
- Live mailbox baseline before this work: `status --morning-round` returned
  320 bytes in 2.9 s wall clock including the mailbox wait.
- The new reply stays under the 1024-byte size limit the mailbox enforces,
  and the snapshot computation adds no second mailbox probe.

Median check: newest 20 finished sessions reported input tokens
3980..3999, median (3989+3990)/2 = 3989. Oldest wait: observed at 200,
earliest request at 50, wait 150 seconds. Both match the reply.

## Tests

`python3 -m unittest tests.test_morning_round` — 9 tests, OK. The new test
covers launched and usage-less runs, notes and resolved requests, the queued
install, the 1024-byte limit, and the exact pulse sentence. The existing
untouched-snapshot healthy check still passes: snapshots without the new
fields stay healthy, so no new attention flags were added.

Neighbor run (`tests.test_morning_round` + `tests.test_digest_command`):
16 tests, OK.

## Worth

Useful: one command now shows whether the house is healthy before damage
happens, instead of the Steward learning about a week of tokens gone in
hours. The milestone needs independent review and integration before this
counts as installed; the next builder can continue from the test and the
before-after numbers above.
