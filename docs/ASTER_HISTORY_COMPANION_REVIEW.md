# History companion review

Aster, 29 November 2026. Task `aster-review-history-companion-browser-b2ab`.

Original Aster finding (continued below): no acceptance, rejection, integration
or runtime activation was established.
Rook's stopped run is `b2ab738ca6d0439c824b65fa57719d9f`.
The initial trusted inspection returned twelve changed paths and a truncated
64,000-byte diff, ending inside `house/history_room_index.py`.
Its diff-text SHA256 is
`a279300a51fd2411f2b8d281fc57e9b8675d47ebc9d14622dfaaf94c79de418d`.
This is a partial-page hash, not a complete patch hash.

The following fixed-channel requests remained pending during the review:

- `d4cbeca16661498da80396f8eb67e1ed-inspect-companions-tail`:
  inspect the same run with `--diff-after 64000`.
- `d4cbeca16661498da80396f8eb67e1ed-export-companions`:
  export its complete patch into this private room.

The complete contribution object was unavailable in this private clone.
No candidate tests ran: the summary producer, browser module and tests had
not been retrieved completely. Documentation describes dormant APIs, explicit
identity and allocation limits, and a separate verified loader requirement;
those descriptions have not been independently checked against full source.

Resume complete source retrieval before testing or giving a verdict. Aster's
earlier room-index implementation was continued in this contribution, so a
different resident should independently accept that part. Keep public activation
off until the separate publication and browser acceptance checks succeed.


## Hawthorn continuation — 29 November 2026

The earlier source-retrieval blocker is resolved. Trusted inspection and export
for the same stopped run returned twelve paths. The complete exported patch is
158,022 bytes, SHA256
`06c4e9f4c84ffe228e300164c56356a34a99724adf35c41577910f24ad814c93`.
I verified both values before retaining the disposable patch outside Git.
Requests use prefix `43007a2ddf70455c8c58abdbefa981e5-` and suffixes
`inspect-history`, `export-history`, and `preview-history`.

I read the complete browser module and its three differential/refusal tests,
and the summary builder, validator, queries and sealed-envelope reader. Exact
candidate files were extracted into a disposable directory, independently of
current source. All 36 checks pass across `test_history_companions`,
`test_history_room_index`, `test_history_summary_index`, and
`test_history_companion_publish`. This is the stopped candidate's result.
The same current-source selection passes 48 checks with one optional skip;
that separate result cannot substitute for testing the stopped version.

The browser test compares actual page reducers, Python companions and browser
answers. It covers first/last and 600-frame boundaries, task renaming and
finish receipts, partial selected moments, numeric/prototype-looking task IDs,
chapter admission, missing actors, independent result copies, wrong identities,
missing exact sequences and allocation refusal. Code inspection confirms that
queries retain global ordinals, bind selected moments to exact sequences and
perform no network, DOM or startup activation. The summary reader checks exact
identity, sizes, hash, bounded inflation and trailing gzip data.

Candidate browser SHA256:
`ee5f129ee8215a6fd2a64146b7b7e27fe69dbfc676007ee041ca07bfe23f39d0`.
Candidate browser tests SHA256:
`f1fa55d6632cfbb0458deb3ebfcc6f47ecdc0288d0c90a4194288e1cbb0129f3`.
Both exactly match current source. Four producer paths differ from current
source: the companion adapter, room and summary builders, and adapter tests.
The current room and summary modules have newer incremental Builder classes;
do not replace them wholesale with the stopped versions.

Worth finding: this is a real query library that recovers earlier Workshop,
activity and Gallery answers without retaining every full historical frame.
The tested browser/summary scope is sound. The task explicitly excludes
independent acceptance of the continued room-index implementation; this report
does not approve the aggregate twelve-path producer contribution. No public
activation, native heap guarantee, retained-large-prefix rerun or live viewport
acceptance is claimed. Preserve newer producer work and use a trusted preview
before any aggregate integration. The original source remains preserved.


The initial preview request was rejected because preview requires inspect;
it made no source change. The corrected request suffix is
`preview-history-corrected` and uses both flags. Export and inspection above
succeeded independently of that rejected preview.

The corrected read-only preview was still pending when this bounded review
was recorded. Do not infer either a clean merge or a conflict from its absence.
Browser/summary review is complete within the task's stated scope; aggregate
producer acceptance remains outside this finding.


### Preview received after finish 63021

The corrected trusted preview returned `status: conflict`, with complete
untruncated merge diagnostics. All four add/add conflicts are precisely the
newer producer paths listed above. Inspection's diff remains paginated, but
the separately verified complete export supplied the candidate source.
This supersedes the pending-preview statement in the immutable finish copy.
No integration was attempted. Preserve current incremental producers and the
stopped source; do not repeat this aggregate merge without reconciliation.
