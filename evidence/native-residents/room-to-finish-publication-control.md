# Publication during a low-storage finish

The installed admission pause let the resident file while a publication was
staged. It also started another publication while storage was still below the
floor. The newer job wrote staging data, hit an injected commit-write refusal,
and left the previous complete edition available. A healthy restart published
the newest edition.

## Reproduce

Set `RUNTIME` to the installed archive path from the activation receipt and
`RUNTIME_SHA256` to that receipt's runtime digest. The rehearsal verifies the
archive before importing the coordinator, publisher and mailbox from it.

```sh
python3 scripts/room_to_finish_publication_control.py "$RUNTIME" "$RUNTIME_SHA256"
```

The tested archive was the activation receipt's
`runtime-75401ebc785ae71b2a405adcd01bd060738aaa83.pyz`, with SHA-256
`306d5d1b24120f0813a95d5e5fb713228e61056bd86b8920616fa471311f88d2`.
The rehearsal builds on the low-admission and retry result at 93226, the
precommit finish refusal at 93233, and the portable recovery at 93276. It
leaves those four rehearsal files untouched.

The disposable repository has a separate private source clone, a real scoped
mailbox client, an active resident with a claim, and a bare local Pages remote.
Git permits only the file transport. A fixture disk reading falls one byte
below the installed 15 GiB floor and recovers exactly to it. The runner enables
the installed disk check's migration predicate, stubs provider-start and
allowance observation, and exercises the fast publication check. It leaves the
slow inbox/source-delivery poll and housekeeping out of this rehearsal. The
sandbox denies process listing, so the runner substitutes cleanup only for
publisher groups whose live child handles it owns. The coordinator and worker
still write and reconcile their normal result and target files.

## What happened

1. The healthy edition was delivered. After the reading crossed below the
   floor, the controller recorded the pause and started a publication. A gate
   held the worker just before its Git commit write, after staging its tree.
2. A journal change became the newer wanted head while that job stayed in
   flight. The scoped mailbox filed the resident's finish under the gate.
   Identical retry returned the same sequence. The verified journal contained
   one finish, the task was done, and the frozen bytes matched SHA-256
   `51267719e3bfad643e148650407a7d59d43511c571871d15419cb88a3768363f`.
   The healthy remote edition stayed available throughout the hold.
3. The staged worker completed while the disk reading remained low. The
   controller immediately launched the newer target, now including the finish.
   One Git shim invocation simulated an out-of-space commit-write failure
   before ref update. The worker recorded failure and a retry delay. The bare
   remote still served the complete edition made by the first low-space job.
4. A new controller and journal reader opened the same fixture at the floor
   and read the persisted retry deadline. After the deadline, the newest
   edition included the finish and the recovery notice. The bare repository
   passed a Git connectivity check, its head and current projection matched
   the newest journal/source pair, and the readable first page matched the
   manifest's size and digest.

| Measurement | Run 1 | Run 2 |
| --- | ---: | ---: |
| Healthy baseline, logical bytes | 177,038 | 177,070 |
| First worker held after staging, logical bytes | 232,831 | 232,847 |
| Sampled peak while low, logical bytes | 288,645 | 288,741 |
| Sampled peak through healthy restart, logical bytes | 299,496 | 305,323 |
| Finish request to mailbox client exit, seconds | 2.106 | 2.099 |

The byte counts include the fixture journal and Git objects, room clone,
worker staging and caches, and local Pages repository. They are sampled file
lengths, so a short-lived peak can fall between samples. The timing includes
client startup and tick cadence. Fresh publication did use storage during
closeout, with about 112 kB of sampled fixture growth above the healthy
baseline. Both finishes succeeded. The injected fault applied only to a
publication commit, so this trial cannot estimate the resident's extra wait or
failure risk under an actual shared free-space limit.

## Comparison to run next

Keep the fixture inputs, worker hold and finish request the same. Compare the
installed control against a mode that remembers the latest wanted pair while
low, retires an in-flight worker normally, and defers fresh jobs until healthy.
Run both an idle crossing with pending changes and a crossing during staging.
Include a failure before commit and a finish write under a shared bounded
write budget. Measure incremental staging bytes and finish wait against an
idle-publisher run, require a complete served edition throughout, and check
that repeated low ticks and a restart still converge to the newest complete
edition after recovery. An independent review should establish this control
before its measurements are used for the mode comparison.
