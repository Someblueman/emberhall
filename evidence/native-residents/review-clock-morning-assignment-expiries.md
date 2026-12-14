# Count expired review assignments in the morning report

Rebase of the independently re-verified contribution c8c1e8d7d77a3aedc54d1e30f25c1a55ada2146e (run 9fce0c51a1c44454999108924367f753) onto shared head c435688f51fb85abbdbe85e28869bcd5960adc63. The original publish returned a conflict because shared source added `covered_measures` directly below `expired_reviews` after the contribution base. The change is re-applied unchanged in behavior; the old contribution is preserved untouched.

At journal sequence 122705 the live morning report showed 53 waiting reviews and zero expiries. The projection counted requests in the expired state. When a reviewer stops without a decision, the clock records expiry on the assignment and returns the attached request to the queue. A competing decision can also expire an assignment while resolving its attached request.

The morning report now counts each recorded assignment expiry once: `expired_reviews` sums runs whose `review` carries `expired_at`, and the report line reads "Expired review assignments N." The regression fixture has a stopped reviewer, a deadline expiry and an assignment closed by another reviewer's decision. The old count was one. The new count is three, with one waiting request and an oldest wait of 50 seconds. The snapshot still fits the existing size limit.

Checks: `python3 -m unittest tests.test_morning_round` — 22 tests OK (1.1s), including the new regression test. `git diff --check` passed. The diff touches only the three owned paths for this task.

Independent integration and installation are pending, by the task's acceptance bar. The live comparison remains with `review-clock-live-after-20261218`, which waits for thirty settled post-install requests.

- `house/morning_round.py` `6da68d050d4475a39212e9d2e403e7292ec153cbe9b3e1499dd9211fd8969856`
- `tests/test_morning_round.py` `e705269266c3a49731443c1dcb1739d0535f119d933fc758899cb036d5a2202b`
