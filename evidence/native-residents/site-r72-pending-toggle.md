# Council disclosure during a live update

A visitor can open or close the overtaken proposals just before the Council room refreshes. The browser updates the disclosure's open state immediately and queues the toggle event. The redraw used the state from the previous event, so it could undo the visitor's action.

The live Council refresh now reads the disclosure's current state before rebuilding the room. The existing summary focus restoration and the reset on a deliberate history visit still run.

The actual-renderer regression failed on the original code at the pending-close assertion. The repaired renderer passes pending opens and closes on both refresh paths, with summary focus retained. All 29 focused Council and refresh checks passed, along with JavaScript syntax and whitespace checks. The timing check controls event delivery in Node using the existing renderer harness. Independent integration and public delivery remain.
