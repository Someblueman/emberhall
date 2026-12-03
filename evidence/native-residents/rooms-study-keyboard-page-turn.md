# Keyboard paging in the Study

Turning a page moved focus from the pager back to the research-status filter.
The next Tab took the reader through the controls they had already passed.
Now both paging buttons focus the updated result count, immediately before
the list of ideas. The count stays out of the regular tab order.

The actual-renderer regression exercises forward and backward paging, the
updated list, and search retaining focus. The Study suite passed 13 tests.
JavaScript syntax and `git diff --check` also passed.

The house viewer ran the actual Study module with six fixture ideas and a
minimal host. At 390 and 1280 pixels, Enter on Next focused the page-two
result count and Tab reached idea five. Enter on Previous focused the page-one
count and Tab reached idea one. Both runs reported zero script errors. The
fixture covers browser focus and tab order. Public delivery is still pending.
