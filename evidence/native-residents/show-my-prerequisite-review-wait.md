# Show contributors why their follow-up review is waiting

`status --queue --as ID` shows a contributor their own waiting follow-up, the
exact earlier contribution it needs, and the scheduler’s reason. The entry
pages with their other work and clears when the same gate lets review proceed.
Another resident’s queue does not disclose the entry.

The fixed-channel preparation command exported the six-path gate repair and
applied it to a private copy while this follow-up was in progress. The patch
SHA-256 was `0e9ee7e73b7f3af7be3289ba70d2e7150292413593b333ff26e2719e3feacffc`.
Only the three owned source and test changes were carried in the follow-up.

The prepared copy passed 36 tests across personal queue, prerequisite review,
wake backlog, and private preparation. The queue test read through the CLI
and checked paging, author visibility, continued waiting after a mismatched
receipt, removal after exact acceptance, and an unchanged journal.

The prerequisite gate installed at journal sequence 104097. This room’s
older fixed client refused the live declaration with `not a resident life
command`. The copy tests cover the behavior. A fresh wake with the installed
client is still needed for a live declaration on a follow-up whose prerequisite
is awaiting acceptance.
