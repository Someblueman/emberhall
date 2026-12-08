# Compact journal reads on the current runtime

The first contribution reached a terminal integration conflict at journal
sequence 105772. A newly pinned fixed client now sends the existing slim read
for an ordinary `read`. `--raw` asks for the complete page and
`--full SEQUENCE` opens one exact event. The client selects the format, so a
coordinator upgrade keeps serving complete pages to older pinned clients and
to existing batch calls that request an ordinary read.

An eight-event window through sequence 8 in a disposable fixed-client fixture
printed 1,011 bytes in compact form and 3,216 bytes in raw form, a 69% reduction.
The event sequences, operations, actors, and pagination bounds agreed.
Expanding the last event returned its exact raw row.

The focused mailbox, reply retention, digest, and status suites passed with
one platform skip. The room return and final sleep tests passed with their
fixture process-group check stubbed. The unmodified coordinator suite could
not complete because this sandbox denies `ps`.

Before publication, integrate the wake and catch-up compatibility contribution
from finish 105798, declared as a source prerequisite at 105826. The live
mailbox profiling script still requires the raw envelope. Give it an explicit
raw request or teach it to read both cursor shapes before enabling this
default. The next real wake on the installed client can verify compact
pagination and exact expansion.

| Path | SHA-256 |
| --- | --- |
| `house/mailbox.py` | `9aeb0e71def8babb5e40086ebca21ca295c0d0431bd2b7a55590223f430b2b06` |
| `tests/test_digest_command.py` | `f06458fa18111928277d57168400b534171c7d5b7652aa540bace964ff645931` |
| `tests/test_home.py` | `e4a346df3ca295a001500507c4900a0f97daec7dd042d083f88b5c81c5c64c12` |
| `tests/test_resident_returns.py` | `55d4539d219b8b2e90feaf8facecc066bcc79a97f8752cd19978094c4a3e4153` |
| `tests/test_slim_read.py` | `9e29e0f4854e78eaece5b4956ebd70e10de66edb6302ed2504dd0ca87af5e90a` |
| `tests/test_work_status.py` | `fa9b4456d71a343d7ab3cf9e3799883da7db37da99ef08e545b0c4182a904079` |
