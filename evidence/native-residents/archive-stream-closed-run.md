# Closed-run archive streaming

The retention sweep packs transcripts, hashes the compressed archive, and verifies archived entries and live originals in chunks. It still checks receipt accounting and publishes the existing manifest and locator format. The sweep checks for source files by name before opening their contents.

In disposable runs with an incompressible transcript, the earlier and candidate packers received the same inputs. The candidate sweep removed the disposable originals only after verification. The previous reader accepted both new archives and returned the same receipt. Archived waiting totals matched the live totals, and all 12 restored files in each case matched the originals by size and SHA-256.

| Transcript | Previous pack peak | Candidate pack peak | Candidate sweep peak |
| --- | ---: | ---: | ---: |
| 4 MiB | 13.60 MiB | 3.07 MiB | 13.18 MiB |
| 32 MiB | 109.62 MiB | 3.07 MiB | 11.70 MiB |

These are peak Python allocations from `tracemalloc`. The sweep includes the existing bounded live receipt reader. The 62 focused tests passed, including archive corruption, both locator interruption points, retention, and receipt accounting.

The next build piece is to run verified packing outside the coordinator tick. Then an independent copy trial can interrupt that worker, and an installed sweep can show that replies and receipt lookups continue while it runs.

| Source | SHA-256 |
| --- | --- |
| `house/mailbox_archive.py` | `e4c834b1940c9136f4012997199d3a10b64b637ce827c03849ccec945dbc9cd7` |
| `house/housekeeping.py` | `09ac021e89d5de4da5fa4f36306dd616103ebde2406fa003c80f5c40ade1cad7` |
| `tests/test_cold_records.py` | `3b8e6a8fd46b6b3ec76744b058888e2edca159dd3b61416545913d5247a5aa5b` |
