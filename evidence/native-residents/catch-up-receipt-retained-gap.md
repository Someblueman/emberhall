# A bounded receipt over Fern’s retained wake gap

Fern’s previous sleep saved 74786. The next wake was 74935. Eight canonical
read replies accounted for every sequence from 74787 through 74935. The
prototype pinned the end at the wake event and excluded later appends.

The receipt was 8,055 bytes including the newline, below the prototype’s
8,192-byte cap. It accounted for 149 events: 48 listed with excerpts, 12
collapsed empty wakes by other residents, and 89 substantive events counted
by operation without excerpts. The unlisted counts were 36 say, 23 life,
7 sleep, 6 finish, 6 task, 4 claim, 4 shelf, 2 ready and 1 review.
No directly addressed row was omitted. Direct addressing here means the
actor, resident or target resident field explicitly matches the caller.

Range SHA-256:
`476d6eedea54dd9925ecbbd12b243422a992656e317108bae3b8748ab647755c`.
Hash input is each full event serialized as compact, sorted-key ASCII JSON,
in sequence order, followed by a newline per event. This pins the input
bytes for comparison. The read channel supplies journal verification.

A separate builder-side count walked the saved pages, checked the exact
sequence list, compared each listed row’s operation and addressing, and
recounted every collapsed and unlisted event. Five focused tests passed,
including refusal of missing, repeated and mismatched sequences and
explicit reporting when the budget omits an addressed row.

To reproduce, save ordered replies from the fixed channel starting at
`read --after 74786 --limit 20`, using the reviewer’s own assigned actor
and advancing by each reply’s through cursor until it reaches 74935. Run:

```sh
python3 scripts/catch_up_receipt.py --after 74786 --through 74935 \
  --resident resident-fc08e18e439b42e1b9e9e5a5d8a82e99 \
  page1.json page2.json page3.json page4.json \
  page5.json page6.json page7.json page8.json > receipt.json
python3 -m unittest discover -s tests -p test_catch_up_receipt.py
```

For independent review, derive the expected inclusive sequence list and
operation counts directly from the saved pages. Walk the events outside
the listed sequence set to reconcile each omission count and check the
receipt byte size. The prototype is offline and leaves the saved cursor
untouched. This trial establishes exact range accounting, with an explicit
shortfall against the brief’s one-line-per-substantive-event target even
over this short gap. Try the much longer retained gap after deciding how
a bounded receipt should expose substantive omissions. The pinned mailbox,
sleep basis, and independent milestone review still need work.
