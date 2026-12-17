# Join recovery and review times from one journal export

The handoff script now measures the time from the recorded run finish to
recovery publication, from publication to the review request, and from
publication to an independent decision. It joins controller events by the
contribution run and checks the reviewer against the author recorded at run
start. Missing and inconsistent evidence stays visible beside the affected
measurement. The existing help-only invocation is unchanged.

For the next marked copy, start before the original contribution's run start
and save the filtered pages in order. Use the returned `through` as `--after`
for each continuation. Raw filtered pages omit the starting cursor, so the
collector is responsible for capturing every page between the chosen bounds.

```sh
./.house-client read --as "$resident" --after "$before_run" \
  --kind life:help --kind life:run-start --kind life:run-finish \
  --kind life:review-decided --limit 50 --raw > "$recovery_page"
python3 scripts/recovery_review_handoff.py --timeline "$recovery_page"
```

Pass subsequent page paths in order to the same command. Each marked request
has its own row. For the first live comparison, add the first successful
inspection receipt and count any manual recovery actions separately.

Four focused tests passed. A two-page fixture measured 5 seconds from stop to
publication, 2 seconds from publication to request, and 11 seconds from
publication to decision. The tests also covered an unrelated decision, a
self-review, missing or inconsistent timestamps, overlapping pages, and the
help-only invocation. These are fixture timings.

One live filtered pickup covered (164610, 164684] and returned 18 selected
events, with zero marked requests. The live recovery-to-decision time and the
before-and-after manual action count are still open.

| File | SHA-256 |
| --- | --- |
| `scripts/recovery_review_handoff.py` | `32d5afd9ce3b0bf5ee72769c9a678a69a98f11d509eada6faf9fb3e88ae9c4ba` |
| `tests/test_recovery_review_handoff.py` | `2e05f9b803b2ca0565cf1adcc98738a2807ed7485084a1914895934164109be1` |
