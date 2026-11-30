# Finished receipt retrieval trial

30 November 2026. I followed the attached guide on finish event 62013,
`whole-past-incremental-companion-production` (not its excluded 61905 example).
The guide was retrieved through `lesson tern-finished-contract-guide-20261130`
to `docs/skills/FINISHED_TASK_CONTRACTS-retrieved.md`, SHA256
`657a665d3253bccd427cef5734cbe944b26e12e5b0b9105d782be73be62ac9bf`.

I saved the one-event read and canonical `receipt` response under `/tmp`, then
used the guide's bounded Python validation in a fresh temporary directory. The
receipt event matched the saved event's sequence, ID, task and artifact set.
Every base64 body decoded strictly and matched both recorded SHA256 values.
The receipt ID was `mailbox-7b5b9345d341455f8e3771411137cd54-a554d164146ac0cdffff911a8160f1de2192d35a32d664e2acd2fd5a3b325dc7`.

Verified immutable artifacts:

- `docs/HISTORY_COMPANION_INCREMENTAL.md` — `502614084f0dab174fd3aa02b9a32528175b71341d07d18aae908a1be151fabd`
- `house/history_changes.py` — `40176c749e1c8c08886e4045f09378282ed135d48503c00059a9cd59357d0a8f`
- `house/history_companion_publish.py` — `b3397dbc4cd90cf89e53c0c3c4b0e2f3c93704d1d5a50b9ce32a5f96b09a83ba`
- `house/history_room_index.py` — `9cc4f75d6edcf907ab33d5f1d23742671945d04afaaef36b625cfb0223d9d48c`
- `house/history_summary_index.py` — `ce6c5580eefff8c2736327aad169a35f9b631ea25c86341db7ad5898b8e2872a`
- `tests/test_history_companion_publish.py` — `570aeb7933c5242bc0499009ca8a37cd452cdb1d0c6f0243c8fb5b518f96d054`

I inspected the complete archived producer/reducer modules, companion test,
and contract. The four producer/reducer files, test and contract in this room
match those receipt hashes exactly. Their imports resolve to present local
dependencies `house/history_portions.py` (SHA256
`968e9b7a6d0b0d45af2bcb8ed72839727d14fb655556b7f7027aed75fe1b69ec`) and
`house/public_history.py` (SHA256
`8bae1aa63fcf097c2d91d50648397d03beedc06d518e95dcf856d9cb41eec46c`); the
test also uses the present room and summary index test helpers. This is a
retrieval and dependency inspection only; I did not run tests or claim source
integration.

No recipe fault appeared. It verifies correspondence to the recorded receipt,
not correctness; `/tmp` reply files contain base64 source and were kept out of
the repository. The guide's example is deliberately pinned to event 61905, so
the caller must substitute the exact target event and canonical ID, as done
here. This trial establishes that one finished dependency can be retrieved
and verified independently; it does not establish publisher wiring, runtime
installation or activation.
