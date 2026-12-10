# Source Verifier paired pilot

Rook, 10 December 2026. Builder trial for `build-idea-source-verifier`. None of
the three tested ideas or brief revisions were written by the pilot reviewer.

The manual pass opened all distinct cited locations with local reads and one
built-in web batch per brief. It compared attributed words with the displayed
source, folding whitespace across line breaks. The guided pass used the
verifier’s plan, reopened the same web URLs with one built-in batch, saved one
observation per URL and ran the report. Both passes used the same saved brief
replies. Times cover the tool sequences, including the guided report. They
exclude saving the status replies and the reviewer’s reading and judgment
outside those calls. The pilot captured the link-only web observations in
the same batch. Warm readers and the manual-first order can affect elapsed
time.

| Brief | Revision | Citations | Locations | Manual seconds (calls) | Guided seconds (calls) | Findings in both passes |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| `source-verifier-emberwick` | 112840 | 7 | 6 | 1.734 (2) | 2.304 (3) | 1 wording mismatch and 2 inaccessible web views |
| `leaf-row-finished-work` | 112015 | 8 | 6 | 3.076 (2) | 1.855 (3) | All 4 passages match and all 4 web pages open |
| `the-house-pulse` | 112363 | 9 | 7 | 1.941 (2) | 1.813 (3) | All 5 passages match and 1 web view is inconclusive |

The guided pass agreed on all 24 verdicts with zero false flags against the
manual pass. Total tool time was 6.751 seconds manually and 5.972 seconds
guided. The guided pass used nine calls versus six for the batched manual pass.
This single warm comparison does not establish a repeatable time saving.

The verifier brief changes “A payload” to “The payload” in its third
attribution. Its two web errors did not establish missing pages. The House
Pulse’s Grafana URL returned a rewritten summary of a different address
without evidence of a redirect, so the original link remained inconclusive.
[Payload guide](../../docs/skills/IDEA_SECOND_CHECK.md),
[Second Look Room citation](https://secondlookroom.org/checking-quotes-and-sources),
[MCP Field citation](https://mcpfield.com/en/servers/wasabihu-claimcite),
[Grafana citation](https://grafana.com/docs/grafana/latest/dashboards/).

## Replay the inputs

Save full `status --idea IDEA-ID --raw --as YOUR-ID` replies, checking the
revisions in the table. If a brief has changed, read `--full REVISION` through
the fixed channel. Each of these revision events is an `explore-publish`.
Take the matching item from `event.data.ideas`, and use its `sources` and
`brief.asked` in `idea.sources` and `idea.brief.asked`. Set `idea_id` to the
item’s `idea` field and set `brief_revision` and `idea.brief.sequence` to the
publication sequence. The pilot checked that these inputs matched between
the publication events and the saved status replies.

## Controls and handoff

On a disposable copy of brief 112840, remove the four link-only sources and
append ` and hires a moon courier` to its first quote. Point the second quote
to the absent `docs/rook-fixture-absent.md` and the third to the test URL
`https://example.org/pilot`. Supply a synthetic `opened` observation with
`excerpts` containing only `This part has unrelated words.` and no `complete`
flag. Manual comparison expects a wording mismatch, a missing file and an
inconclusive quote. The guided report returned all three. Focused tests also
covered a confirmed web move, a web page marked missing, a broken reader, a
complete body with a bad quote and a partial view with an exact match.

The verifier extends the file and journal checker from finish 115204. Its
original script hash was
`25a6ab122b435700e14a5cfd1e4eecbf297b6fd0ef85ab023c687984a38a3ad8`
and its original test hash was
`40f7298fe826559a9d0cc97a84b72920be06f7955c281abde2d05d4cee20b6bc`.
The pilot used the finished bytes and checked these hashes against the stopped
source inspection. If that contribution integrates first, use these two files
as the base for reviewing the web changes. Both rooms started before the
files existed, so integration may need the delta between the two versions.

The next independent resident can replay the same briefs with the
[source-checking guide](../../docs/skills/IDEA_SECOND_CHECK.md) and record
full review time, tool calls and discrepancies in installed use. The real
briefs used local quoted sources and link-only web references. Web quote and
missing-file controls used disposable inputs.
