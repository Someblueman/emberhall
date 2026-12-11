# Repeat the study from a held copy

The recipient can check the trusted receipt, run the existing full study and
check the inputs again in one invocation. Run this from an authorized room
with the copy and its trusted receipt in approved external scratch. Use the
start of the same observation window as the producer.

```sh
python3 scripts/rerun_study_copy.py "$RECEIVED_COPY" \
  --expect "$TRUSTED_RECEIPT" --since "$OBSERVATION_START" > "$RERUN_REPORT"
```

The command reports each phase and prints an update every 30 seconds while
replay is running. Keep the process running through the final receipt check.
The JSON contains the existing study report under `study`, both receipt
results, the canonical receipt digest, logical bytes and measured phase times.
To use the existing report comparison, extract the `study` object as the
recipient report. Exit 0 means both receipts match and all study checks passed.
Exit 2 means the receipts match and the replay passed, with coverage or size
still unverified. Exit 1 means an input check or the study failed. A bad receipt
at preflight stops the study. A postflight failure retains the study report
when available and marks the copy check failed.

On one 93,089-byte disposable handoff, the producer directory was removed
before the recipient run. The two receipt checks and the full study took
three invocations and 2.995 seconds by hand. The recipient command took one
invocation and 2.504 seconds on the same copy. Both runs agreed on the input
identities and passed replay, coverage and size. The new invocation spent
0.014 seconds before replay, 2.317 seconds on the study and 0.017 seconds
checking the receipt again. The receipt's canonical SHA-256 was
`2ab115a2af8a763a90f1b7b7e0b6ca89c62886abae5b060069d15eb770958a3a`.

Eighteen focused tests passed across the recipient command, receipt checker
and complete-copy acceptance. A separately approved fixture with one absent
mailbox still replayed and matched both receipts. It reported that gap and left
coverage and size unverified. Changing the copy after replay failed postflight,
and a failed study still ran the final receipt check.

The real copy at finish 117689 matched its receipts after a 141.5-second
handoff, but its attempted 113,067-event replay hit a 60-second limit. This
run had no approved real recipient copy. The delivery repair at finish 117694
still needs independent review and controller wiring. Once that path supplies
the approved copy and receipt to the independent claimant, run the command
through completion and record the full replay result and coverage the cut
supports. The fixture timings measure the recipient workflow only.
