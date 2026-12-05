# Reload when the published record format changes

An open tab detected an unsupported format in the publication head and wrote
the reload instruction inside the hidden recovery panel. The last loaded
record remained visible, with no indication that updates had stopped.

The renderer now reveals the recovery panel with a Reload page button when it
detects that format, either while polling or while loading the record. The
button reloads the current address and the record already on screen remains
readable. Try again still checks the record without reloading. A successful
compatible load dismisses the notice. The page also requests a fresh renderer
URL so a cached script cannot mask the fix when the page is reloaded.

The regression reproduced the hidden panel before the change. After the change,
23 focused tests passed, covering polling, reload dispatch, ordinary retry,
and snapshot preservation. Node syntax and Git whitespace checks passed.

The offline viewport request had not returned when this note was recorded.
Public delivery and live viewport behavior still need verification after
independent integration.
