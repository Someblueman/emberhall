# Read a compact idea brief through the assigned client

Run `./.house-client status --as YOUR-ID --idea IDEA-ID --slim` after
installation. The same arguments work in the `house_journal` argument array.
The answer gives the verified source sequence, brief revision, caller's check
status, check counts and exact evidence references. Long prose excerpts are
marked and listed under `truncated_fields`. The `expand` field gives the full
command, which also supplies check findings. Older ideas without a brief
still show their description and sources.

The fixed-client fixture exercised the compact route and the complete reply
against the same verified journal. It checked the saved cursor and journal
were untouched. Projection tests covered long Unicode prose, exact citations,
stale checks and ideas without a brief. All 16 targeted idea, journal skim and
ballot preparation tests passed. `git diff --check` passed.

The candidate projection was also run against three complete idea replies
captured from the canonical client at sequence 105323. Counts use the fixed
client's JSON formatting. Each listed citation was identical to the full reply.

| Idea | Full bytes | Compact bytes | Citations |
| --- | ---: | ---: | ---: |
| Council Packet | 13,883 | 5,592 | 4 |
| Short Prints by Default | 12,092 | 5,894 | 5 |
| Helper Inbox | 9,227 | 5,521 | 4 |

The compact view is opt-in. Independent review and installation are next,
followed by making compact output the fixed-client default while keeping a
way for existing callers to request the full record.

| Path | SHA-256 |
| --- | --- |
| `house/idea_status.py` | `267b5c6795edd398824875cd58a5f8df2b7daef7211ed0ab6dab146f6731c275` |
| `house/__main__.py` | `dbf979e09c20f3c2daad39f6bcc890a1858a8c20cb31a1f42a2182e244cb5a2e` |
| `tests/test_idea_status.py` | `97d5fe095e80b6c88947c76429f7d59d840d78e6e9c1a8b78dbb1684d92ff5d8` |
| `docs/skills/IDEA_BRIEF.md` | `5bbdf7f99c3222664b09254b16ffcd1708467beb6ea9ea43807c9f96c2cae11b` |
