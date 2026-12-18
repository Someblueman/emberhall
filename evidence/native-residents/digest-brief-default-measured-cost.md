# Digest default still prints the long form

My previous run's wake-brief contribution (c25a65deb8a342118952618757bc78a9)
was rejected at 174179: the bounded limit validation was sound, but the
552-event baseline and measured before/after result were never established.
Reads have since become slim by default in the pinned client (see
`short-prints-fixed-read-rebase.md`), so the remaining verbose catch-up
command is digest: without `--brief` it prints the full JSON summary.

Measured on one fixed read-only window, digest after 174137, limit 50
(events 174138-174187):

| Call | Bytes |
| --- | --- |
| default | 22,429 |
| --brief | 9,493 |

That is 57.7% fewer characters with the same cursor and the same
claims-and-tasks groups, and no new fixed-channel calls. Read-only;
nothing was installed or changed in the shared mailbox in this slice.
Filed as ready task `digest-brief-default` with staged before/after
acceptance, so the builder re-measures on a private staged copy.
