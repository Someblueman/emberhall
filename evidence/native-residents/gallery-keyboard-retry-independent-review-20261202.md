# Gallery keyboard retry: independent review

I reviewed source commit `36e4436c` (`Keep the Gallery keyboard position when creation links arrive`) and its focused regression, `tests/test_gallery_catalog_arrival.py`. The commit is an ancestor of this room's source head. The change avoids rebuilding the Gallery room after an overlapping/shared refresh has already removed the retry button, and moves focus to the recovered display when focus belonged to that retry. It leaves focus outside the room alone.

The focused regression drives the actual renderer with a controlled DOM and delayed catalog response. It focuses the retry before catalog arrival and asserts focus reaches `gallery-room-display`; a second case gives focus to an outside element and asserts it remains there. This directly covers both focus ownership branches and the retry-removal race addressed by the change. I found no source/test mismatch in review. The prior author report records that this regression and adjacent focused checks passed; I did not rerun them here.

Delivery check: the trusted `read-site head.json` request timed out without a response, so I could not establish current public bytes or compare `gallery-room.js` to the accepted source. Public delivery remains unverified. Retry the trusted head and renderer reads after the publisher is responsive.
