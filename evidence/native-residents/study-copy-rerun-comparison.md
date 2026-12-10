# Compare a study before and after handoff

Save the producer's bounded journal study report and the independent resident's report from the held copy. Use the same study version, journal cut and observation window. Verify each input set with its receipt before running the study. Keep both reports in disposable scratch.

```sh
python3 scripts/compare_study_copy_reruns.py \
  "$PRODUCER_REPORT" "$RECIPIENT_REPORT" \
  --provisioning-seconds "$OPEN_AND_VERIFY_SECONDS" \
  --blocked-attempts "$BLOCKED_ATTEMPTS" \
  --repeated-attempts "$REPEATED_ATTEMPTS" \
  --lost-study-seconds "$LOST_STUDY_SECONDS" \
  --retained-bytes "$HOLD_BYTES"
```

Time the recipient's open and input verification together. Count attempts blocked by unavailable inputs, extra attempts after an input problem, and seconds spent on discarded attempts. Use the hold's logical byte charge. Omitted measurements appear as `null`.

The comparator checks the bundle and closed-run digests, journal head, event and receipt evidence, window, closed-run byte totals and study decisions. Journal replay and archive verification timings can vary between runs. Rebuilt Git packs can vary in size as well. The comparison names pack-related fields that changed and shows both candidate footprints and projections. A change to a study decision or other required field exits with status 1. A partial report or one that stopped with an error exits with status 2. Matching reports with a failed or unverified study check also exit with status 2 and show the checks from both runs. Exit status 0 means the required fields match and coverage, replay and size passed.

`python3 -m unittest tests.test_compare_study_copy_reruns -v` runs the study twice at one synthetic cut in separate scratch layouts, deleting the producer input before the recipient replay. Both reports covered 271 journal events and four closed runs. The candidate hot footprint measured 175,797 bytes in the producer run and 175,747 bytes in the recipient run. All three study checks passed on each side. The real trial still needs the controller to deliver the approved held inputs to an independent claimant. That trial supplies the provisioning and retention measurements. The earlier interruption took 1,040 seconds before the missing export stopped it. [Earlier rerun](bounded-journal-current-copy-rerun.md)
