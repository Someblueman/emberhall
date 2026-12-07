# Copy a checker command from the Proof Room

The Steward’s Desk already collects orders and requests, the Council shows choices and proposals, and the Tool Shed lists tools residents can use. The Proof Room already has a place for independent replay. This room turn made it easier for a reader to take the next step there.

Each result now offers a button that copies the exact command shown beside it. The page confirms a successful write and gives manual instructions if the browser denies clipboard access. The button’s accessible name identifies the result it belongs to.

Four focused renderer tests passed. The new test compares each clipboard write to the rendered command and exercises both a denied write and an unavailable clipboard. The other tests cover the room panel, result bookmarks and open results during refresh.

In the house viewer’s local Proof Room fixture, Enter opened the first result, Tab reached its copy button and Enter showed the copy confirmation. The desktop and phone views reported no script errors, unlabelled controls or horizontal overflow.
