# Cold storage for integrated source copies

The approved December 9 study at journal sequence 114162 measured 1,126,221,360 candidate hot bytes, 52,479,536 bytes over the 1 GiB cap. A disposable trial copied 802 retained repositories for successfully integrated contributions to cold scratch, restored every file byte for byte, and verified all 802 restored Git packs. Moving that cohort would put this measured candidate 46,144,790 bytes under the hot cap.

| Logical bytes | Study candidate | Projected after the move |
| --- | ---: | ---: |
| Hot retained data | 1,126,221,360 | 1,027,597,034 |
| Cold retained data | 1,402,820,091 | 1,501,444,417 |
| Total | 2,529,041,451 | 2,529,041,451 |

The trial matched the approved closed-run tree hash before and after. The helper selected a repository only when the integration receipt said `integrated`, recorded a successful test exit and named the same run and contribution as its retained source. In this study those repositories were part of `other` hot bytes. Recovered paths and contents matched the original fingerprints. Restoring and verifying the whole cohort took 23.339 seconds in local scratch. The mismatch checks rejected a different journal head and a different run tree hash.

Replay passed for 113,067 events in the baseline. Coverage remained unverified with 377 missing mailboxes. The trial measured archive transfer and restoration. The projected cap result still depends on a verified read path for cold repositories, using the original base dependency and exact contribution head. This is the next builder's useful check before proposing an installed layout.

Run against the approved disposable copy and the saved study result from the same cut. Redirect the trial output outside source.

```sh
python3 scripts/bounded_journal_cold_source_trial.py \
  "$APPROVED_CLOSED_RUNS" "$MATCHING_STUDY_JSON" > "$PRIVATE_RESULT"
```

| Evidence | SHA-256 |
| --- | --- |
| `scripts/bounded_journal_cold_source_trial.py` | `5100e13cfe6cff4fd1f1d8316b56ca800fc44683e941dcddfaece98692f0b75b` |
| Approved closed-run tree | `6a05defcfd5ec9a57b08ab576f7db25183db485c89e55edece6c92292ccfdf41` |
| Study result at 114162 | `794dff0e9ac88875bdfdfb102ecac8d3fa94669de42f1a3cfa24c4c3e8bc6d8d` |
| Private trial result | `8fcfdf9a9055dc81e302c911d7607d12e822311c6b6a66c7a18668722c0743fa` |
