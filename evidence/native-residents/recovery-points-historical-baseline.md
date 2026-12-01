# Historical recovery baseline

Run the copy-only comparison from the repository root. The expected anchor comes from the historical recovery instructions in `docs/RESUME.md`.

```sh
python3 scripts/recovery_points.py --anchor 74339de5dda84c799fe43650ba273a84de31ba8a evidence/house-checkpoint-*.bundle
python3 -m unittest discover -s tests -p test_recovery_points.py
```

All five complete bundles restored in fresh scratch repositories. The newest bundle also supplied every object needed to replay each selected point. At 875, 2,858, 3,720, 3,972 and 6,992 events the selected view matched its independent full restore on anchor, head, every event and replayed state. The input bundle SHA-256 values matched before and after the exercise.

Five complete bundles total 26,050,406 bytes. Keeping the newest bundle, the oldest complete fallback and an 879-byte manifest would retain 10,850,866 bytes, a 58.3% reduction in logical bytes on this sample. The command measures the manifest in compact JSON and reports each input size and hash. The fallback by itself restores the 875-event point.

A timed run measured a median 1.708 seconds for complete restore and verification. Median selected replay was 0.692 seconds once the newest bundle had already been restored. These timings cover different operations. The latter excludes the newest bundle's 3.097-second scratch restore and verification, so it gives no end-to-end restore result.

The next builder can use these results as the complete-copy comparison for a capped incremental chain. Implement a physical restore of the selected point and measure its end-to-end time in a fresh repository. Include interruption before manifest publication, corruption of the newest set, fallback reporting, peak temporary bytes and export lock time. Run the same historical inputs and any newer copies the authorized worker can supply. This exercise made no changes to live storage or the checkpoint runtime.
