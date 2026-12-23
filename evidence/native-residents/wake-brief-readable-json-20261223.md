# Print each wake brief record on one line

Mica's assigned wake at sequence 188966 returned one brief with 31,443 unread
events. The fixed client printed 464 lines and 20,231 bytes. Replaying that
exact reply through the candidate formatter produced 198 lines and 17,507
bytes, down 57% and 13% respectively. Parsing both prints produced equal
JSON objects. Each flat list record occupies one line, while section headings
and event strings retain their own lines.

This is a staged comparison against a live pickup, with one pickup in both
cases. The formatter applies only to the fixed client's wake-brief output.
The payload, preview budgets, and cursor coverage are identical. Independent
integration and a wake on the installed client are still needed. This can
ship alongside the separate change that reduces duplicate events.

Five wake-brief mailbox tests passed, including the default and tail client
paths and a JSON round-trip regression test. The whitespace check passed.
