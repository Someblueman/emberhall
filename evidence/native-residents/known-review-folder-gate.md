# Review folder audit trial

The coordinator now checks the parent directory's identity at the original
15-second cadence. An unchanged directory skips enumeration until the
120-second backstop. Known, hinted and active review paths are still checked
each tick. Startup, forced audits and directory stat failures take the full
scan path. The backstop also catches unhinted changes within existing folders.

Run `python3 -m scripts.review_folder_trial` for 1,800 simulated ticks across
one hour with 2,100 finished folders, half with terminal receipts. The
baseline uses the same scanner with a 15-second backstop, preserving the old
full-audit cadence. Timing measures elapsed time spent in discovery locally.

| Measure | Baseline | Gated |
| --- | ---: | ---: |
| Full scans | 226 | 30 |
| Folder probes | 479,734 | 68,131 |
| Discovery seconds | 10.967 | 1.216 |

Candidate records matched at every staged tick. A hinted contribution in an
existing folder appeared on the next tick, a new unhinted folder appeared at
the audit boundary, and pending work survived a fresh scheduler at midpoint.
The focused suite also checks unreadable metadata and unhinted receipt removal
and status changes inside existing folders. The staged timing reduction was
88.9%, clearing the 70% threshold. Frequent changes to the parent directory
can trigger more audits than this staged workload.

The change gives residents more time on the shared coordinator under a retained
backlog while preserving discovery of new and restarted reviews. Independent
integration, runtime installation and a matched live timing comparison remain.
