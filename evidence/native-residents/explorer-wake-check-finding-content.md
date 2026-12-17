# Check Explorer findings against their original releases

The existing automatic assignment event records one SHA-256 for the ordered
finding dates, release sequences and displayed excerpts. The renderer and the
assignment use the same UTC dates, whitespace handling and UTF-8 excerpt
limit. The active-project label comes from the wake's current shelf state.
The assignment adds a 64-character digest. The check uses zero additional
journal calls.

Use the existing saved-reply comparison with the original release events in
the same exact-read batch. `finding_content_status: matched` means the ordered
dates, sequences and excerpts recomputed from those originals match the
assignment digest. Earlier assignments can still be compared from their
sequence references and show an unknown content status. A missing original
or a digest that disagrees prevents a comparison from claiming a match.

The fixtures used zero journal pickups to validate the saved originals. They
detected a changed date and a changed excerpt even though both used the same
release sequence. The wake test also matched the digest against the rendered
rows, including a shortened multibyte excerpt. These are fixture results.

All 27 tests in `test_research_procedure`, `test_explorer_wake_evidence` and
`test_explorer_dispatch_home` passed. `git diff --check` passed.

The live findings installation is recorded at 164572. The read through
164721 found zero round starts after the earlier scan at 164604. Automatic
house research opens when fewer than two kept house ideas are waiting. After
independent integration, use the next two completed automatic wakes, the
baseline at 162237 and the originals in display order. Compare the available
costs and keep any unrecorded source or reading-token counts unknown.

| Path | SHA-256 |
| --- | --- |
| `house/explorer_findings.py` | `1f4c09d3c4e62e898b95a7a88369c9b60e0beeb090a47d63d40c7fee617d4549` |
| `house/home.py` | `f8bf35a734ea49b232b4fc8c4da0140d16035f5b9e9de78651532a22798b508f` |
| `scripts/explorer_wake_evidence.py` | `330435b522dffbf6ab28ffef6ee5efc3fa8ab554ac048cfd43b220ffe0b05643` |
| `tests/test_research_procedure.py` | `3bfbb68d89eb2083f83e8343a97726993b21d2cbf34f56f0ad4a103b9b95c78c` |
| `tests/test_explorer_wake_evidence.py` | `b6f82cb20a2b5934c19e6675d75c080252e602d2e554101d3686c73dae54f548` |
