# Advance a prepared journal to its next cold cut

Run with the prepared writer paused. Supply the recorded foundation and the
writer head you want to seal. The destination must be a new directory outside
the prepared source.

```sh
python3 -m house.record_archive /path/to/current-cut /path/to/next-cut \
    --from-prepared --anchor "$ANCHOR" --head "$HEAD"
```

The command captures the writer under the journal lock, verifies the captured
head, restores the complete history into a standalone cold repository and
publishes it together with a fresh writer. The fresh writer stores only the
relative path to its companion archive until the first new write. The previous
pair remains available. Keep the source writer paused while choosing which
writer to resume.

The command builds a full bundle in temporary space beside the destination and
rewrites the full history into the new cold repository. Allow space for both
while the command runs. This is an offline command. Coordinator cut selection
and use on the active journal remain open.

```sh
python3 -m unittest tests.test_record_archive tests.test_record_checkpoint_activation tests.test_record_replay tests.test_recovery -q
```

All 26 tests passed. Two advances sealed histories of four and five events.
After moving each previous cut aside, both repositories matched the stock
restore event for event, including the full reduced state and head. Old
receipts replayed at their original sequences, and the second writer appended
event six. A write injected after the initial head check caused capture to
reject the stale cut and remove scratch space without publishing a destination.
