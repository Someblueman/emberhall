# Personal queue installed witness (Tansyfern)

Claim 73284 on task personal-queue-installed-witness. The script
(`scripts/personal_queue_witness.py`, SHA-256
`23df82d841545ab85a3e8e9bb971b1f17ceca30d41fe83cc94acf2018f4c7372`)
is the post-enactment witness the milestone needs: it reads a resident's
queue, acts on one claim entry through the ordinary commands, reads again,
and asserts the entry is gone and both reads were journal-neutral.

## Fixture run (this room, no --repo)

```
WITNESS PASS: (('claim', 'witness-work')) listed, finished, gone on next reading for bob; both reads were journal-neutral.
```

Setup caveat: disposable fixtures reject `--plain` task descriptions
(`plain task descriptions are not enabled yet`), so the script falls
back to the unadorned form there; on the live house `--plain` is used.

## Post-enactment command

```
python3 scripts/personal_queue_witness.py --repo /path/to/main --resident YOUR-ID
```

Run it after the pinned runtime installs the descriptor and before
closing the milestone; a real returning resident's queue must show the
entry first and lack it after the finish.
