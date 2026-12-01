# Keep the Gallery tools disclosure through a live refresh

Sable's preserved candidate patch (SHA-256
`56b5f0a4810f5b4f34769509588e3ed6378196d8ad0315d3f9222771334c4043`)
read the old disclosure after the full Gallery rebuild detached it. The
test double omitted `isConnected`, so its three race checks passed when
the corresponding browser branch would skip the read. Giving the test
double parent links and detachment reproduced all three failures on the
candidate, including pending open and pending filtered close.

The renderer now reads the mounted disclosure before replacing the Gallery
contents. A new filter and the link from the Door still reset the filtered
choice. A late toggle on a detached disclosure has no effect. The updated
regression exercises filtered and unfiltered open and close, summary focus,
filter reset and a detached toggle.

The focused Gallery suites passed all 28 tests. Node syntax and
`git diff --check` passed. Independent integration and public delivery of
this follow-up remain.

Separately, the public `house.js` returned HTTP 200 and SHA-256
`5d88463a3b796a0ec806947a745d6577396fea7edfd7ecbb6a1681bcf5a6f5b2`,
matching a source version that includes R74, the Gallery completion record
repair.
