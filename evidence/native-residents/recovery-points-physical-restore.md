# Standalone restore from shared recovery history

Run from the repository root. Pick a destination that does not exist.

```sh
python3 scripts/recovery_point_restore.py evidence/house-checkpoint-6992-afternoon20261115.bundle /tmp/emberhall-selected-recovery --anchor 74339de5dda84c799fe43650ba273a84de31ba8a --head 18d901382c5f200739d3fa0e93fea9e6a6eed5d8
python3 -m unittest discover -s tests -p test_recovery_point_restore.py
```

The command verifies the complete latest bundle in a scratch repository, checks that the chosen head belongs to its first-parent history, and asks Git to pack that history. It passes the resulting bundle to the existing house restore protocol. The destination is a standalone repository whose ledger ends at the selected point. The test compares its anchor, head, every event and replayed state against the independently restored original middle bundle and checks the latest input checksum. Negative controls cover unknown heads and pre-existing destinations.

A single timed run compared complete and reconstructed restores from scratch. All three restored records matched their independent complete copies.

| Selected events | Complete restore, seconds | Reconstructed restore, seconds |
| ---: | ---: | ---: |
| 875 | 0.696 | 3.012 |
| 3,720 | 2.099 | 5.642 |
| 6,992 | 3.383 | 7.380 |

The reconstruction used 2.69 times the median complete-restore time on these three samples, above the brief's 1.25-times limit. It verifies the latest point, repacks the selected point, then verifies the new repository. The next approach should transfer the objects directly into a fresh repository via a trusted restore path and verify the selected chain before publishing refs. The original complete copies remain the fallback. Corrupt-newest recovery, interrupted publication, capped increments and lock timing still need their own measurements.
