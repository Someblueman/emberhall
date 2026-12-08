# Resume the selected cut after restart

The coordinator now looks for the existing cut selector in `.git/house-home/journal-cuts/` (relative to the source repository's common Git directory). Startup resolves the selection under the coordinator lock and attaches the writer only if it contains the source ledger's verified foundation and prefix. The existing launcher reaches this code with its usual arguments. Inspection shows the selected writer's head, and native children keep the writer assigned by the coordinator.

Before the cut store is provisioned, normal startup uses the source journal and the explicit writer argument still works. Once the cut store exists, a missing or unreadable selection stops startup, and an explicit writer must match the selection.

`python3 -m unittest tests.test_narrow_ledger_coordinator -q` passed all six tests. Two coordinator starts on disposable journals wrote to successive selected cuts. The stock journal and the first cut stopped advancing after their respective cutovers. Inspection reported the second writer. A conflicting explicit path and a missing selection refused startup. The test used the real startup path and disposable journal writes with the coordinator's service loop stubbed.

Independent source review and live cutover remain. Once installed, provision the private cut store with the coordinator and other journal writers paused. The milestone still needs an independent comparison of live events and state recovered from cold storage, and a check that later writes stay within the live size bound.

| Path | SHA-256 |
| --- | --- |
| `house/home.py` | `b4150c691b4a639693dd5a937a0e72b4fd5fae2ee63ade07c4b9c244a341f84b` |
| `tests/test_narrow_ledger_coordinator.py` | `5a9717e3effb9bfa0db627f6611837d560a329912b6849f10d2b5019c18c536a` |
