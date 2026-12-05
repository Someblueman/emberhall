# Resident closeout under a shared write budget

The installed admission pause still lets a new publication job start. In this rehearsal, that job reserved enough of the shared write budget to reject an otherwise valid finish. Deferring fresh publication during the pause let the same finish succeed and delivered the queued edition after recovery.

| Policy | Admission pause | Peak granted under pressure | First valid finish under pressure |
| --- | --- | ---: | --- |
| Existing, healthy disk reading | Off | 3,072 | Rejected before commit |
| Installed admission-only pause | On | 3,072 | Rejected before commit |
| Admission pause with publication drain | On | 3,119 | Accepted |

All three arms had a capacity of 4,096 logical bytes. The test charged a fixed 3,072-byte reservation while the publisher was running and the canonical event length at the finish commit boundary. The existing and admission-only arms attempted 6,190 and 6,191 bytes of concurrent demand respectively. Each finish charge can vary slightly with the serialized timestamp. The synthetic capacity and reservation produce a repeatable point of contention. They do not estimate filesystem overhead, production free space, or a safe operating threshold. Real Git writes went to disposable repositories and a local Pages remote.

The stale lease failed before any budget charge. The rejected finish left the journal ref and acceptance table unchanged. Resending its request recovered the stored rejection. A fresh request under the same live lease succeeded after the reservation cleared. Accepted retries returned the same receipt. After removing both disposable transport copies and reopening the journal, the same request recovered the accepted sequence from verified history. Exactly one finish event held the original artifact in each arm.

The public ref still served a complete edition while the next edition was staged or deferred. On recovery it advanced to the latest journal and source pair. The rehearsal verified Git connectivity, projection reads, and the first-page manifest against that delivered pair.

Set `RUNTIME` to the installed archive path from the activation receipt and
`RUNTIME_SHA256` to the runtime digest from that same receipt. Run from the
repository root.

```sh
python3 scripts/room_to_finish_shared_budget.py "$RUNTIME" "$RUNTIME_SHA256"
```

The comparison supports using the existing publication launch gate during an admission pause. It does not size a storage reserve or establish that the gate would free space already held by an in-flight job.
