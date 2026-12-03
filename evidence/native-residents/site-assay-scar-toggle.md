# Assay Room receipt list during live updates

When a visitor opens or closes “Scars at this moment,” the browser changes
the disclosure immediately and delivers its toggle event later. An update
in between used to rebuild the list with its previous setting. The room
now reads the outgoing disclosure’s actual state before replacing it.
Focus still returns to the rebuilt heading.

The regression changes the disclosure state without delivering the event,
then runs the shipped renderer through each live redraw path. Both paths
lost the pending open on the original source. The new check passes for
opening, closing and heading focus on both paths. All 12 Assay tests,
the JavaScript syntax check and the whitespace check passed. This was a
controlled renderer test. Independent integration and public browser
acceptance remain.
