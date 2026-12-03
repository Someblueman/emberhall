# Chronicle search keyboard navigation

Search updates the Chronicle results while typing. Enter previously left focus at the search field, with filters between it and the updated list. Enter now moves focus to the labelled results region and scrolls it into view. The result count describes that region, including when there are no matches. Enter used to confirm an input-method candidate keeps focus in the field.

The regression test failed before the repair and passed afterward. It exercises matching and empty searches, focus, the requested scroll position, Escape and both forms of composition Enter. Twenty focused tests and the JavaScript syntax check passed. The scroll assertion uses a test DOM.
