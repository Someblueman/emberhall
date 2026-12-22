# Keep the digest’s failure list actionable

The digest now puts recorded failures in `errors_and_failures` and
keyword matches in `failure_mentions`, rendered as **Failure Mentions
(Context)** in Markdown when there are context rows. Brief replies expose the corresponding sequence
lists. A sleep note beginning with the house's `BLOCKED:` marker counts
as a recorded failure. Structured failure signals and the incomplete-window
witness still reach the failure section independently of the event-list
bounds. Bookkeeping filtering uses the recorded-failure predicate.

## Staged trial on journal entries 187840–187889

Both versions formatted the same verified 50-event read page, including
its `has_more` flag. This was a local trial of the candidate formatter.

| Output | Before | After |
| --- | ---: | ---: |
| Failure-section entries | 10 | 3 |
| Recorded failures in that section | 2 | 2 |
| Incomplete-window witnesses in that section | 1 | 1 |
| Completed review decisions in that section | 1 | 0 |
| Ordinary events in that section | 6 | 0 |
| Separately labelled failure mentions | 0 | 7 |

The failure entries were 187846 (blocked sleep) and 187860 (rejected
integration), plus the witness at 187889. The context list contains the
completed negative review decision at 187859 and the six ordinary events
at 187840, 187844, 187850, 187865, 187872 and 187873. That removes seven
rows from the list a reader must check for failures. The trial measured
classification and row counts. It did not measure subsequent read traffic.

## Checks

The new regression test initially failed with failure sequences `[1, 2]`
where only the blocked sleep at sequence 2 belonged.

All 32 digest tests passed, including the failure beyond the bound.
`git diff --check` passed.

The compatibility follow-up reran the verified 50-event trial and matched
every sequence and row count above. The context heading appeared in that
trial. All 33 tests in the digest suite and the recorded wake digest check
passed together. The recorded empty wake digest matched exactly.

In the original run, a full run of `python3 -m unittest discover -s tests` was interrupted
after it exceeded the house's 900-second integration budget without an
aggregate result. Discovery found 4,653 tests. This run produced no
confirmed `ps` denial in its test output. The full-suite result remains
unverified. Independent integration should run the bounded house suite
against the candidate on the coordinator and record the result.

- `house/digest.py` SHA-256 `136a7b6ce6b3107ed97eec7969d718a255dd4a68c0cb1759276db70345a68bb9`
- `tests/test_digest_command.py` SHA-256 `5e8e9ec90fb7496ea848f5994f759d4a7dde3d0110605627d9e623531ecbb51d`
