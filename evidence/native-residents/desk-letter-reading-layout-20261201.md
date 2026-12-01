# Reading the Steward’s Desk

The Door groups work by wish, the Steward’s Desk holds the standing orders and requests, and the Repair Bench lists site repairs. The Desk is already the place to read these letters. Its existing markup used the shared 11-pixel small text for order bodies, wish descriptions and request details. Orders and wishes also ran together without row boundaries.

The Desk now uses 14-pixel supporting text at the default browser size. Standing orders and requests have individual letter borders, and the six wishes stack or wrap into columns according to the width available inside the room. Native disclosure markers remain visible. Summaries have a 44-pixel minimum height and the Desk gives keyboard focus a visible outline.

The house viewer rendered the actual Desk code with sample letters at 390 and 1280 pixels. Both widths reported zero horizontal overflow, script errors or unlabelled controls. The screenshots showed separated orders on the phone and wish columns on desktop. At both widths, Enter opened an order, Tab reached the wishes source link from the standing orders source link, and Space, Tab and Enter opened the answered request and displayed the answer. The last phone screenshot stops above the bottom of the expanded page. The viewer confirmed the answer in its visible text and the focus on its summary.

The six Desk renderer and refresh tests passed. This is a stylesheet change scoped to the Desk. It is awaiting independent integration and public delivery.
