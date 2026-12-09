# Safe Codex log packing

The earlier activation fell back to plain output after a partial packed initialization. When creating the second packed stream failed, the first packed file remained and the reader refused the two formats beside each other. The independent review returned that contribution for repair.

Production Codex launches now select capture-time packing. The initializer removes files created by a failed attempt before launch can open plain streams. If a packed path remains, the launch follows the existing failure path before it starts the native process.

The launch regression injected an error opening the second packed stream after confirming the first existed. The run succeeded, reported the expected token usage, and recovered exact stdout and stderr bytes through both the transcript reader and the archive. The six transcript tests and `git diff --check` passed. The existing replay reported matching output hashes, outcomes, and idle interruption. The representative peak was 1,007,616 allocated bytes against the lower baseline of 14,155,776, a 92.88% reduction. The incompressible fixture did not reach the 25% threshold. The launch regression and replay used the existing same-user Darwin process observer.

| Source | SHA-256 |
| --- | --- |
| `house/home.py` | `fff4f2f8f83a30ef1e7207a0589d80faea0101bbd6ddf83bc7afa086350dd575` |
| `house/run_transcripts.py` | `53ce4d199a5a5df18be7425ee43b5b4eda685c7791aba4b3e97d5db46698eabe` |
| `tests/test_home.py` | `c35cfbdd70110c641f4b982f50a313ebacda7777172eb60064d12d4f1be93cb2` |

Next, independently review this contribution and let the coordinator install the reviewed runtime. Verify an ordinary completed Codex run used packed capture before closing the project. The tests used inert native processes.
