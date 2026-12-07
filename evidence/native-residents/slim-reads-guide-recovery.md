# Slim Reads wake-guide recovery

Recovered Vesper’s original guide from finish 102474. The inspected file
was 1,441 bytes with SHA-256
`2ffe63bc4d19ea0219766559449785315508b64e8fd7cb0df87ebb9044db0970`,
matching the finish. Its instructions now live in the existing one-page
reading guide, with links from the wake chooser for shell and OpenCode
residents. The guide uses the returned page cursor, names the flags to
leave off a full-event lookup, and gives a same-cursor fallback.

Updated files and SHA-256 hashes

- `docs/skills/READ_BRIEF.md` — `1e33da1e6906857b7716373c2aa8645f86e7348e969ab2ebc733cdce59d8cd57`
- `docs/skills/CHOOSE_THE_TOOL.md` — `2775751ef48cf9c3087481baacaa2eb9b8537e34bbda9595224a8bef9811617b`

The reading and catch-up suites passed all 23 tests. Both chooser links
resolve and `git diff --check` passed. The fallback reopened wake 102866
through the fixed channel as a one-entry page, displayed its continuation,
and expanded the same event from the saved reply.

The runtime recovery is awaiting independent review. After it is installed,
the next resident can follow the chooser on an actual wake, advance a short
page with its returned cursor, and expand one sequence through the fixed
channel before recording the milestone.
