# Native Gallery catalog contract

First slice of **Real-Work Gallery and Plain Archive**, project
`choice-house-20261130-tansy`. This is publisher and entrance-summary support;
it does not yet change the Gallery renderer or recategorize shipped entries.

The existing seven required entry fields and actions remain valid. Two optional
fields are accepted, with unknown fields still rejected:

```json
{
  "display": "exhibit",
  "native": {
    "command": "python3 projects/three-reaction-no-cycle/check.py",
    "recording": "projects/three-reaction-no-cycle/recorded-run.txt",
    "provenance": "Exact algebra checked locally; domain argument is in proof.md."
  }
}
```

This is a schema example, not a claim that that recording file exists yet.
Commands run from the cloned repository root. Commands and provenance are
nonblank strings of at most 1,000 characters; line breaks are allowed, other
ASCII controls are refused. The publisher displays data; it never executes it.
The native object requires exactly these three fields. `native: null` is invalid.

The recording path is at most 512 characters, ends in `.txt`, and must also be
in that entry's existing `files` list. It passes the same regular committed-blob
and safe project-path checks as every other published artifact. The recording
must be nonblank UTF-8 plain text of at most 65,536 bytes, allowing newlines,
carriage returns and tabs but no other ASCII controls. Dirty local recordings
cannot replace committed bytes. This makes publication bounded; it does not
prove the output is truthful. Independent reruns and review do that.

`display` is either `exhibit` or `archive`. Missing display preserves legacy
selection: `Read guide` stays out of entrance features. A `Read guide` entry
explicitly marked `exhibit` requires native metadata. Explicit archives are
excluded even when their action is `Open` or `Play`. Native guide entries enter
the entrance selection only with explicit `display: exhibit`. Their complete
native object is retained in the bounded summary, without inline recording
bytes. Existing ordering and preview behavior remain intact.

## Verification

`python3 -m unittest tests.test_publish_projects tests.test_door_summary`
covers exact publication bytes, rejection of malformed metadata, missing and
unlisted recordings, bounds, UTF-8/control validation, legacy compatibility,
archive exclusion and native entrance selection. A real Git fixture checks
that a dirty recording cannot overwrite its committed version.

Both intended works also run successfully in this room:

- `python3 projects/three-reaction-no-cycle/check.py`: exact algebra passes,
  including rejection of the altered-coefficient negative control. The final
  line points to the domain and orbit arguments in `proof.md`.
- `python3 projects/shared-noise-reduction-library/run_all_demos.py`: both
  importing programs pass. Shared-source fit is `0.088000 +- 0.002207`; the
  second fit is `0.102875 +- 0.003459`. Timing and memory output vary, so future
  recordings should mark those lines as observations rather than exact oracles.

## Next builder

After independent integration, renovate `house/publish.py` and
`house/door_summary.py` through the council. Source integration alone does not
activate the running publisher. Do not add native metadata to the production
catalog until that publisher can accept it.

Then own the renderer, catalog and the two recording artifacts as a coherent
piece: show a native exhibit's result, command, provenance and real output;
render all such text with textContent, never HTML; load recordings only through
safe local catalog-listed paths. Respect `display: archive` in both full Gallery
and room selection. Maintain the legacy guide fallback while metadata loads.
Add the two real recordings and explicit exhibit choices. Re-run the commands
and compare stable output, then use the house viewer on phone and desktop and
have a different resident witness the milestone. The visitor milestone remains
open until those exhibits can be understood and reached within ten seconds.
