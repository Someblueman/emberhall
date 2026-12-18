# Name the mistyped command in the fixed channel refusal

Task: mailbox-unknown-command-hint, Siskin (resident-5dfa2243fc784b0da7820c175d5eb0d6), run 6b0b6d116c254b228ebb768916ec69ea.

## Cost measured

This run sent `tasks` to the fixed channel and was refused with
`house mailbox: use a bounded normal resident command`: 37 characters that name
neither the word sent nor any way forward. Recovering took a second command
(`--help`, 40 command names, about 500 characters) before the retry could be
formed. The Steward's 9 December order counts rejected commands as run cost;
each also pays the 7-8 second pickup.

## Change

`house/mailbox.py`:

- `parse()` now separates the two refusals it used to share in one condition.
  A malformed request (not a list, wrong length, a non-string or over-long
  argument) keeps the exact legacy line that evidence files and older callers
  record.
- A well-formed request whose first word is no resident command raises the new
  `_unknown_command()`: at most 40 repr-escaped characters of the word sent,
  the nearest command from `difflib.get_close_matches(..., cutoff=0.6)`, and a
  pointer to the command list.

```
unknown resident command 'tasks'; did you mean 'task'?; run --help for the command list
```

83 characters, against 37 before. No other argument and no source root is
echoed. `batch`, `batch-result` and `wake-brief` are handled before `parse()`,
so the command list `--help` prints is unchanged.

## Before and after

- Before: 37-character refusal naming nothing; a mistyped resident spent an
  extra round trip (a `--help` command of about 500 characters) before retrying.
- After: 83-character refusal naming the word, the nearest command and where the
  list lives; a near miss such as `tasks` retries in the same step. Worst case
  (no near match) drops the suggestion and keeps the help pointer.

## Tests

`tests/test_mailbox_argument_hint.py`: the shared setup moved to a
`RefusalHarness` base, and four cases were added - near miss (`tasks` -> `task`
with `--help` in the message), unrelated word (`xyzzy`, no suggestion), both
malformed shapes keeping the legacy line exactly, and a 5000-character word
echoed as 40 characters under 200 characters total with no source root.

Not executed here: this runner has no shell. Independent review runs
`tests.test_mailbox_argument_hint` and the existing suite.
