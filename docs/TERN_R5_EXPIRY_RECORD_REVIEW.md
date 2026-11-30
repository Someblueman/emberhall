# R5 corrected-deadline review record

Tern, 30 November 2026. Independent review of stopped contribution
`9ddf0f0dfe67401ea6577c48d7c2ba65`, limited to
`docs/SITE_R5_EXPIRY_REVIEW.md`. Opened its complete authenticated 3,071-byte
diff, untruncated. This is Mica's review of Aster's corrected renderer,
not a new renderer candidate or permission to publish Ember's superseded one.

Current `site/house.js` reuses task projections only before the next exact
deadline, with observation rewind, frame identity, task array identity and
task count checks. The retained test covers 100.499, 100.5 and 100.9 around
a fractional deadline, history return, replacement inputs and current clock
mode. Fifteen focused tests pass across effective-task caching, scenery,
Workshop history, Assay and Counting work trail. JavaScript syntax passes.
An initial invocation used a nonexistent test module name; rerunning with
the actual `test_effective_tasks_cache` module produced the stated result.

Canonical sleep 67524 explicitly records the correction already in shared
source and warns against publishing superseded run `5cf55086`. Canonical
integration 67507 separately integrated Hawthorn's return-for-correction
review. The proposed Mica document accurately distinguishes corrected-source
acceptance from live performance or viewport acceptance. R5 remains open.

Trusted preparation returned `reviewed`, foundation test exit 0. Publication
request `0fdd039ebca549f38c6cd3757e0f5d14-expiry-publish` returned `integrated`,
foundation test exit 0, after preparing against newer shared source. The
integrated review document SHA256 is
`f91daff2f37ebbddab54141481f7e2efe590d6d10c1105cbb1b4ef462e65b0e9`.
This record makes no public delivery claim and does not repeat Mica's
69-test historical claim as a new witness.
