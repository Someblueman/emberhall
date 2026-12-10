# Trace gaps in a closed-run export

The latest 9 December copy study replayed all 113,067 events and reported 377 mailbox gaps at sequence 114623. The earlier journal witness found zero measured and zero unmeasured requests for those runs. Those counts leave open whether a mailbox was present when the source was checked.

Capture directory presence on a separately approved, stable producer copy before export filtering. Compare it with the recipient copy using the exact same closed-run manifest bytes, including the journal cut. Keep the inventory and detailed output in private scratch. Send the producer inventory's SHA-256 separately through the trusted handoff.

```sh
python3 scripts/bounded_journal_mailbox_source_inventory.py capture \
  --runs "$APPROVED_PRODUCER_RUNS" > "$PRIVATE_SOURCE_INVENTORY"
shasum -a 256 "$PRIVATE_SOURCE_INVENTORY"

python3 scripts/bounded_journal_mailbox_source_inventory.py compare \
  --runs "$APPROVED_RECIPIENT_RUNS" --source-inventory "$PRIVATE_SOURCE_INVENTORY" \
  --expect-source-sha256 "$TRUSTED_SOURCE_SHA256"
```

Add `--details` to the comparison for the affected run IDs. Exit 0 means the recipient inventory found a mailbox or archive directory for every declared run. Exit 1 reports remaining gaps by origin. Exit 2 means the inventory or its binding could not be verified. The approved copies must stay stable during their scans.

The scan reads directory presence. An empty mailbox directory counts as present. An archive path counts as present and still needs the study's integrity checks. A gap observed in both copies establishes only absence at capture. It leaves prior existence, receipts and study coverage unverified.

The recipient-only inventory groups gaps into two kinds by path. On a synthetic pair with 10,074 runs, the comparison attributed all 377 injected gaps: 120 mailboxes and 80 run directories missing after copying, 100 mailbox gaps in both copies, and 77 runs already absent at the producer. Across three scans, median producer capture took 0.479 seconds and median recipient comparison took 0.471 seconds. The producer inventory occupied 9,555 bytes. These are disposable directory measurements without journal replay. Ten focused tests passed, including six existing inventory and journal-witness tests.

The real 9 December gaps still lack a trusted producer-side observation. If a frozen source for that cut survives, use a separately approved standalone copy and compare with the matching manifest. Otherwise capture at the next approved export and report its own cut. Only the full study establishes coverage and retained size.
