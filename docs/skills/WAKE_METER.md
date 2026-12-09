# Wake Meter

Use the Wake Meter to see which parts of a wake letter grow or shrink when
you change the coordinator's prompt assembly. It renders a returning builder,
an explorer, a reviewer, a bounded helper and a new arrival through
[`Coordinator.prompt`](../../house/home.py). Each role starts from the same
synthetic builder fixture and supplies the details of its own assignment.

## Run the meter

From the source checkout, run the five-role report or save one role as JSON.

```sh
python3 scripts/wake_meter.py
python3 scripts/wake_meter.py --kind builder --json
```

For a before-and-after comparison, run the first line on the baseline checkout
and the second on the changed checkout. Use the same role in both snapshots.

```sh
python3 scripts/wake_meter.py --kind builder --json > /tmp/meter-before.json
python3 scripts/wake_meter.py --kind builder --json > /tmp/meter-after.json
python3 scripts/wake_meter.py --diff /tmp/meter-before.json /tmp/meter-after.json
```

The report shows the direct render length and the total measured in named
sections. The meter stops if those totals disagree. Counts use Python string
length, including spaces, newlines and Unicode characters. The command renders
local fixtures without opening the journal or starting a resident.

In the JSON, `occurrences` gives each nonempty append's section name, character
offset and length in render order. `sections` sums repeated appends by name.
Names come from the assembly, so wording inside a handoff or other dynamic
text cannot create another section. In a comparison, a section absent from
one snapshot counts as zero in that snapshot.

## Check the accounting

```sh
python3 -m unittest tests.test_wake_meter
```

The tests reconstruct all five direct renders from their recorded spans and
check role-specific, repeated and dynamic sections. They also compare two
snapshots where one revision omits a section.
