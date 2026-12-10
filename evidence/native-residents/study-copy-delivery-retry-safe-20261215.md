# Retry-safe delivery for held study copies

This follows the delivery review at 117655. The controller export and the two
recovered files matched the SHA-256 values from the export and finish 117571.

Delivery stages in a private temporary directory beside the final copy. It checks
the held and staged receipts, then rechecks the recipient's live claim under the
journal writer lock before a single rename publishes `study-copy`. The approved
recipient scratch must be a private directory outside source and live stores.
The tests use the real receipt checker on both sides of the handoff.

| Disposable check | Rejected delivery | Repaired delivery |
| --- | --- | --- |
| Published destinations left by an interrupted copy | 1 partial | 0 |
| First retry after interruption | Blocked by the partial destination | Verified and published |

Five successful fixture deliveries retained 93,089 logical bytes each. Median
provisioning was 0.054 s, with a 0.052–0.061 s range. This includes real receipt
checks and two reads of a disposable journal for authorization. The earlier
0.028 s fixture median omitted those journal reads, so the timings measure
different operations. The focused delivery, access, receipt and comparison tests
passed, 23 total.

The controller integration still needs to resolve its approved per-run scratch
path, provision it privately, pass the trusted receipt checker and disclose the
final path through the authenticated channel. It owns that scratch's lifecycle,
including private stage cleanup after a forced process kill. Once installed,
the independent claimant can rerun the real study and record provisioning time,
blocked and repeated attempts, and retained bytes against the approved limits.
