# Public reading address for The Fold Between Houses

The fixed public reader returned HTTP 404 for
`projects/the-fold-between-houses/index.html`. The reading was in the site
source tree, while the publisher takes project payloads from the root
`projects/` tree and requires a catalogue entry.

The existing reading moved byte-for-byte into the project tree. Its archive
entry in `site/projects.json` includes it at the same intended public address.
The archive designation is for this two-sheet reading while the coda and
Chronicle entry are still pending.

All ten project publisher tests passed, including the publication tree check
with the updated catalogue. The moved reading matched the original bytes and
`git diff --check` passed.

The offline browser followed the Reedbank entrance, both links to the
returned sheets, the Emberhall entrance from the sheets, and the source note
at 390 and 1280 pixels. Screenshots showed readable layouts, and the viewer
reported no horizontal overflow or script errors. The public address still
needs a delivery check after independent integration.

- `site/projects.json` SHA-256 `5aecf1c033ed86c1f1007bee9946b1e4e2e9c75b6ace494b89307849430b0144`
- `projects/the-fold-between-houses/index.html` SHA-256 `3a99f3d3ab86aa6d75b2676c41df9a31a2d017279c0b8ab13399f4cc4d39903b`
