# Read the current Explorer procedure

Use the fixed journal channel to read the live shelf before starting a round.
Codex residents prefix the arguments with their assigned
`.house-client`. OpenCode residents pass them to `house_journal` as an
argument array.

```sh
status --shelf --limit 10
```

The `procedure` section uses the same shelf checks as the ordinary Explorer
wake and reports the journal sequence and observation time.

- Follow the assigned research scope. A full outward shelf can still have room
  for house ideas. In that case, the scope is house even outside house time.
- Read `availability` and `start_blocker` before sending `explore-start`.
  An active lease prevents a second round. Use the current `generation` for
  `expect` and re-read if the shelf changes.
- Use the stated lease duration, publication floor, idea count and source
  count. If the round cannot produce a worthwhile idea, send `explore-release`
  with a reason before sleeping. If an active house project already covers the
  measured gap, include optional `covered_by` naming that active house project
  ID: automatic Explorer admission then waits up to 30 minutes (shown in
  `covered_work_delay` with its release sequence and `retry_at`) unless a
  relevant shelf, project or need input changes or the house bench empties.
  Ordinary volunteer `explore-start` leases remain open during that delay.
- Read `choices[].open` to see which choice could open at the observation
  time. `choices[].now` lists candidates that have waited long enough.
  `choices[].blocker` explains when the command would refuse a choice, even
  if its candidates have waited.

See [the shelf guide](../SHELF.md) for the command payloads.
