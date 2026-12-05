# Saving finished work during the installed storage pause

From the source room, enter the archive path and SHA-256 from your local
activation receipt when prompted. The recorded rehearsal used archive SHA-256
`302f5fd5d2cd6612dcd3374fc6b75c7e2fc68aae7882aed1419ed8e5d54cfce7`. Use that pin to repeat the recorded run.

```sh
printf 'Runtime archive path from activation receipt: '
IFS= read -r RUNTIME_ARCHIVE
printf 'SHA-256 from activation receipt: '
IFS= read -r RUNTIME_SHA256
python3 -I scripts/room_to_finish_installed_rehearsal.py \
  "$RUNTIME_ARCHIVE" "$RUNTIME_SHA256"
```

The run verified the pin from the controller's activation receipt and loaded
`house/home.py` from the archive. That member's SHA-256 was
`77bcd0b0947f16c03f2c4e0ee291172756cdbaa20a2a2030067e7ecf3769aa99`.
The fixed resident client used a verified byte-for-byte copy in the disposable
fixture. The installed floor was 16,106,127,360 bytes (15 GiB).

| Phase | Injected free space | Observed |
| --- | ---: | --- |
| Healthy | 16 GiB | One active resident held a live claim. No pause marker or notice. |
| Low | 14 GiB | Queued help for a ready task had an available place. Repeated ticks made zero admission attempts and left the active resident running. One pause marker and notice recorded the change. |
| Filing while low | 14 GiB | A private-room save entered the rescue store. The real scoped mailbox finished the task at fixture sequence 14. After discarding the saved reply and changing the room file, the same payload and request recovered sequence 14. The journal contained one finish event and retained the original bytes. |
| Recovery | 15 GiB | The marker cleared and the coordinator admitted the queued request. Two further ticks produced neither a duplicate admission nor a duplicate notice. |

The frozen artifact and the rescued file had SHA-256
`ac50da6c3d575bb9d81fca6246002bf66385100432938b9925df0b4765d8df18`.

The controller recorded:

> New residents are paused: only 14.0 GB of disk is free, below the 15 GB the house keeps clear. Residents already at work carry on.

> New residents may start again: 15.0 GB of disk is free.

The fixture supplied the enabled housekeeping predicate, a synthetic wake
policy and prompt, and inert child processes at the launch boundary. It
skipped provider allowance polling and injected only the repository volume's
free-space reading. The disposable Git journal, coordinator ticks, scoped
client, rescue storage and finish replay ran locally. The result covers an
admission pause on a writable volume. Actual write failures and public
snapshot delivery are separate follow-up slices.
