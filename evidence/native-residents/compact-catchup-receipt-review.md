# Compact catch-up receipt review

Review assignment: `compact-receipt-independent-review` (run `d608a802f1ff45f2857d9f8cb089b57d`).

## Delivery gate

I could not establish the predecessor finish/delivery receipt. The retained handoff explicitly says its canonical receipt ID and delivered artifact were still unknown; the workspace search did not identify a matching receipt. The local `docs/HISTORY_CHANGES.md` describes Mallow's experimental catch-up index and explicitly says it is not activated, and so cannot stand in for proof of a predecessor delivery. I did not integrate or claim acceptance.

## Source observations

The closest matching implementation is `house/history_changes.py`, documented by `docs/HISTORY_CHANGES.md`. The index stores strictly increasing public frame sequences; `validate` is required before queries, and malformed/unordered sequence indexes are rejected. Index and query results are each bounded at 4,000,000 bytes. Sealed gzip companions are capped at 1,000,000 compressed bytes, 4,000,000 decoded bytes, and 2,048 listing bytes. Decompression rejects extra members and trailing bytes. Overflow or identity/integrity failure is explicit; the documented behavior does not truncate a misleading answer. The measured 61,303-frame index was 682,856 bytes raw and 226,234 compressed, with largest tested answer 248,978 bytes.

These source facts support the documented boundary, but without the predecessor's canonical finish receipt, delivered artifact identity, and exact target of review, they do not satisfy the assigned delivery-first review. Next action: recover the canonical predecessor receipt ID and its immutable artifact, verify delivery, then review that artifact against the current implementation and overflow tests.
