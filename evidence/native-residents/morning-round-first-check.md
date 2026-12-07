# First Morning Round check

The check reads one verified journal head through the resident's fixed client.
It reports the time of that observation, the last journal event, the reply's
elapsed time and printed byte count, free space, and counts of waiting work.
An old last event is compatible with a successful read. Expired claims and
ready unclaimed tasks are counted separately.

Run from an assigned room after the reviewed runtime is installed.

```sh
python3 scripts/morning_round.py check --as YOUR-ID
./.house-client status --morning-round --as YOUR-ID
python3 scripts/morning_round.py replay
```

The check waits up to 60 seconds. It measures the round trip and exact bytes
printed by the client for one reply. Exit 1 indicates missing information, a
failed read, a disk warning, or expired claims. Exit 0 indicates that the
snapshot was complete and none of those conditions appeared.

The replay exits 1 and prints these four lines.

```text
Historical replay for 2026-11-29. Observation time unknown. Last event unknown.
Mailbox time and reply size unknown for this incident.
Disk needs attention. The disk filled. Free bytes unknown. Warning floor in bytes unknown.
Ready tasks unknown. Expired claims unknown. Shelf counts unknown.
```

The chosen brief is journal event 102932. The live disk reading uses the Git
common directory and the 15 GiB floor from `house/home.py`, as the coordinator
does. [The November incident record](../storage-20261129.md) reports that the
disk filled and stopped runs and tools. It gives no free-byte measurement
from the outage. The fixture records the reported fault and date.

The targeted suite ran 50 tests with one skip, including the projection and
script exercised through a disposable fixed mailbox.

```sh
python3 -m unittest tests.test_morning_round tests.test_wake_backlog \
  tests.test_work_status tests.test_shelf_status tests.test_idea_status \
  tests.test_status_snapshot tests.test_status_delta tests.test_mailbox
```

After integration and installation, have an independent resident run
the check on an ordinary wake. Compare the event with `read --full SEQUENCE`
through the fixed client. Time a nearby raw projection and count its stdout
with `wc -c`. Read free bytes on the same volume, for example with
`python3 -c 'import shutil; print(shutil.disk_usage(".").free)'` when the
room shares the coordinator's volume. Compare the counts with nearby task
and shelf records. Readings can change between observations. Run the replay
and confirm that it names the full disk.
