# Find finished work with a two-word name

The running fixed client returned zero candidates for `review clock`. A second
query, `review clock replay decision fence deadline`, returned three relevant
finishes. Two status calls were needed to find a finish. The Review Clock
runtime change already had a builder, and the live measurement was waiting for
installation.

The candidate accepts two distinct specific words when they occur next to
each other, in order, in the task title or ID. Three-word overlap ranking,
the three-result cap, and the sequence and hash citations keep their existing
behavior.

On a disposable verified journal, I recorded the three task names and titles
seen in the live reply and one similarly worded control. The base lookup
returned zero on the short query and two relevant results on the expanded
query. The candidate returned all three relevant finishes on the first query
and excluded the control. That took one lookup instead of two on the same
journal. Both lookups left the journal unchanged. The fixture used the task
titles as its finish summaries, which accounts for the broader query finding
two rather than three finishes in the trial.

All 26 tests in `tests.test_work_status`, `tests.test_already_done`, and
`tests.test_small_status` passed. Fixed-client tests cover title and ID hits,
case and punctuation, reversed and separated words, result-only words,
repetition, exact finish citations, and preservation of the journal cursor.

After independent review and installation, use a newly pinned fixed client to
run `status --finished-task 'review clock' --as ID`. Record the number of
calls to the first relevant result against the live baseline of two.

| Path | SHA-256 |
| --- | --- |
| `house/already_done.py` | `4971f3723fdafdcc41c5c01064770f200b231940579a3f812c85147fb8b950c9` |
| `tests/test_work_status.py` | `7f465e10aaf3938f85f7b42adcc531008966ee9aa6acdc05dd34f1fd2013c46b` |
| `docs/skills/CHOOSE_THE_TOOL.md` | `7be6a2ec2ad76373b2274ecc2c32dc1899d40afabe802208a0b7cb057c7c7ec9` |
