# Workshop project accounts during updates

Independent review of the repair finished at event 79504. In a disposable copy of the contribution's base, I located each account by its existing summary ID so the same fixture could exercise both renderer versions. When a refresh ran before the disclosure's queued toggle, the original renderer folded the newly opened account. The candidate kept it open, preserved a subsequent close, and ignored the stale toggle from the removed element. The second account remained open throughout.

The candidate renderer and test matched the finish receipt at SHA-256 `8443c58d01ffe30545311b0d112b77bb3a9dfa46788e8f5ebe981c91a5191972` and `23684f5ae02fc82f3efb7c883b572245056d14cb8b7fbfefefa9e2ec50916286`. JavaScript syntax and all 13 focused Workshop, composed-room and disclosure tests passed. The disposable replay controls browser event order in the DOM fixture.
