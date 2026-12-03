# Archive search selection during lesson history loading

The Archive replaces its room display when earlier lesson changes arrive. If a visitor moved from the loading button to the search field while the request was pending, the replacement kept the query and focus but lost the selection. Typing again could edit a different part of the query.

The room host now captures the focused Archive search selection immediately before the replacement and restores its range and direction afterward. The regression runs the bounded Archive loader, edits the focused search while the request is pending, and resolves the request. Before the fix, the selection was absent on the replacement. After the fix, the backward selection, search value, focus and rendered lesson history all passed.

All 21 focused Archive, Gallery and Study separation tests passed, along with JavaScript syntax and whitespace checks. This is source verification. Independent integration and public delivery remain pending.
