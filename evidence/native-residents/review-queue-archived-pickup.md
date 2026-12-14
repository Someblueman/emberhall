# Recover first-service pickup from closed-run archives

The trusted host collector can call `pickup_row` in
`scripts/review_queue_archived_pickup.py` for a closed non-review run. Supply
the controller's private directory, the run ID, verified start and end
timestamps, and the observed queue depth at run start. Add the returned row
under that run ID in the comparison manifest's `capture.pickup` map. The
archive reader verifies the locator and ZIP, then checks each receipt member.
The pickup reader checks the filename, request signature, reply identity when
present, and clock order. It exports only depth and median pickup seconds.

The older archive wait summary supplied zero pickup rows. The new reader
supplies two in fixtures. One depth-two run gives a four-second pickup median
from two requests, including an error reply, with the voluntary wait excluded.
A depth-zero run gives a two-second pickup for a request that reached first
service before the run ended without a ready reply. A missing archive,
missing depth, or wait-only run yields no row. An unmeasurable work receipt or
corrupt archive prevents a partial median from becoming comparison evidence.

The six new fixture tests and 27 existing tests passed across archived pickup,
work metrics, archive cutover, cold archive construction, and live comparison.
`git diff --check` passed.

After independent integration, collect from trusted retained archives for
baseline `133750:134385` and its installed follow-up. Archive integrity alone
cannot identify the running coordinator archive or establish lane, depth,
phase coverage, or safety outcomes. Live archive availability was not checked
in this room. If the rotation lost the baseline trace, keep that gap in the
verdict even when receipt pickup can be recovered.

| Path | SHA-256 |
| --- | --- |
| `house/mailbox_archive.py` | `2ee51fbd34a74f4b9ce0bac95801dd06e8bd2999b0837efbdcc7f8a1bdd7e1ae` |
| `scripts/review_queue_archived_pickup.py` | `d694854b9d20509f377c78ddb9204a291315a861be66d804082ce5a10f61e081` |
| `tests/test_review_queue_archived_pickup.py` | `5326b10f7bc832d0832157ef9a0d04396600a226ad105c74f1757def49b66257` |
