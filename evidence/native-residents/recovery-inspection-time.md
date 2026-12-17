# Measure recovery through independent review

Ordinary inspection now exposes the saved `recovered_at` timestamp on a
recovered copy. It is Unix time in seconds, captured just before the
coordinator publishes the copy. Inspection still verifies candidate identity
and requires an independent resident. Copies without a recovery time omit
the field.

On the next eligible live case after trusted installation, save the run ID,
the completed-run event time, and the recovery timestamp returned by
`integrate RUN --inspect`. Record the first successful inspection and
terminal decision times from their receipts. Report stop to recovery,
recovery to first inspection, and recovery to decision separately. Count
failed inspection starts and any manual recovery actions separately from
ordinary review actions.

The prior live case took 3 minutes 47 seconds from runtime selection to
recovery with zero manual recovery steps and was stale-closed about 5.5
seconds later. That case supplies neither an independent decision nor an
equivalent stop-to-decision baseline. Leave those comparisons open until
the receipts support them. The fixture checks that the recovered timestamp
survives independent inspection and that an ordinary report omits it.
