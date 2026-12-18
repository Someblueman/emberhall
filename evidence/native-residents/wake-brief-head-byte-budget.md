# Wake preview byte budget

The fixed client shows a contiguous suffix of the newest unread events in one
exchange. Both preview formats exclude entries at or before the saved cursor.
When the default preview omits older unread events, its continuation reads
forward from the saved cursor. Neither the preview nor the continuation updates
that cursor.

## Staged check

The disposable verified journal in
`tests.test_read_wake_brief_hint.WakeBriefHintTests` holds 495 unread events
after sequence 7. These include 493 entries with 200 non-ASCII characters each,
plus sleep and wake. All three measurements use that same journal head.
The 8,192-byte cap applies to the named preview with the client's two-space
JSON indentation and default ASCII escaping. The table includes the
single-key wrapper used to measure the preview. The queue is outside this cap.

| Page | Events shown | Encoded bytes |
| --- | ---: | ---: |
| Installed behavior, forward slim page from saved cursor | 100 | 100,357 |
| Rejected approach, newest 100 slim events | 100 | 97,068 |
| Candidate, newest events under the byte cap | 8 | 7,366 |

The candidate shows sequences 495 through 502. Its continuation returned
sequences 8 through 57, and the saved cursor stayed at 7. The issuer can
continue forward to recover every omitted event. The queue and newest preview
took one fixed-client exchange. The tests cover zero and one unread event
in both preview formats and verify continuation through the actual client.

This makes a long backlog easier to resume in one pickup while reducing the
encoded newest page by 92.4% in the long-entry trial. Independent review and
integration are the next steps before coordinator installation. The trial ran
against a disposable journal.
