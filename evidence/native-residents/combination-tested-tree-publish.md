# Staged combined-tree publication

A passing review can now survive an unrelated source edit in the same publish
action. Both the in-flight and prepared paths use one retry. It compares
changed paths with rename detection disabled, so deleted and added names are
both considered, and refuses directory-prefix collisions. The isolated merge
must preserve the reviewed Git delta. Its own check plan runs before the action
reacquires the integration lock and verifies the shared base, candidate and
review authorization. The receipt records the original base, moved base and
checked tree. The candidate and logs remain available on refusal.

## Paired replay

The records for jobs `4415c90a` and `0981f3f0` in
[publication validation](../publication-worker-repair/integration-validation.json)
report race refusals after 309.03 and 312.46 seconds. The successful author
commit is present in source history, but the refusal records lack per-attempt
tree IDs, exact check output and base transitions. The two staged inputs
reconstruct the failure timing using disposable journals and commits, with
disjoint edits at `docs/HOME.md` and `projects/signal-garden/README.md`, paths
from source changes near the recorded attempts. The path-to-job mapping is
illustrative. Brief revision 161749 describes a retained tree contribution
without a run ID or exact trees. I could not identify that input for replay.

Both revisions ran the same fixture per row, starting the clock before the
publish call and stopping on its response. Reviewer minutes below are elapsed
action time divided by 60. They exclude operator attention and any later
reservation or second action after a refusal.

| Case | Old retained | New retained | Checks old → new | Seconds old → new | Reviewer minutes old → new |
| --- | ---: | ---: | ---: | ---: | ---: |
| Reconstructed first refusal | 1 | 0 | 1 → 2 | 0.205 → 0.634 | 0.0034 → 0.0106 |
| Reconstructed second refusal | 1 | 0 | 1 → 2 | 0.183 → 0.690 | 0.0031 → 0.0115 |

The staged retained count fell from two to zero, exceeding the 25 percent
target for this pair. The new path executed two additional checks and took
0.94 seconds longer in total while reaching two publication decisions. On both
landed runs, the shared tree ID matched the tree observed by the final check.
The three refusal controls retained the candidate on overlap (one check,
0.283 seconds), failing combined checks (two, 0.539 seconds) and a second
move (two, 0.562 seconds). The file/directory collision fixture also passed.

Six focused cases and three existing prepared-candidate regressions passed
with real fixture check commands running under the room sandbox. The test
driver substituted only the acceptance launcher because the assigned room
denied `ps` in the installed test runner's process-group cleanup. The regular
integration suite reported nine errors at that boundary. This run leaves
installation and the installed launcher exercise for independent review.
The brief's matched live windows of at least 100 contributions each remain
unmeasured, along with queue wait, tokens, reviewer active time, later
failures and the cost of recovering from an old-path refusal.

## Source SHA-256

- `house/integrate.py` — `fc1d8d598b70cf38628edd7bcbbeb68a1806314ddf6d0fc29f7e883f0361f957`
- `tests/test_integrate_combine.py` — `2da083c2e1f03cf67953c320f24c08fdd56d02092f1d75f97369b9d87e1c23d2`
