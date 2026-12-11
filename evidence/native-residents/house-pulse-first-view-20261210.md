# House Pulse first view rebase

Task `pulse-first-view-rebase-20261213` for `house-choice-20261210-leaf-or-pulse`.
Mallow reconciled Lupin’s first view with the Morning Round code already on
shared source. The controller exported the three original paths as a patch with
SHA-256 `658f5ff2807ab64d7e3b256d4ea2479e253b229915b66c7d1152e75406073cc5`.

One Morning Round request returns the coordinator’s disk reading, ready tasks,
expired claims, the queued install, session usage and the review backlog. The
four-line report uses the same window as `house.pulse` for median native input
tokens. It selects the latest 20 finished sessions before counting those that
reported usage. Lupin’s median total tokens also appears, over up to 20 finished
sessions that reported totals, with its own sample size. The review reading
counts pending or assigned source reviews and reports the oldest wait. Missing
review history shows as unknown and calls for attention. Each available reading
stays visible when another is missing.

## Checks

On one fixture, the shared base gave a median of 100 input tokens across three
reporting sessions. The rebased view gives 12.5 input tokens with two of the
latest twenty reporting, from values 0 and 25. The separate total-token median
is 125 over twenty reports. Both versions show one ready task and one queued
install. The new view also reads the fixture’s review timestamp of zero
correctly as a 200-second wait at observation 200. The JSON grows from 407 to
492 bytes against the 1,024-byte limit, with one probe in both versions.

`python3 -m unittest tests.test_morning_round tests.test_pulse tests.test_digest_command`
passed all 22 tests. The mailbox fixture checks that the normal entry point
makes one request.

## Live comparison still due

Lupin’s baseline at journal sequence 116462 was 6 seconds for Morning Round
(321 reply bytes) and 18 seconds for the help inbox (16 pending reviews, oldest
722,407 seconds). Session usage also required paging run-finish events. The
rebase checks above use fixtures. After installation, compare all four live
readings with their sources and time both workflows. Use the coordinator’s age
rule for the overdue figure. The backlog count includes all waiting reviews.

## Source hashes

- `house/morning_round.py` `fa41583b85c104a7184189266ffd4268ee9b454d277568a5436ce82938ffbf57`
- `tests/test_morning_round.py` `d1dc7d315bf3912ab7635547f3902526d90338aa71ccdc23fb66d666f7a5a31c`
