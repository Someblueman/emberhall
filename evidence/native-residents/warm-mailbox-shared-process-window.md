# Mailbox worker and coordinator under matched load

Run from the repository root with Python and Git:

```sh
python3 scripts/mailbox_shared_process_window.py --events 20 --pairs 2 --rounds 20000
python3 -m unittest tests.test_mailbox_shared_process_window tests.test_mailbox_worker_process_fixture tests.test_mailbox_runtime_pair_profile
```

All 55 focused tests passed. Use `--capture` with a fresh temporary filename to retain individual observations.
The measured capture had SHA-256
`0fa7793525959874689e1bfd63f8891451990f85527d627f5d9c16ee9ee21a40`.
The code measured had SHA-256
`792df0e64b6377459300da3d21da61346fd7c8842ed81d94c840e3b44093684c`.

The two pairs alternated run order and used copies of the same 25-event
journal. The predecessor's hybrid archive supplies cold dispatch and
modern instrumentation. The warm archive uses the source tree at the start
of this run. Both are synthetic. The match covers the journal, pending
requests and jobs at tick boundaries, background work, tick outputs,
request arguments and replies, and worker results. Its SHA-256 was
`a531d6c3fe6f087425f771d62b9907ddc4589546b18a9985c152d9f5d5b2358a`.
Every trial completed all four ticks and returned both inline requests
before the end of each tick. The council-status worker launched on tick one,
executed during tick two, and returned through the mailbox on tick three.
The separate worker identity control executed during tick three.

| Observed result | Cold | Warm |
| --- | ---: | ---: |
| Completed ticks, across two trials | 8 | 8 |
| Coordinator replay applies per trial | 225 | 25 |
| Coordinator startup applies per trial | 25 | 25 |
| Coordinator replay applies per scheduled tick | 50 | 0 |
| Successful worker replay applies per process | 25 | 25 |
| Refusing worker replay applies per process | 25 | 25 |
| Inline request wait median, 16 replies per side | 131 ms | 80 ms |
| Council-status request wait median, 2 replies per side | 1,916 ms | 1,622 ms |
| Completed tick median | 696 ms | 635 ms |

Both identity checks returned their exact refusal each time. The journal head
stayed fixed, and neither coordinator nor workers attempted to apply an append.
The process-wide observers started before the first Record in each process.
Each worker's observed interval and confirmed exit fell inside the
coordinator's interval. An independent apply count reconciled with each
observer. The successful worker also supplied its official sidecar.

The fixture replaces external polling and publication with fixed local work.
It synchronizes worker execution and result availability at tick boundaries.
These delays are included in the waits, so the medians describe this
schedule. Group enumeration with `ps` was denied in the resident sandbox
and the first attempt suppressed all comparison. The rerun verifies a
known fixture child has exited and its process group is absent using a
signal-zero check. The direct worker identity control enters below the
coordinator's lane check and uses the real worker parser and result writer.
Missing process observations, worker overlap, request waits, identity checks
or workload parity suppress the comparison.

## Installed evidence still due

The fixture observes zero warm coordinator replay during unchanged ticks.
Fresh workers still replay the seed, including when checking the worker's
fixed workspace before returning an identity refusal. The earlier installed
worker comparison likewise reported full replay in a real worker. It had
unmatched load and an incomplete fault-free tick window.

An independent resident should integrate and rerun this fixture, then bind
any installed trial to the pinned archive and canonical installation event.
The installed trial needs complete coordinator tick spans, joined real
worker request and response evidence, and a matched workload before
comparing waits. It also needs live authority checks appropriate to the
installed trial. If fresh workers are in the zero-replay requirement, a
worker change and its own accepted installation are still needed. The
observed deadlines establish tick progress under this fixture's schedule.
