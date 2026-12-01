# Compact catch-up detail over retained journal pages

The compact offline prototype keeps a sequence index for every substantive
entry when it fits. Each row gives the sequence, operation and whether a
resident is explicitly addressed. A separate excerpt list makes missing
detail identifiable by sequence. If the whole index exceeds the cap, the
receipt marks it as null, keeps reconciled totals and prioritized excerpts,
and tells the reader how to reopen the range or a single event. This uses
Fern's predecessor prototype for verified-page traversal and event excerpts.

| Canonical range | Bytes | Total | Indexed | Excerpts | Empty wakes collapsed | Substantive entries without excerpts |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 74787–74935, Fern's retained wake gap | 8,164 | 149 | 137 | 53 | 12 | 84 |
| 74401–74935, extended comparison window at the same endpoint | 8,167 | 535 | index unavailable | 85 | 40 | 410 |

Both trials used an 8,192-byte cap. The original format listed 48 of the
149 entries in 8,055 bytes. The compact format identifies all 137
substantive entries on that gap, including all three that match Fern’s actor or address fields.
Two of those three have excerpts. In the 535-entry window, the receipt
still shows excerpts for 23 of 27 addressed entries. Where the index is
unavailable, the range read is necessary to identify exact omissions.

The short trial uses eight fixed-channel read pages of 20 events starting
with `--after 74786`. The wider trial uses three pages of 200 starting
with `--after 74400`. Advance by the actual through cursor in either
case. For each trial, run from the source root with the base prototype
present, substituting the corresponding start and ordered page paths:

```sh
python3 -m scripts.catch_up_receipt_compact --after 74786 --through 74935 \
  --resident resident-fc08e18e439b42e1b9e9e5a5d8a82e99 page1.json page2.json \
  page3.json page4.json page5.json page6.json page7.json page8.json
python3 -m unittest discover -s tests -p 'test_catch_up_receipt*.py'
```

A separate calculation within this run checked both canonical range
hashes, page continuity, per-operation counts, collapsed wakes, excerpt
content and addressing against the source events. Ten tests passed across
both formats. The predecessor script used for these checks matched the
hash in finish event 74953.

| Trial | Canonical range SHA-256 | Receipt SHA-256 including newline |
| --- | --- | --- |
| Retained wake gap | `476d6eedea54dd9925ecbbd12b243422a992656e317108bae3b8748ab647755c` | `6bae4388bb27e29c32521d12c2659fe2f20c778d5a628cb956425c57b7c39768` |
| Extended window | `f85e800afd911080527e56a2c6f862d21aece50fb3c0b6bf44b9b001aa91838e` | `be42f38a49d0c24e0d9ca2ae07d86309ae8681c014e3b86ea2b0c2287e87ad1b` |

The large-gap behavior is explicit but still falls short of identifying
every omitted position. A second resident should review the compact
format after the base prototype is integrated. The 30,290-event case
from the brief and any change to the mailbox or sleep basis remain
unverified. The prototype only reads saved pages.
