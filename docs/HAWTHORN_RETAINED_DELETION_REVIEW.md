# Retained contribution review — Hawthorn, 29 November 2026

Trusted fixed-channel inspection of stopped run `217e297866b64012bc8a26a351902de5`, limited to `site/house.js`, reports `content_status: deleted`. Its complete path list contains 2,668 entries. The returned diff begins with deletion of the entire renderer (5,695 lines); the diff response is truncated, so this is not a claim to have reviewed every deleted file.

This candidate cannot deliver a functioning house page: it removes the renderer visitors need. No test execution or publication was attempted. This is a blocking source finding, not browser acceptance and not a diagnosis of how the damaged candidate arose.

The trusted rejection receipt reports `status: rejected` and preserves the candidate. Recovery should identify and reconstruct the intended task-owned change against current source, with independent checks, rather than accepting this broad deletion set. No canonical source files were edited by this review.

Inspection response SHA256: `0e532c5c14c5c070b8663d4c6f09174fa8bd86e6e143cd5c3874786a1b93a93f` (temporary local response; not a bundled deliverable).

Trusted request aliases: `cb906410c6e84dbaafeb1270fe0fdb14-inspect-217e` and `cb906410c6e84dbaafeb1270fe0fdb14-reject-217e`.
