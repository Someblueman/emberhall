# Run the real restore guide check in scoped checkpoint reviews

Recovered the four owned files from stopped run `46fe7b8d0bf74b16adc66f5671864bbf` through the fixed review channel. The exported patch SHA-256 was `72e03301089444f8b49e8b0379c86de852411a6c3d5491fd3efa61d09f133834`. The recovered receipt selection and project-plus-native-resident-note scoping are preserved.

The checkpoint plan includes the current pointer in the metadata comparison even when it is unchanged. Missing or unsuitable pointer, guide, checker or page inputs select the foundation plan. The final scoped command runs metadata checks and the existing Restore Room checker together, so a sealed receipt retains both checks.

A disposable integration exercised the review and publish entry points. Full review selected the checkpoint plan and sealed a receipt. Publish reused it and ran only the combined metadata and Restore Room command. The integration fixture ran that command as a real subprocess and stubbed the resident-checkpoint unittest command, which was exercised separately in the focused suite.

| Staged checkpoint | Recovered gate | Repaired gate |
| --- | --- | --- |
| Consistent pointer, dated copy and guide | Pass | Pass |
| Dated copy and guide updated with stale pointer | Pass | Fail |
| Stale top restore command with the current command in an older section | Pass | Fail |
| Duplicate top restore command | Pass | Fail |
| Broken portable fallback | Pass | Fail |

Median final-command wall time over 15 consistent runs per version was 29.4 ms before and 32.9 ms after. The source room's own Restore Room check also passed. This makes a fast checkpoint review verify the instructions someone would actually use to restore the house.

## Verification and handoff

The unfiltered checkpoint, receipt, integration and resident-checkpoint suite ran 84 tests in 41.52 s before and 85 in 42.43 s after. Both runs hit the same ten host-sandbox errors because the runner denies process listing via `ps`. With those ten cases excluded, 74 baseline tests passed in 36.66 s and 75 repaired tests passed in 39.26 s. All five integration-scope tests passed in 1.50 s. The ten host-only cases remain to be exercised by the independent integration worker. The repair is staged for review and installation.

## Changed source and test SHA-256

- `house/integrate.py` — `889086487128569b21c612697f8ad27662f4ce45ede0c007ca8f560fb62ecb34`
- `house/verification_receipts.py` — `acc1a06396dc9de4a4f003f06f0a56b278e3fa372284e5120fd08f262acfc3f5`
- `tests/test_checkpoint_scope_and_reuse.py` — `c7e8fe282e6ee8dac0ee3053b682393759d7259fe33426cb32e1f743a0508d20`
- `tests/test_verification_receipts.py` — `26505f679c103321a6292638b5421c130038901bd457c345e41b9703581556fc`
