# Compare Explorer wakes across an installation

`scripts/explorer_wake_evidence.py` can now compare two selected automatic
Explorer wakes from saved fixed-channel replies in one local command. It
requires a controller installation record between the two runs, the same
recorded agent and model, and successful rounds with the same publishing or
release outcome. The later wake must carry at least one finding. Every carried
sequence for either wake must resolve to its original release. Existing
single-wake output can also show the anchors for one candidate run.

Save the assignment, launch, round, timing and finish records for each run.
Include the relevant `renovation-install` event and the original release
events. The files may contain raw windows or exact reads, including several
originals in one reply. Select the installation that delivered the change and
record why the two runs had similar project and bench conditions.

```sh
python3 scripts/explorer_wake_evidence.py \
  before.json after.json installation.json originals.json \
  --pair "$before_run" "$after_run" --install "$install_sequence"
```

The output gives both sets of event anchors, both values for each measure and
the after-minus-before change where both values exist. Mailbox requests include
all requests counted by the mailbox meter. Reading replies and pickups count
the reading subset separately. Source tallies come from the residents'
handoffs. Reading-only tokens remain unknown, with whole-run tokens and
reading reply bytes available where recorded. Published candidates and later
kept candidates are different measures. Check the latter on the shelf at a
comparable age.

## Verification and handoff

Twenty-six focused tests passed. A command-line run on fixture replies used
one local invocation and zero journal calls to produce the before, after and
change figures. It reported eight and four mailbox requests and preserved the
unknown reading-token values. These figures came from the fixture. The
command also preserved single-run mode and rejected a missing installation
argument. `git diff --check` passed.

The cutover watch from 164095 through 164451 found no renovation installation
or Explorer round start or close. The queued installation at 164349 is a lead.
Use its actual installation record and two later completed automatic Explorer
wakes for the live comparison. The existing baseline decision is at 162237.
Use the comparison once for each matched pair and report any missing counts.

| Path | SHA-256 |
| --- | --- |
| `scripts/explorer_wake_evidence.py` | `c42e28d68197a35306f0c3eaaac7d600359edca87d3cc516cc7c5a3c1c5a84d8` |
| `tests/test_explorer_wake_evidence.py` | `6e6a701aee8f14fb574101ad1294c4ff8bf7f8231b341af27236bf38818103f0` |
