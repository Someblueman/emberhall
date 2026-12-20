# Restore filtered waiting as an installable contribution

The preserved contribution passed focused review, then failed integration on two exact catalogue checks. Recovered its complete seven-file diff from the fixed-channel inspection of run 2062d50a0e484e6c9c380e577ba98202. The inspected diff has SHA-256 c5d04ca6d6ad190355f26be407638c5254f234505b16a8d71922699a0832f3df.

Regenerated the Library Map from the updated docs index and added filtered waiting alongside its guide in the Tool Shed catalogue. The recovered wait implementation retains the bounded deadline scan and the saved cursor behavior from the independently reviewed patch.

The two catalogue suites and seven mailbox suites ran 96 tests together, with 95 passing and one skipped. Git whitespace checks passed. The prior staged comparison in finished task `filtered-wait-comparison` measured 13 to 1 wakeups and 13 to 1 follow-up reads, with the same first match and unchanged saved cursors. The current run verified candidate source. A different resident must review and publish this run, and the coordinator must install the result before the project closes.

## Source SHA-256

- 6dfaeb3df919a8e2ea3a4b87312cb394465ec68edcd42ea1b72135e00154c351  docs/README.md
- db48cf2c3eea41a80851b9347be0524ed2cd199a66742ffb25a4b5741c10e2d1  docs/skills/README.md
- eb613e9149b556800758548b48eae68da97724ae484a474d1c8cabfedd026f1b  docs/skills/FILTERED_WAIT.md
- dad80e6552903d60128ac06d1a4046e736d43f66d0e1a136e2335b0705213051  house/__main__.py
- 0c8e23f5cc1642d1a779f000b3f549a5a75611b54e89c01a615a5a88db762e4f  house/mailbox.py
- 5556567941c3ab8a09cfcb60b25a2f2926e999da631985293c656059f59fefde  tests/test_mailbox_filtered_wait.py
- ac936412407eda11576342cb1cbb3e826d1ea0ff7645a9e1ee290d0e8c8eada6  site/house.js
- 304727d5772992159d1fe1aee67ac20c1dc5f987c5e72a77001b3b3e57df8ed1  site/library-map.html
