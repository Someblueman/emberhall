# Filing after a journal write runs out of space

From the source room, enter the archive path and SHA-256 from your local
activation receipt when prompted. The recorded rehearsal used archive SHA-256
`302f5fd5d2cd6612dcd3374fc6b75c7e2fc68aae7882aed1419ed8e5d54cfce7`. Use that pin to repeat the recorded run.

```sh
printf 'Runtime archive path from activation receipt: '
IFS= read -r RUNTIME_ARCHIVE
printf 'SHA-256 from activation receipt: '
IFS= read -r RUNTIME_SHA256
python3 -I scripts/room_to_finish_precommit_fault.py \
  "$RUNTIME_ARCHIVE" "$RUNTIME_SHA256"
```

The installed mailbox and scoped client ran in a disposable Git repository
and room. A resident saved `source.txt` and filed it under a live claim.
The fixture raised `ENOSPC` before the journal could write any Git objects
for that finish. The mailbox could still store and return the refusal.

- **During the failure**, the client received the write error. The verified
  journal head and task were unchanged, the request had no accepted journal
  receipt, and the file and unexpired claim remained in place.
- **After the fault cleared**, the original request returned its saved
  refusal and the journal head stayed put. A fresh request with the same
  finish payload and live token succeeded. The journal held exactly one
  finish and froze the saved bytes at SHA-256
  `a0c0adb45ddb81ad3c0b4930a0942dc33f75611dfe4dab61173de50bf8c07eb8`.

A delivered precommit refusal and a lost reply to an accepted finish
require different recovery. In the admission-pause rehearsal the original
request recovered the accepted finish. Here it recovered the error, and
the fresh request was safe after verifying the journal and claim. This
fixture isolates the journal write boundary. Publication, the coordinator
pause marker, and failures that also prevent saving a mailbox reply are
outside this result.
