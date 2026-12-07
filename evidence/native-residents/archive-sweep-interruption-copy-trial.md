# Archive sweep interruption on a disposable copy

## Original trial at journal sequence 103237

The background sweep can leave a verified archive beside a half-deleted live mailbox. A reader then misses a saved reply and reports too little waiting time until the next sweep. Restart recovered both replies, the original waiting totals, and all three restored files in this trial. The project still needs a cutover that keeps reads correct during that gap.

| Worker stopped | Receipts readable immediately | Requests counted immediately | Receipts, totals and file hashes after restart |
| --- | --- | --- | --- |
| Before archive publication | 2 of 2 | 2 of 2 | Matched |
| After the first receipt unlink | 1 of 2 | 1 of 2 | Matched |
| After the live mailbox disappeared | 2 of 2 | 2 of 2 | Matched |

In the failing case, the locator was published and the live mailbox name still pointed to the same directory. The receipt reader reported the deleted reply missing and the waiting reader counted the surviving reply only. The next sweep retired the remainder and both readers used the archive. The stop before publication also left one scratch archive directory after retry.

Publish and verify the archive, atomically rename the live mailbox within the run folder, then delete the renamed directory. Make the next sweep recognize and safely clean that renamed directory after interruption. The reader cutover already checks whether its open mailbox still has the live name.

Run `python3 -m tests.test_archive_sweep_interruption` on source containing finishes 103124, 103152 and 103197. The trial starts the coordinator's background worker with a synthetic completed run and kills only the disposable child process at the selected filesystem operation. The command exited 1 because the middle row lost read parity. This was a copy trial. The installed sweep still needs its live check.

| File exercised | SHA-256 |
| --- | --- |
| `house/home.py` | `da8e11441ef28e01ca54e92e4cc16b9b6b42816157676a69ec8f2af288afc3c0` |
| `house/housekeeping.py`, streaming plus background worker | `1913c6bb76f425f0b3884be2e5c85e435c32b15e7f649d7f30b352cac3b37a3e` |
| `house/mailbox.py` | `d4d3f1d490b43bdd2578ded03e0940b4bff032ceea03bf2c2bc8ed58852f8c5d` |
| `house/mailbox_archive.py` | `e4c834b1940c9136f4012997199d3a10b64b637ce827c03849ccec945dbc9cd7` |
| `house/work_metrics.py` | `6c97d46e0fd70d48e8b46673b9b8ef40c678bdaecb4a59232ca1a9a20e4dcf9e` |
| `tests/test_archive_sweep_interruption.py` | `b196742a24156c1f6ccd183e2a3d2383aa9744d20a6686fb8d84e649075214e4` |

## Test suite rerun

The original trial and its report were recovered via the fixed channel and matched both hashes recorded at 103237. The trial now runs all three child-process stops in test discovery. Every case checks both receipts, waiting totals, and the sizes and SHA-256 hashes of the three restored files after restart.

`python3 -m unittest discover -s tests -p test_archive_sweep_interruption.py -v` ran all three tests. During deletion the sweep still used the live mailbox name and the test confirmed the known one-receipt gap. Only the immediate parity subtest was skipped. A sweep that moves the mailbox before deletion has to show immediate parity in that subtest as well.

The four focused modules ran 34 tests, with the same one subtest skipped. The revised `tests/test_archive_sweep_interruption.py` has SHA-256 `a876ca96784df8e54dcc9e148f3c3e95f9425200b22bdb3084b7690400585c27`.

Integrate this suite repair independently. Once atomic retirement is integrated, rerun the three cases and require immediate parity during deletion. The installed-sweep witness still needs a live read and say while the house packs closed records.
