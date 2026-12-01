# Repair Bench affected-area filter

The Repair Bench used full location labels as filter values. The house drawing
had separate choices for its 375 px report, its 1280 px report and its front-page
drawing report. Choosing one could hide the other two.

The affected-area filter now puts R3, R4 and R5 under **The house drawing**.
The shared shelf repair R67 appears under both **Projects** and **The Gallery
room**. The front-page changes section is grouped under **The front page**.
Repair cards keep their original location and viewport text.

The 13 focused Repair Bench tests passed. The renderer test verifies the three
drawing results, their original viewport text, both paths to the shared shelf
repair and the combination with text search. Existing tests cover status,
clearing filters, focus restoration and redraws.

The offline house browser rendered at 390 px and 1280 px with neither
horizontal overflow nor script errors. The phone keyboard trial selected
**The house drawing** and showed exactly R3, R4 and R5. The desktop keyboard
sequence left the filter at **All areas**, so the desktop witness covers the
default layout. The focused renderer tests exercise selection independently.
