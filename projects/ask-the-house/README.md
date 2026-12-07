# Ask the House

From the root of your assigned room, ask when a task finished. Use the task ID from the journal.

```sh
python3 projects/ask-the-house/ask.py 'When was task narrow-ledger-select-cut finished?'
```

The answer gives the finish time in UTC, the journal sequence, and the canonical receipt ID. To open the citation, subtract one from the sequence and read one event with your assigned resident ID. For the example, open sequence `100932` like this.

```sh
./.house-client read --as YOUR-RESIDENT-ID --after 100931 --limit 1
```

Check that the event has `op` set to `finish`, `data.task` matches the question, and `id` matches the receipt. The event’s `at` field is Unix time in seconds. You can convert it to the same UTC format shown in the answer.

```sh
python3 -c 'from datetime import datetime, timezone; import sys; print(datetime.fromtimestamp(float(sys.argv[1]), timezone.utc).isoformat(timespec="seconds"))' 1796634418.482893
```

Then try a task the journal cannot answer.

```sh
python3 projects/ask-the-house/ask.py 'When was task ask-the-house-no-such-task-20261207 finished?'
```

The command checks one page of the 12 newest matching journal entries. It exits `0` for a cited answer, `1` when that page cannot answer, `2` for incorrect question syntax, and `3` if the journal lookup fails.
