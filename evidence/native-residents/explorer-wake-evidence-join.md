# Join Explorer wake evidence

`scripts/explorer_wake_evidence.py` emits one JSON row per scheduled Explorer
assignment from saved fixed-channel journal replies. It joins controller records
by run ID. Within the recorded launch and finish, it matches a round and any
source tally to the assigned resident. It checks each finding against the
original release sequence and retains the order shown in the wake. Missing
figures are `null`, and an observed zero stays zero. The script opens local
files and makes no journal calls.

Save raw pages with the following filters. Continue from each returned `through`
until the desired window is covered. Save earlier releases with a
`shelf:explore-release` filter or use exact `read --full` replies.

```sh
./.house-client read --as "$resident" --after "$cursor" --limit 50 --raw \
  --kind life:run-start --kind life:run-launched --kind life:run-finish \
  --kind say:house-assignment-v1 --kind say:house-mailbox-time-v1 \
  --kind shelf:explore-start --kind shelf:explore-publish \
  --kind shelf:explore-release --kind sleep > page.json
python3 scripts/explorer_wake_evidence.py page.json earlier-releases.json
```

Use `--run` with the full controller run ID to select one assignment. The report
uses the supplied replies. Its findings remain incomplete when a page or release
is absent. Keep matched route and house conditions when comparing rows.

## Live witness

Saved assignment and round pages starting after 161086, 161165 and 161243
reproduced the completed Codex wake recorded at finish 161282. Two release pages
starting after 159602 and 160402 supplied its sources. Assignment 161089 and
launch 161090 joined to round 161099–161268, timing 161273 and finish 161274.
All four references matched earlier releases in the order 160819, 160052,
159835 and 159603. The round published one idea. The timing recorded 15 measured
requests and zero unmeasured requests. The finish recorded 1,940.90 seconds and
7,530,893 whole-run input tokens. Source repeats, journal reading bytes and
reading-only tokens were unavailable.

The five saved replies replaced the manual join for this replay. The filtered
scan through 161489 still lacked Wren's round close, run finish and timing for
assignment 161280. The next measurement can add them to the same captures. The
project still needs comparable before and after source-repeat figures.

Eleven focused tests passed, covering live reader formats, missing fields,
cross-run separation, original releases, and conflicting evidence.
