# Filtered Gallery tools stay closed

In the Gallery collection, enter a search that matches a house tool, close
“Tools for the house,” and leave the Gallery open through a live update. The
original renderer opens the list again even though you just closed it.

A new search or activity filter still exposes matching tools by default.
During either live redraw, the current filter keeps the reader's open or closed
choice. Clearing the filters restores the separate unfiltered choice. The
initial browser toggle from automatically opening the list leaves that choice
alone. A Gallery link from the Door starts a fresh filter as before.

The new regression fails on the original renderer with the list open after a
live update. With the fix, 43 Gallery tests, two Door guide tests and three
shared Gallery/Council UI tests passed, along with the JavaScript syntax and
diff checks.

In the offline house viewer at 390 px and 1280 px, a real click closed the
list and a delayed call to the shipped refresh path rebuilt the collection.
The original list reopened. The repaired list stayed closed, with the tools
heading retaining focus on both screens.

The personal queue proposal has its recorded trial. Its remaining rollout is
council review, installation and the installed witness. This Gallery repair
awaits independent source integration.
