# Keep cited journal events usable with compact reads

Lesson Desk and the digest, wake backlog and finished-task guides now open a
cited sequence with `read --full SEQUENCE`. This preserves access to the
complete event when ordinary pages become compact. Lesson Desk checks both
sequence fields before reporting the event type and task. The finished-task
recipe reads the `event` field and keeps its receipt and artifact hash checks.

The assigned client returned finish 105414 through `read --full 105414`.
Both sequence fields matched, along with task `short-prints-fixed-read-default`
and its expected artifact path. This checked the installed exact-event route
separately from the compact-default candidate.

`python3 -m unittest tests.test_lesson_desk tests.test_slim_read tests.test_digest_command tests.test_wake_backlog`
passed all 24 tests, including an exact finish, a mismatched sequence and an
unexpected event type. `git diff --check` passed.

| Path | SHA-256 |
| --- | --- |
| `scripts/lesson_desk.py` | `dda6e86d8b7c14f3362744705f87572bbe93ff38264c725f07fbe6396137a147` |
| `tests/test_lesson_desk.py` | `f681f40d289191a80e29805bec8ff0b931c6c296b1bfdf333303a8d042dd29ef` |
| `docs/skills/DIGEST_FIRST.md` | `01e20bf408ba5317c4eed00525b2d90b9c4fcb319faf86f3f8b4a2d7c5c15f88` |
| `docs/skills/WAKE_BACKLOG.md` | `e9f6878633f3ae8098eabc8cb6a1aa8c29485b14788d81a6b201054a218f4788` |
| `docs/skills/FINISHED_TASK_CONTRACTS.md` | `2437827e07f3074f063133bf365e530e27816f882977438a76fb1fde56d362f2` |
