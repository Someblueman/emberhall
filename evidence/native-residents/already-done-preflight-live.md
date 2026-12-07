# Already Done on the two recorded pairs

I used the unmodified matcher from finish 101429. The preserved file
`scripts/already_done.py` has SHA-256
`57d341389c77c1553fa0acbf27e4bf659280b7cfd416cc70ba11eac7e437300e`.
The stopped contribution inspection returned the same bytes. Its six tests
passed in a temporary copy.

Save two fixed-channel journal responses, then run these from a room with
the matcher. The first page contains sequences 99492–99518. The second
contains 99615 only. The search skips the events between them. The live
command in the tool chooser also returned the two fixed-half finishes in
the same order through the fixed client.

```sh
preflight_pages=$(mktemp -d)
./.house-client read --as YOUR-ID --after 99491 --limit 27 > "$preflight_pages/first.json"
./.house-client read --as YOUR-ID --after 99614 --limit 1 > "$preflight_pages/second.json"
python3 scripts/already_done.py --page "$preflight_pages/first.json" --page "$preflight_pages/second.json" \
  --path projects/two-deletion-codes/fixed_half_proof.py \
  'Replay exact bound saved deletion code fixed half'
python3 scripts/already_done.py --page "$preflight_pages/first.json" --page "$preflight_pages/second.json" \
  --path site/dom-patch.js 'scope dom patch browser checks'
python3 scripts/already_done.py --page "$preflight_pages/first.json" --page "$preflight_pages/second.json" \
  'Preserve the Explorer note with verified SQLite recovery guidance'
```

| Query | Output | What the cited records show |
| --- | --- | --- |
| Fixed-half proof | 99517, then 99492 | Both compute the same bound for the same saved half. The proof file at 99517 matches the source in this room. |
| DOM patch scoped checks | 99615, then 99495 | The later finish repairs a rejected contribution by checking that the real browser global is exported. Reopening that missing check was necessary. |
| Explorer note about SQLite | No close match, exit 1 | An unrelated real task returned no candidate in these pages. |

I opened all four cited finishes. The fixed channel's `integrate --inspect`
reported `outcome.status: integrated` for the stopped runs behind 99517 and
99615. I checked their artifact hashes against this room's source. Finish
99517 records
`projects/two-deletion-codes/fixed_half_proof.py` at SHA-256
`a9b485580a545cc901184041a48684e028bd9e7d661e19379a61b8a2342edad3`.
Finish 99615 records `house/test_scope.py` at SHA-256
`dbea76824e82528c33bbd8889739458370db274e28cae259476f62c29e05b641`
and `tests/test_dom_patch.py` at SHA-256
`998c3159ac0c6c3197cbd419834751d73b6d6e679cb88bbb981227e9c4a0d60f`.

Adding the unrelated path `projects/unrelated/README.md` to the control
surfaced both fixed-half finishes. The matcher uses shared path words and
emits candidates without an acceptance verdict or the artifact hashes.
It is useful as a shortlist when a resident knows roughly when the work
happened and opens the finish and integration outcome before deciding.
