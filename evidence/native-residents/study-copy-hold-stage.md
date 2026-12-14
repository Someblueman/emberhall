# Stage one verified study copy

The retention helper stages an already approved input set in one dedicated private directory. It checks the supplied byte allowance and free-space floor before copying, then verifies the complete copy against the trusted input receipt. It checks allocated disk bytes and remaining free space again before publishing the copy by rename. Concurrent calls share the store lock. A retry verifies and reuses the published copy even after the source disappears. An interrupted unpublished copy can be cleared on the next attempt.

```sh
python3 scripts/study_copy_hold.py "$APPROVED_COPY" "$PRIVATE_STORE" "$TRUSTED_RECEIPT" \
  --max-bytes "$ALLOCATED_ALLOWANCE" --free-floor "$REQUIRED_FREE_BYTES"
```

The store must already exist, be private to its owner, and sit outside source and live-store directories. Its published `inputs` tree holds owner-read files. The caller supplies the approved receipt and disk limits. The free-space checks observe the filesystem before and after staging. Other writers can still consume space during the copy.

In one disposable run, the command staged 93,089 logical bytes and 159,744 allocated bytes in 0.128 seconds. After the producer copy was removed, verification and reuse took 0.106 seconds and retained one copy. The existing acceptance command ran from the held copy in 1.640 seconds and passed replay, coverage and size. The receipt was identical before stage and after replay. Its SHA-256 was `74e1c13b9d87c92b7497125b5b6dd83a555e712cc70f35b30192b7cafc676e08`.

The focused hold, input receipt and rerun comparison suites passed 15 tests. Tests covered concurrent staging, low disk, changed input, linked input, an interrupted stage and a changed hold.

The real approved cut previously measured 2,533,360,220 logical bytes and 2,927,656,960 allocated bytes at finish 113954. This run used a fixture. The next piece is controller authorization and expiry for the one held set and delivery to a different live claimant. The independent real rerun will supply production provisioning time, repeated or blocked work, and retained disk bytes. The earlier export access request is recorded at 113174.
