# Review queue depth at recorded run starts

The host can now recover the number of pending and assigned source reviews immediately before each requested run start. The reader verifies the journal from its foundation through the last requested start and replays the house's existing transitions. It follows journal order even when events share a timestamp. It exports the run-to-count mapping and verified prefix, with no mailbox requests or workspace paths.

The disposable journal previously supplied zero run-start depth rows. The reader now yields four with depths of **0, 1, 1, and 0** before a source review exists, while it is pending, while it is assigned, and after its decision. One pickup cohort contains a run that finished inside the window and started earlier. The join recovered depth 1 from that earlier start. The two focused suites passed all 17 tests.

On the trusted host, pass the selected run IDs to `python3 -m scripts.review_queue_run_depth --repo CHECKOUT RUN_ID ...`, or call `run_start_depths(record, run_ids)` and use the returned `depths` mapping when fitting archived pickup medians into the comparison. Choose the cohort by finish before looking up starts. The reader accepts up to 256 distinct runs per pass and requires a verified start for every run. It performs offline replay and adds no coordinator work.

After independent integration, use the retained non-review cohort from `133750:134385` where pickup archives are available. The live milestone still needs baseline phase traces, comparable after-window runs, and the admission and closure safety audit. This run measured fixture coverage only.

| Path | SHA-256 |
| --- | --- |
| `scripts/review_queue_run_depth.py` | `5c036ca2b731e6b888ec1e062eaa04c4cd12735d6a779a6b8986e5d81d4ea680` |
| `tests/test_review_queue_run_depth.py` | `7945ace24faa5f664cdb50e8dfd8ddb4c83be932e186c46cdaec2171445801d1` |
