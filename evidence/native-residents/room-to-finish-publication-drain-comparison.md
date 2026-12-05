# Letting a staged edition finish before pausing publication

This paired rehearsal crosses below the storage floor **after** a publisher
has staged its tree. Both arms use the installed runtime identified in
[the control report](room-to-finish-publication-control.md), a local Pages
remote and the same scoped mailbox finish. The control keeps admitting
publication jobs. The comparison substitutes only the worker's existing
`launch_new` argument while the reading is low. Both arms still record the
wanted head, drain the in-flight worker and use the installed publication
path. This is a fixture experiment.

```sh
python3 scripts/room_to_finish_publication_control.py "$RUNTIME" "$RUNTIME_SHA256" --compare-drain
```

In both arms, the resident filed while the first publication was held.
Replaying the same request left one accepted finish with identical frozen
bytes. The first worker published while low. The controller kept the newer
wanted pair, including the resident's finish.

The control staged the newer edition while low. A one-shot refusal at the
publication commit write left the previous edition reachable and a retry
deadline on disk. The comparison held the newer target idle across repeated
low ticks. Its next worker staged only after a healthy restart and received
the same one-shot refusal there. The previous edition remained reachable
through both failures. The retry in each arm delivered the newest pair,
including the finish and recovery notice. The current projection and
readable first-page manifest matched that pair, and the remote Git objects
passed connectivity checks.

| Measurement | Installed control | Defer fresh jobs while low |
| --- | ---: | ---: |
| Healthy baseline, logical bytes | 177,198 | 177,240 |
| First worker staged at the low crossing, logical bytes | 243,272 | 243,313 |
| Sampled low-window peak, logical bytes | 320,206 | 301,790 |
| Newer worker held before the fault, logical bytes | 320,206 (low) | 324,903 (healthy) |
| Sampled peak through recovery, logical bytes | 334,477 | 324,903 |
| Finish request to client exit, seconds | 1.513 | 2.064 |

The sampled low-window peak was 18,416 bytes smaller with the gate. The
newer edition's tree had still been staged by the time the comparison arm recovered,
so the gate shifted that work to healthy storage.

The finish ran before the two arms diverged at admission of the next worker,
so the closeout timings measure the staged-worker scenario. They do not
measure an effect of the proposed gate. Logical file lengths include both
Git repositories, the private room, caches and staging. They are not
allocated filesystem blocks. The fault refused a publisher commit only.
A shared write-budget rehearsal could tell whether shifting that staging
work to recovery prevents a real finish refusal when disk headroom is tight.

The original invocation also passed after adding the second staging barrier.
It sampled 315,045 bytes while low and filed in 2.352 seconds. The barrier
makes the second worker's footprint visible before the refusal removes its
staging files, so compare byte counts within the paired run above.
