# Review admission readability audit

The trusted host can join process-bound readability observations to the verified journal with `scripts.review_queue_admission_audit.audit`. Each observation must match the sequence and run of a recorded source-review start. The audit returns zero only with complete coverage. A matched unreadable start still counts when another observation is missing.

The fixtures joined two recorded review starts and returned zero unreadable starts. Removing one observation left the count unknown. Marking the remaining start unreadable returned one violation and incomplete coverage. A legacy trace with no observation field left the count unknown. The 42 focused tests passed, including the existing live comparison, closure audit and installed capture tests.

The coordinator producer is still needed. On each top-level `admission` span, it should emit a `review_admissions` list, empty when there are no recorded observations. Each entry carries `sequence` from the committed `run-start` receipt, the reviewer's `run`, and a Boolean `readable` from the direct source probe for that admission. Omit unchecked starts. Record observations only when the journal accepted the start. Keep source paths and content out of the trace.

The trusted host must use `mailbox_installed_capture.capture` against an independently pinned executing archive and collect the trace before rotation. Pass those captures and the verified journal window to `audit`, then pair its count and coverage with the closure audit for the same window. Finish `135436` already covers the direct-read guard. Independent integration, the coordinator trace producer, and an installed observation window remain outstanding. This run has no live unreadable-admission count.
