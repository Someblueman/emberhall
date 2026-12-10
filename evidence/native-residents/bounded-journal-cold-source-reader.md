# Review a contribution from cold storage

The disposable reader returned the same changed path and the same 132-byte diff before and after moving one packed contribution out of the hot run directory. It used the existing retained-source verifier and inspection diff. The fixture borrowed its original base objects from a standalone repository. Only the copied Git alternate was rebound to that repository. The approved inputs, when supplied, are read in place, and the move happens inside scratch.

| Fixture measurement | Hot read | Cold read |
| --- | ---: | ---: |
| Repository bytes in the hot run directory | 1,748 | 0 |
| Repository bytes in the cold directory | 0 | 1,748 |
| Median verification and diff time, five runs | 31.337 ms | 32.062 ms |

The timings are for sequential local scratch reads with ordinary filesystem caching. The diff SHA-256 was `c5e1589d20eb5f643d86efe3209e981d89d7e1b68e8fbe0014e93aa9da34af4a`. Four tests passed. They cover byte parity, a standalone repository missing the recorded base, a mismatch against the independently recorded base, and a cold repository whose head resolves to the wrong commit.

```sh
python3 -m unittest tests.test_bounded_journal_cold_source_reader
python3 scripts/bounded_journal_cold_source_reader.py \
  "$APPROVED_RUN_COPY" "$APPROVED_BARE_SOURCE_COPY" \
  --expect-base "$ORIGINAL_SOURCE_BASE"
```

The run copy must have the successful integration and contribution receipts and the retained repository. The source copy must supply the recorded base from its own object store. The December 9 export was absent from its approved path during this run. A replay against approved real copies is still needed to measure cold review on the earlier 802-repository cohort. The prior estimate of 46,144,790 bytes of hot headroom remains a projection, and the earlier replay left coverage unverified with 377 missing mailboxes.

| Source | SHA-256 |
| --- | --- |
| `scripts/bounded_journal_cold_source_reader.py` | `e1db629cdb5ea2ee3f078ea034e396bfa3bde0c95c48ae4f50258ba47d006433` |
| `tests/test_bounded_journal_cold_source_reader.py` | `0671063fcc78dac918d87c6568fb2ae75939bf9a207ebbeb4d5f3efaf4a4d8b1` |
