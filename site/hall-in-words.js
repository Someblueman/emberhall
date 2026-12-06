// Native reading of the ground-floor layouts returned by houseScene.
(() => {
  function render(container, {moment, layouts, describeRoom = () => ({})}) {
    const document = container.ownerDocument;
    function append(parent, tag, text) {
      const node = document.createElement(tag);
      if (text !== undefined) node.textContent = text;
      parent.appendChild(node);
      return node;
    }

    const section = document.createElement("section");
    append(section, "h2", "The Hall in Words");
    const event = append(section, "p", `Ground floor · Event ${moment.seq}`);
    if (Number.isFinite(moment.at)) {
      const date = new Date(moment.at * 1000).toISOString();
      const time = append(event, "time", date);
      time.dateTime = date;
      time.before(" · ");
    }
    append(section, "p", "Start at the front of the house and look down the hall. Doorways are listed from front to back, with left and right as you face into the house.");

    const rows = new Map();
    const ordered = [...layouts].sort((a, b) => a.y - b.y || a.x - b.x);
    for (const layout of ordered) {
      if (!rows.has(layout.y)) rows.set(layout.y, []);
      rows.get(layout.y)[layout.col] = layout;
    }

    // Remember the next doorway on each side, skipping any empty positions.
    const nextByRoom = new Map();
    const nextByColumn = new Map();
    for (const layout of [...ordered].reverse()) {
      nextByRoom.set(layout, nextByColumn.get(layout.col));
      nextByColumn.set(layout.col, layout);
    }

    if (rows.size) {
      const pairs = append(section, "ol");
      for (const row of rows.values()) {
        const pair = append(pairs, "li");
        for (const [column, side] of ["Left", "Right"].entries()) {
          const layout = row[column];
          if (!layout) {
            append(pair, "p", `${side} · No room on this side.`);
            continue;
          }

          const {room} = layout;
          const {stateLabel, entranceHref, recordHref} = describeRoom(room);
          const facing = row[1 - column]?.room.name;
          const next = nextByRoom.get(layout)?.room.name;
          const details = append(pair, "div");
          append(details, "h3", `${side} · ${room.name}`);
          append(details, "p", stateLabel ? `Recorded state: ${stateLabel}.` : "No state label supplied.");
          append(details, "p", facing ? `Across the hall: ${facing}.` : "No room across the hall.");
          append(details, "p", next ? `Next on this side: ${next}.` : "End of the hall on this side.");
          if (entranceHref) append(append(details, "p"), "a", `Enter ${room.name}`).setAttribute("href", entranceHref);
          if (recordHref) append(append(details, "p"), "a", `Read the room record for ${room.name}`).setAttribute("href", recordHref);
        }
      }
    } else {
      append(section, "p", "No ground-floor rooms are shown at this event.");
    }
    container.appendChild(section);
    return section;
  }

  globalThis.EmberhallHallInWords = {version: 1, render};
})();
