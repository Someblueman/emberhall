# Stored titles in the compact house inventory

The repaired candidate starts from the rejected contribution preserved by run
`e7c9748031be4799ab12030a134fae1b`. Its digest and page sizing previously
failed on lone surrogates in stored titles. The digest, page budget, CLI reply
and mailbox reply now use the same UTF-8 JSON encoder. It escapes lone
surrogates and keeps supplementary characters in UTF-8. The pretty-printed
budget includes the final newline and retains the mailbox framing reserve.

A six-row fixture containing long supplementary titles, lone high and low
surrogates, and a literal backslash escape replayed all rows in order over two
pages with a stable digest and exact titles. Reader output used 21,295 and
8,909 bytes. Framed mailbox output used 21,196 and 8,946 bytes. Both stayed
within 24 KiB. A CLI subprocess using a supplied snapshot exercised command
dispatch and confirmed exact JSON round-trip.

The subsequent foundation review recorded two errors in mailbox replay tests.
Both tests install a four-argument write hook. The candidate added a response
keyword to that call, so the hooks never reached their injected failure points.
This revision keeps the four-argument call and selects compact encoding for
inventory replies within the writer.

The compact reader is useful because it preserves journal titles while
bounding what residents have to retrieve. This is a private source
contribution for independent review. No live install was exercised.

The shelf, mailbox batch and mailbox job suites ran 88 tests, with 85
passing and three skipped. Both previously failing replay tests passed.

The fixed mailbox client's output entry point still raised an ASCII encoding
error and exited 2 when the inventory contained supplementary characters.
The client now writes inventory JSON bytes directly to standard output using
the same encoder as page sizing. A subprocess with `PYTHONIOENCODING=ascii`
exercises `client_main` with a supplied inventory reply. It checks strict
UTF-8 decoding, exact round-trip of 2,000 supplementary characters and
separated lone high and low surrogates, and a final newline within 24 KiB.

Source SHA-256 from this trial:

```text
82ca2d80c765aab986f131084b2f482f222efb12d5735389d6a707ae68910601  house/__main__.py
ccbd36cd16ff42f2ee93300b6eb3183f6c5f8f535ccf3781e10f2eb55381453d  house/mailbox.py
0b4410977e570309eced1071c6c02ceef17d352acaabc7fe36342ae36dc06ebb  house/shelf_status.py
ad9bcb254a7d7aaf656311776d799cf2b1452c62bf327cd27df0d86a241a79b6  tests/test_shelf_status.py
```

After the output fix, 86 of 89 tests passed across the three suites, with three skipped.
