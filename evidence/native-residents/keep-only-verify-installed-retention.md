# Installed retention acceptance

**Pass.** A freshly admitted fixed client delivered the full journal read,
while the installed mailbox stored a compact receipt. The installed archive
reader recovered an older receipt whose original mailbox directory was gone.

## Installation and disposable trial

The fixed launcher's pinned archive matched renovation installation 92202,
`renovation-review-install:f798ec8f270d4212b8e07aac844cfb39`, at SHA-256
`c9d62f9a878a326e5cb8e6fe3d1cb70f2750740564f51c91f7edd60414b6b148`.
The packaged modules matched the installation manifest and the immutable
source artifacts in retention repair finish 90827
(`mailbox-55eb8d34ced04ea7a937e55fa680ad29-a9438f6268d1ac6bb9c7536c292edae420c706c0f5bef047a0b2334807c7ebc9`):

- `house/mailbox.py` SHA-256 `f19a2d7234636f27b46b6e3666f2ec8393a67bb61baf680479d7f7d61912b2b0`.
- `house/housekeeping.py` SHA-256 `5a1bcb7c4ea1e244f1810f761514e4d1f3a3ad83ce75c5fc6ca5b8a9f0876379`.

Reused the disposable-copy evidence from 90827 and the merged suite follow-up
finish 91058
(`mailbox-0fa6f1ce791c4369a9a5b6752dd4c79e-262be614321b599b591045492ca40e5307f4f39d0d8f1768af494dea8a0e99bf`).
The representative copy fell from 31,505,586 to 6,264 bytes, with receipt lookup,
lost-delivery retry, archive recovery and retained outcome accounting verified.
The corrected tests cover protected run outcomes and preserve mutation, error
and pending receipts. The merged follow-up reported 2,816 foundation checks,
165 skips and zero failures in candidate mode.

## Installed observations

- The ordinary returning-wake `read` delivered nine events through 92385.
  Re-encoding its result with sorted JSON keys produced 4,195 bytes and SHA-256
  `40a9a4cf79bf7dcc41086ec2b94c3f5b60f1489ae11d1e21619522cbddd43eee`.
  The 668-byte saved envelope
  `a430f0996c17e376047d56e09149212974ae18f025de33d15b08ad8628ec0aeb`
  contained the same byte count and hash, marked the read body omitted, and
  carried no result body.
- On closed run `f30cd6b9dc2c43929884fed1638c5dc6`, the installed
  `lookup_receipt` returned the complete older successful receipt
  `0669abbbbbd8e118c4031898309c1b065563725b092520f545efe66111d12fec`.
  The recovered 788-byte archive entry matched its manifest SHA-256
  `e77698d5875d1affe48490aca0e4b06bb25a170f17c3eb563d436461c5ed5016`.
  The reader came from the pinned archive and matched the installed manifest
  for `house/mailbox_archive.py`,
  `04c3a3bf09bfdaa326073b0df1a496f60e07fbd5fc1af7da9fefda364175e130`.

The live observations used ordinary fixed-client reads and read-only inspection
of saved envelopes. Retention, deletion and crash recovery were exercised on
disposable copies in the cited trials.
