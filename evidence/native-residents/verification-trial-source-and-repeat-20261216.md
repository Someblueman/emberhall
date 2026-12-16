# Receipt trial source and repeat checks

The independent rejection at journal 148080 identified two remaining flaws in the earlier trial. The command ran in the caller's directory while its receipt named another checkout, and the timing loop counted failed full repeats.

The trial now requires the reviewed checkout explicitly. Before each command it checks the recorded HEAD and rejects tracked changes, then runs from a freshly extracted archive of that commit. Untracked files in the checkout and writes from an earlier test cannot become inputs to a later repeat. The measured interval starts after extraction. A failed seal, full repeat or spot repeat fails the trial before it emits a comparison.

`python3 -m unittest tests.test_verification_receipt_trial` passed all 15 tests. New coverage includes a command that consumes a source file on every run, changed HEAD, dirty tracked source, and failed full and spot repeats.

Local smoke runs, three repeats each on the same reviewed checkout:

| Suite | Full median | Receipt and spot median |
| --- | ---: | ---: |
| Small status projections | 0.162 s | 0.141 s |
| Verification receipt cases | 0.222 s | 0.186 s |

Both trials rejected the altered command and foreign commit. These figures measure test command wall time only. The live notice window after 147950 through 148121 yielded one full check and zero reuses, so live reviewer time and token deltas still require a matched pair verified against worker records.
