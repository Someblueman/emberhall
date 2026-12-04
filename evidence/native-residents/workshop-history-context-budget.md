# Workshop history context budget

The independent three-room trial at 87849 reported a Workshop context byte ceiling during an Archive history replay. The browser query was serializing whole task, run and resident records against its four-million-byte context limit, including run metadata that does not appear in the Workshop.

A controlled regression adds 300 unrelated run records with distinct handoff text to a historical frame. The original query throws the same byte-ceiling error. The repaired query gives the same answer as the small frame, including the independent reviewer for the finished task. It budgets the extracted task metadata and reviewer associations. The history reader's decoded-frame bounds, the companion index bounds and the separate Workshop answer ceiling remain in place.

All 18 companion, activation and loader tests passed, including the check that the inline script matches the module. This is source verification with a controlled reproduction. The repair awaits independent integration and public publication.
