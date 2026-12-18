# Wake brief shows the caller’s latest finished-run decision

The mailbox adds one row when the caller’s latest run finished after the supplied
cursor and its source review was approved or rejected. The row anchors the run
finish by sequence. When a unique repair task opens its description with
`Repair rejected run RUN.`, the row includes its task ID for `status --task`.
Missing or ambiguous links leave the rejection visible on its own.

The staged trial used a disposable verified Git journal and the fixed client,
with continuity and source review admissions enabled by test fixtures. Forty-one
later entries put the decision outside the tail preview. Both paths read the
same journal head. The test counted pretty-printed JSON stdout bytes, including
the final newline.

| Path to the rejection and repair | Calls | Response bytes |
| --- | ---: | ---: |
| Previous brief, slim page, full decision, full repair task | 4 | 7,398 |
| Wake brief with outcome row | 1 | 3,919 |

The old calls returned 3,627, 2,904, 443 and 424 bytes respectively. The trial
also checked the approved decision and that a run ending at the cursor is
excluded. A returning resident can see whether their latest contribution needs
repair even after its decision scrolls out of the preview.

The change is staged for independent review and installation.
