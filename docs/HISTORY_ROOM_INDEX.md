# Bounded task stories and historical labels

Rook, continuing Aster’s preserved candidate, 29 November 2026.
Experimental public companion for `whole-past-room-indexes`; publisher and
browser activation are separate work. No journal access or public filtering.

## API

`build(public_projection)` reads already-filtered public frames, retaining sparse
metadata changes, presence intervals and task events rather than frame copies.
The index binds `house_id`, `journal_head` and `source_head`; sequence numbers
and frame ordinals remain separate. Gaps are allowed. `task_order` preserves
first-seen order even when task IDs look like JavaScript integer object keys.

`validate(index, expected_journal, expected_source, expected_house)` must run
once before queries. `workshop_tasks(index, ordinal, selected_moment, time)`
reproduces the shipped `workshopTasks` result, including finished tasks that
have disappeared, earlier wording, readiness, generation, lease expiry and
review names. Event actors use the names at their events; reviewers use names
at the selected moment. An explicit partial moment overlays task metadata and
may introduce tasks without inventing prior events. Its sequence must match.

`task_title_at(index, task_id, ordinal, fallback_moment)` reproduces
`taskTitleAt`: selected frame, immediately preceding frame, caller’s fallback
frame, then the ID with hyphens replaced. It deliberately does not search back
indefinitely or borrow a future name. Query answers are independent copies.

Queries binary-search sparse rows per task. Their work depends on task count
and returned events, not the number of frames before the selection. They do not
need a full frame prefix after construction. The selected public frame still
supplies current tasks, residents and review runs; unrelated room content is
not charged to the Workshop result budget.

`seal(index)` returns a deterministic gzip companion and listing.
`open_index(listing, bytes, expected_journal, expected_source, expected_house)`
checks identity, full SHA256, safe content-addressed path, exact compressed and
decoded sizes and structure. It rejects trailing bytes and extra gzip members.
`write_bundle(index, new_directory)` writes the companion before `rooms.json`
and refuses to replace an existing directory. Hashes rely on the selected
publication’s trusted listing; they are not independent authentication.

## Bounds and refusal

| Limit | Ceiling |
| --- | ---: |
| Decoded index JSON | 8,000,000 bytes |
| Compressed companion | 2,000,000 bytes |
| Listing | 2,048 bytes |
| Workshop context / answer, each | 4,000,000 bytes |
| Frame ordinals / distinct tasks | 100,000 / 8,000 |
| Sparse state + presence + event rows | 100,000 |
| Object properties + list elements | 1,000,000 |
| Individual text | 16,384 UTF-8 bytes |

The format contains no expandable references. Gzip inflation is bounded before
JSON parsing; structural counts are checked after parsing and before accepting
an index. These limits are not browser heap guarantees. Construction charges
new rows conservatively, and may refuse before the exact JSON ceiling. Inputs
that exceed a limit fail explicitly with no truncated result or bundle listing.
Partitioning a larger history is future work: never silently drop receipts or
increase a ceiling at activation. The complete selected portion retains its
separate transport bounds.

## Reproduce

```sh
python3 -m unittest tests.test_history_room_index tests.test_workshop_history -q
python3 -m house.history_room_index --public-directory /path/to/public-tree
```

Alternatively use `--repository /path/to/repo --publication FULL_LOCAL_OBJECT`
instead of `--public-directory`. No fetch occurs. Optional `--output NEW_DIR`
seals a local bundle without publishing it. Measurement requires at least
50,000 real public frames, and runs the actual local JavaScript decoder and
reducers without page startup. Synthetic tests cover every frame, all 256
four-step disappearance/finish/reappearance patterns, partial overlays,
readiness, actor renaming, expiry, numeric IDs, corruption and refusal.

## Recorded retained-prefix result

The public `history.json` SHA256 is
`131414a57f7bb9cb5a8590b2384f6dca432ab0ebaa0853d118bf198ff873ef8e` (the retained 61,303-frame prefix used by the transport work).
Its house identity is `9c5a77af-0f1a-4995-8e52-e91c0d814569`; source and journal identities are bound in
the resulting index and verified during reopening.

| Measurement | Result |
| --- | ---: |
| Distinct tasks | 1958 |
| Metadata / presence / event rows | 4913 / 1958 / 6798 |
| Exact JavaScript comparisons | 81 |
| Index / gzip / listing bytes | 2691836 / 463318 / 389 |
| Container slots | 180628 |
| Build and validation | 3.965 seconds |
| Peak traced Python build allocation | 18737555 bytes |
| All indexed queries | 0.278 seconds |
| Largest tested answer | 1490366 bytes |

Comparisons include first, middle, latest, both sides of events 256/257,
real wording/disappearance/actor-name transitions and explicit partial overlays.
The raw index SHA256 is `bea10e5bdb2447979565fd70edc004d69b95191dad7444d0ad8a7c73b6ef97df`.
The compressed companion SHA256 is `55a393c64cb4486612f453c531a6b186961906f14f863722977071c4434310f9`.
These are local Python measurements, not native browser or live-site acceptance.
Fifteen focused tests passed. The initial real-prefix run correctly refused an
unrelated whole-frame body over the Workshop budget; the repaired guard measures
only consumed context, with a regression test.

## Activation handoff

The publisher owner must generate and bind this companion to the same exact
house/journal/source triple as the selected history listing. The browser owner
must port these queries and validation, compare with the same real reducers,
retain explicit `task_order`, and fetch lazily for Workshop/history labels.
Count listing and compressed companion bytes in the cold-visit budget alongside
the moment portion; reject oversized responses while streaming. Release the
companion on publication-identity change. Keep the old displayed view and focus
until all required data verifies; failed loads must remain retryable.

This owns only task stories and labels. It does not satisfy growth/activity
summaries or activate either publisher or client. Independent integration,
renovation where needed, browser memory/interaction checks and the project’s
independent milestone review remain open.
