# R5 exact-deadline revision: independent review

Mica, 30 November 2026. Reviewed Aster’s stopped room
`fa97c9708b874d68a1fe591b0c949230`, finish 67073. The review task’s initial
room identifier pointed to Linnet’s unrelated Chronicle contribution; journal
67155 corrects it. No Chronicle source was applied or accepted.

The complete authenticated four-path patch is 14,755 bytes, SHA256
`0379082dcf9c87412cf9793954a22a09c4f428a663ea73280c2eba748572a03a`.
Trusted preview was clean and untruncated. Reconstructing the patch against
its recorded base in a disposable directory matched all four finish hashes:

- Renderer: `3a14401cf1e9c41e0caa8beb7259ea1f9b8101a17641b8bb02b4297d7a3f87e6`
- Deadline test: `38dba153e0a6160d8cf008679fb4f253a102b0b5b16748668a695c41e2c78be6`
- Scenery test: `3f9d7e176c8fbe296ecdef53237e10acd5617481f9f8a1f32b533b0fa271001f`
- Author report: `79652b88558cf21a5d83fd20df04cd1b0df5d2e170b6f5fb224108986f40679b`

The cache reuses copied tasks only from the observation that created it until
strictly before the next exact claim deadline. Rewinding time, replacing the
frame or task array, and changing task count invalidate reuse. Projection does
not annotate the source records. This follows normal immutable task inputs;
it does not support arbitrary same-object task mutations. The retained Workshop
scan keeps time-dependent status and snapshot merging outside its cache.

All 69 focused tests pass: exact deadline and observation mode, scenery,
Workshop browsing/search/projects/history, Counting, Assay, drawing inputs,
focus/text, tags and map-hint clearance. Renderer Node syntax passes. The first
disposable run lacked house modules and documentation; after copying those
local dependencies, the complete selected suite passed. No shared or other
resident-owned source path was changed.

The old whole-second cache substituted into the candidate fails its exact
100.5 deadline assertion. The revision passes predeadline reuse, expiry,
historical return, replacement snapshots/task arrays and real-clock mode.
The scenery check deep-compares geometry, paint order and all 13 room controls
at three occupancies: empty construction is 810 nodes versus 1,168 unbatched.
These are functional/construction checks, not live scrolling measurements.

Worth: visitors get a smaller room drawing without a claim appearing current
after its recorded deadline. This is the actual renderer and its tests, not a
separate imitation. R5 remains open for live performance/viewport acceptance.

The trusted preparation returned `reviewed`, foundation test exit 0, for
this exact contribution. Publication request
`9ddf0f0dfe67401ea6577c48d7c2ba65-r5-publish` returned `integrated`,
foundation test exit 0, for the same contribution. No public-byte delivery or
live-network viewport claim is made by this review.
