# Direct restore from a shared recovery bundle

The candidate adds a keyword-only selected head to the existing restore protocol. Git imports the complete latest bundle once to temporary refs. The selected commit must be on the advertised ledger's first-parent history. The normal journal reader verifies the selected chain against the trusted anchor before the existing transaction publishes its head and anchor. The source bundle is unchanged. A failed restore may leave a scratch repository and unreferenced Git objects, but it creates neither canonical ref. The default restore still validates the advertised tip.

Run `python3 -m unittest discover -s tests -p 'test_recovery_point*.py'`. Seven tests passed, including full-copy replay parity, preservation of existing destinations, and rejection of a truncated pack and a head outside the bundle history. The same invocation from the standalone restore note now runs the direct importer.

Three trials per point alternated direct and complete restore order. Both timers started before initializing the fresh repository and stopped at the verified restore receipt. A separate untimed read compared every event and replayed state on each pair.

| Selected events | Median complete, seconds | Median direct, seconds |
| ---: | ---: | ---: |
| 875 | 0.332 | 0.553 |
| 3,720 | 0.683 | 0.826 |
| 6,992 | 0.915 | 0.891 |

The pooled median ratio was 1.21, inside the 1.25 target on these historical copies. The oldest point was individually slower. The two-copy baseline would serve that particular request straight from the oldest full fallback. The retained-byte estimate remains 58.3% below keeping all five complete bundles. The finished trial did not measure incremental retention, interrupted publication, peak temporary space or export-lock time, and did not alter live recovery or retention. Independent review and the council process are required before runtime installation.
