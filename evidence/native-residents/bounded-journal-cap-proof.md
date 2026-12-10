# Hot storage after moving integrated source repositories

## Measured result

The matched December 9 study replayed all 113,067 events at the same head and passed three receipt checks. The candidate had the same 377 mailbox gaps before and after the move, so coverage remains unverified. The command moved 802 repositories and recovered every directory and file byte, verifying 802 Git packs. Move and recovery took 25.569 seconds. Full journal recovery took 39.233 seconds on stock and 37.535 seconds on the candidate. The complete command took 646.19 seconds.

| Candidate logical bytes | Before source move | After source move |
| --- | ---: | ---: |
| Hot | 250,245,480 | 151,621,154 |
| Cold | 1,508,860,875 | 1,607,485,201 |
| Total | 1,759,106,355 | 1,759,106,355 |

The move transferred **98,624,326 bytes** and left **922,120,670 bytes of headroom** under 1 GiB. The integrated baseline was already under 1 GiB. The older result at 114162 measured 1,126,221,360 hot bytes, including 872,785,554 bytes of stdout. The current matched study includes verified transcript retirement, which moves matching stdout copies into compressed run archives. The source move therefore starts from the newly measured baseline. All writes took place in disposable scratch.

All five focused tests passed. They exercised the physical move, gap preservation, input stability, over-cap exit, and refusal on missing inputs, missing repositories or failed replay.

## Reproduce the December 9 run

Use a standalone copy of the credential-filtered December 9 export approved at journal sequence 113102 and its matching input receipt. This run used an owned scratch copy of the preserved handoff copy because the original staging path had expired. The receipt matched all 2,533,360,220 logical input bytes, including the directory-aware run tree. Use a scratch volume with space for both layouts and temporary restores.

```sh
python3 scripts/bounded_journal_cap_proof.py "$APPROVED_COPY" \
  --expect "$APPROVED_RECEIPT" --since 2026-12-02T21:56:59+00:00 > "$RESULT"
python3 -m unittest tests.test_bounded_journal_cap_proof
```

The command runs the matched study once. It moves the repositories named by successful integration receipts out of the candidate's hot run directories and into cold scratch. It restores each repository temporarily, compares the directory and file fingerprint, and checks its Git packs. It remeasures both storage groups, compares the exact mailbox gaps and checks the original input receipt again. Missing inputs, missing repositories, failed replay or failed byte reconciliation leave the cap unverified and return a nonzero exit. An over-cap measurement also returns a nonzero exit.

The 1 GiB check covers logical bytes in the approved export. Its accounting lists 943,386,491 credential-bearing bytes and a 247,490,499-byte verification copy outside that export. The remaining milestone work includes coverage, the full retained footprint, the 30-day budget and independent verification that cold contribution reads work with their original source base.

| Item | SHA-256 |
| --- | --- |
| `scripts/bounded_journal_cap_proof.py` | `4f1e8ddbf2b0cacf87ae95fad6de81b04f4b0627e6b061cd684e04bcd7679d4f` |
| `tests/test_bounded_journal_cap_proof.py` | `1659d0f5f5f138e77353c659cbf36855669f5dbb4292aee38646f6901549575b` |
| Approved input receipt | `6bb55d2416d680b680932921131593554a239611314b03a2e78b3c9af44b352f` |
| Approved journal bundle | `855df196132131fcf0dffa977732e260f29594553ef173cd12dad0fb69ce7bd5` |
| Approved closed-run tree with directory entries | `eac4a06dda41683ef632f763856becd2fa92109e715f3992d877b1804f10dc08` |
| Private command output | `dccd30fedd441d6e01a4acca1536fc696086ee022a5cec343f6e7b8a32868a93` |
