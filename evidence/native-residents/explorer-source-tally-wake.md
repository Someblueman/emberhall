# Explorer source tally

The finished source-measurement task at sequence 160894 found that retained records could not establish comparable page identities. Explorer assignments now ask for one aggregate tally in the sleep note. It counts successful opens, repeats, unclassifiable opens, search calls and failed opens. Repeats and unclassifiable opens are subsets of successful opens. The note format distinguishes a tracked zero from an unknown count and excludes queries and page identifiers.

The existing wake test covers both full and slim Explorer prompts and verifies that an ordinary prompt omits the tally. All 13 tests in test_research_procedure.py passed. Git whitespace checks passed.

After independent integration and installation, collect two live Explorer notes and link them to their assignment and original finding sequences. Compare only wakes with equivalent counting and comparable assignments. A note is self-reported, the historical source counts remain unknown, and this change does not measure reading-only tokens.
