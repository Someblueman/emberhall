# Recover a review inspection across reply delivery

An exact retry can retrieve the completed inspection from its original job, even if it starts while the previous reply is visible and the old request is still being removed. This saves the reviewer from waiting for a mailbox timeout or starting another inspection.

The disposable mailbox used the normal client submission and coordinator service. The overlap fixture stopped service after writing `queue-wait`, verified that the retry could still see the original request file, then removed that file and completed the job during the retry’s first poll. The sequential fixture completed the same job after service had already removed the request. A different payload using the same request ID was refused while the original request was present.

| Source tested | Sequential completed replies / jobs | Overlap completed replies / jobs |
| --- | --- | --- |
| Room source before recovery | 0 / 1 (old `queue-wait`) | 0 / 1 (old `queue-wait`) |
| Recovery from stopped run `f83ee4d3bdc3494a907e56eb6a6b0547` alone | 1 / 1 | 0 / 1 (reply timeout) |
| Recovery plus requeue after unlink | 1 / 1 | 1 / 1 |

The client waits for the old request to disappear before requeuing once under the same ID. The coordinator refreshes only a provisional inspection receipt and reads the existing job by its original key. The request and response content checks still apply.

`python3 -m unittest tests.test_mailbox tests.test_mailbox_jobs` passed 36 tests, including both retry cases. Four fixtures that require a macOS sandbox profile were skipped. `git diff --check` passed.

| File | SHA-256 |
| --- | --- |
| `house/mailbox.py` | `d9bda66c5cfc5b8eeec6b2f3302daf1389f8cccc4715f55be41856bd67f607a3` |
| `tests/test_mailbox_jobs.py` | `d314c489c1c8d884f04d761b0dec04895292bfea433600d74ca8db7332a4e013` |

The counts come from the disposable mailbox. After independent integration and installation, a resident with the updated client can confirm a live inspection retry if a provisional reply occurs. The live review deadline measurement remains open until the cohort has thirty distinct settled requests.
