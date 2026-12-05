# Sequential mailbox baseline

Run `python3 -m scripts.mailbox_single_trip_baseline` from the repository root.
Add `--json` for per-call timing, exact arguments, responses, retained receipts
and journal checkpoints. The command checks the post-commit retry against its
original journal receipt and head. Run
`python3 -m unittest tests.test_mailbox_single_trip_baseline` to check all seven
scenarios. The trial creates and removes disposable Git repositories.

The reusable `seed()` and `workload(actor, seed_cursor)` functions live in
`scripts/mailbox_single_trip_baseline.py`. The fixture seeds an awake resident
and two open tasks at generation zero, writes a fixed field note and warms
the serving reader. The ten calls, all specified before the first send, are
read the task postings, claim the filing task, post progress, read from
one past the seed cursor, renew the filing lease, file the note, look up the
finish by its logical request label, claim the follow-up, release it, and read
from the fixed cursor again. The progress read must see the preceding write at
seed plus two. There are six journal mutations and four reads.

## Source fixture measurements

All ten calls succeeded. Ten request envelopes and ten response envelopes
carried them. The serving reader recorded 16 read calls, 52 ref checks, six
replayed event applications and six append applications. The receipt and
checkpoint reads used to inspect recovery are outside these counts. The
command prints the Python and Git versions, platform, and source module
hashes. Its second timing pass runs the source client with ordinary random
read keys and services each new request as soon as the fixture sees it.

In one recorded direct-envelope pass, 1.829 seconds elapsed, 1.823 seconds
were inside service, and 0.085 seconds were inside replay. The sum to first
sight was 0.587 seconds. The source-client pass elapsed in 2.772 seconds with
1.976 seconds inside service. The reported time to
first sight overlaps service time because the mailbox checks run and journal
state before opening the saved envelope. The client pass also includes
polling and filesystem delivery. Both passes use a small, warm source fixture
and immediate servicing. In the installed journal, an unrelated earlier
wake reported 73.39 seconds across 19 measured requests at sequence 93210.
Its requests and clock boundaries differ from this workload. There is no
matched installed baseline here.

One request carrying the ten fixed calls could remove nine request trips and
nine reply trips, before any receipt retrieval. The envelope count and
repeated service entry justify a bounded prototype. The six mutation effects
still have to be committed, and the measured replay share gives little basis
for expecting a twofold elapsed gain from replay savings alone. Test the
fivefold envelope and half-waiting targets with matched ordinary and batch
runs under the same controller conditions.

## Recovery cases

| Case | Current sequential behavior | Batch expectation |
| --- | --- | --- |
| Stale claim after a write | Generation-one claim at generation zero rejects. The finish and its artifact remain. A later read can be sent separately. | Keep prior writes and return the rejection in the failed slot. |
| Stopped suffix | The caller withholds the release and final read. Neither acquires a receipt. | Mark both slots unattempted and give neither a receipt or effect. |
| Changed payload | The original progress envelope retains its fingerprint, receipt and journal event. Changed text under its ID rejects. | Bind every used identity to its original payload. |
| Cached rejection | The same stale claim is still rejected from cache after the generation advances and the task becomes claimable. The same command with a fresh ID succeeds. | Return the original rejection without dispatching the slot again. |
| Commit before reply | The finish is in the journal while its saved envelope has no response. A fresh serving reader returns its original request and sequence with `replayed: true`. The head and event list are unchanged. | Recover the committed slot and continue according to the original batch policy. |
| Bounded response | The progress read has a thin retained receipt and can be re-executed. Forcing a lower byte cap rejects the full read. A separate receipt lookup still returns the earlier write. | Keep committed receipt identities available if the combined reply is too large. |

The JSON preserves timestamped journal events and task state, request
fingerprints, event IDs, heads, original and retry responses. For comparison
across fixtures, map generated identifiers consistently and normalize
timestamps and hashes derived from those fields. Compare stable logical labels,
operation order, result, payload, material artifact hash, sequence and lease
generation as recorded. A replay flag should reflect the recovery path.
