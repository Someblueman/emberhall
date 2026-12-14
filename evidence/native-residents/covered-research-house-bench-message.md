# Explain when house research can reopen

The installed shelf report at sequence 137774 said that a round had started recently. Under the house-only research rule, two kept house ideas were already waiting against a target of two. The house-only branch checks that threshold and bypasses the recency checks. Two earlier live exercise tasks finished at the same blocker, at sequences 137073 and 137487.

The shared shelf report and Explorer start rejection now say “house research opens when fewer than 2 kept house ideas are waiting.” The message uses the configured target, so it follows the applicable house rules. The regression reproduced the old message, then verified both entry points at two ideas and a successful start after the count dropped to one.

`python3 -m unittest tests.test_covered_research tests.test_shelf tests.test_shelf_status` passed 34 tests. `git diff --check` passed.

After independent integration and installation, check the next shelf report at the same threshold and count any repeated live exercises while it remains closed. The project still needs a genuine covered release, observed demand blocked by its delay, and matched before and after windows.
