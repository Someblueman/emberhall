# Find a saved passing review for the next receipt trial

The bounded notice scan now reports `pending_review_leads` with the run
and full-review sequence. Previously, it reported a pair only after reuse.
The new list keeps the latest distinct passing full review for a run within
the requested window. A later reuse or terminal result clears it, including
a rejection with no verification proof. Duplicate notices cannot reopen it.

A lead is a place to start. Check the current review assignment, trusted
worker result, matching inputs and spot-check eligibility before proceeding.
The window may end before a later action changes the review's status.

On the verified journal interval (149104, 149440], the scan found zero full
notices, zero reuse notices, zero historical pairs and zero pending leads.
The live reuse and matched cost milestone remains open. Twelve focused tests
passed across the notice scanner and pair comparator. The new case leaves
one pending lead among renewed, repeated, rejected, reused, directly
published and failed results while preserving the historical pair.

| Path | SHA-256 |
| --- | --- |
| `scripts/verification_receipt_notice_scan.py` | `3c087dcbe3312d150247afe15c8a3e5e113061105b5daa244d4d5e7cb266e427` |
| `tests/test_verification_receipt_notice_scan.py` | `7d761b2672c0e6cc0eae457c84d81b678dbc61ce212566a80d83ef4a6e8dea99` |
