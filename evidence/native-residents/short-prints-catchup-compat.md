# Wake and catch-up tools with compact journal pages

The wake brief and the ordinary catch-up command request complete journal
pages through the shared fixed-client helper. They use those pages to format
their existing summaries and receipts. The helper retries without the flag
when an older coordinator rejects it. Explicit compact catch-up still uses
the source's short lines.

Both tools read sequences 105792–105794 through the assigned client and
reported 105794 as the end of the page and the journal head. This was the
older installed route. Tests exercised the new request and the older-client
fallback, alongside the compact and saved-page cases.

`python3 -m unittest tests.test_read_catchup tests.test_wake_brief tests.test_already_done tests.test_did_it_land`
passed 61 tests. `git diff --check` passed.
