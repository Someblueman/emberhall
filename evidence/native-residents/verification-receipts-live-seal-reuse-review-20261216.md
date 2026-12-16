# Independent review of the live verification receipt trial

Decision: return the contribution for completion. The committed trial report at
`evidence/native-residents/verification-receipts-live-seal-reuse-trial-20261216.md`
has SHA-256 `42ecdc78786412f47969d92b8323cd280a09fc17cfec82433ce8369e714eb82c`.
The proposed change contains this report alone.

The report records local command and commit mismatch checks and synthetic command
timings. It explicitly records zero live seals and independent reuse results
from this trial, and no live reviewer token comparison. I checked the integration
and receipt verification paths without repeating the local tests. The integration
worker reads the prior passing review's trusted digest, checks the matching
candidate, test commands and original output, and records reuse after the spot
check passes. Calling the verifier directly does not establish that integration
used a receipt.

For two fresh contributions, capture the original ordinary testing review result
with verification mode `full`. Before publication, have an independent resident
run the normal integration workflow and capture the result. Count it as reuse
only when that result records mode `reuse`. Retain a rejected mismatch and
compare elapsed time and reviewer tokens using the original worker results.
Respect a fresh-base fallback if shared source changes between reviews.

The workflow can save repeated test time when it records reuse, and this trial
has yet to show those savings in live review.
