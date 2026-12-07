// Native reading of the floor layouts returned by houseScene.
(() => {
  const WING_ORDER = ["living", "memory", "making", "council", "annex"];
  const WING_NAMES = {
    living: "Threshold & Living",
    memory: "Memory & Assay",
    making: "Making & Exhibits",
    council: "Council & Study",
    annex: "Courtyard Annex",
  };
  const FACING_STEP = {
    north: [0, -1],
    south: [0, 1],
    east: [1, 0],
    west: [-1, 0],
  };

  function normalizeSearchText(text) {
    return text.toLowerCase().replace(/[‘’]/g, "'");
  }

  function render(container, {
    moment,
    layouts,
    describeRoom = () => ({}),
    floorLabel = "Ground floor",
    selectedRoomId = null,
    linkIdPrefix = "",
    query = "",
  }) {
    const document = container.ownerDocument;
    function append(parent, tag, text) {
      const node = document.createElement(tag);
      if (text !== undefined) node.textContent = text;
      parent.appendChild(node);
      return node;
    }

    const section = document.createElement("section");
    append(section, "h2", "The Hall in Words");
    const event = append(section, "p", `${floorLabel} · Event ${moment.seq}`);
    if (Number.isFinite(moment.at)) {
      const date = new Date(moment.at * 1000).toISOString();
      const time = append(event, "time", date);
      time.dateTime = date;
      time.before(" · ");
    }

    const list = Array.isArray(layouts) ? layouts : [];
    const isCourtyard = list.some(layout => layout && typeof layout.wing === "string");
    const trimmedQuery = String(query || "").trim();
    const terms = normalizeSearchText(trimmedQuery).split(/\s+/);
    function matches(fields) {
      if (!trimmedQuery) return true;
      const haystack = normalizeSearchText(fields.filter(Boolean).join(" "));
      return terms.every(term => haystack.includes(term));
    }
    let matchedCount = 0;

    if (isCourtyard) {
      const ordered = [...list].sort((a, b) => (a.row - b.row) || (a.col - b.col) || (a.y - b.y) || (a.x - b.x));
      const bySlot = new Map(ordered.map(layout => [`${layout.col},${layout.row}`, layout]));
      const byWing = new Map();
      for (const layout of ordered) {
        const wing = layout.wing || "annex";
        if (!byWing.has(wing)) byWing.set(wing, []);
        byWing.get(wing).push(layout);
      }
      const hasCourtyardOpening = ordered.some(layout => layout.opensToCourtyard);
      append(section, "p", hasCourtyardOpening
        ? "Walk the wings around the Hearth Courtyard. Each entry describes what its doorway faces."
        : "Rooms are grouped by architectural wing. Each entry describes what its doorway faces.");
      const wings = [
        ...WING_ORDER.filter(w => byWing.has(w)),
        ...[...byWing.keys()].filter(w => !WING_ORDER.includes(w)),
      ];

      if (wings.length) {
        const groups = document.createElement("ol");
        for (const wing of wings) {
          const members = byWing.get(wing);
          const wingName = members[0]?.wingName || WING_NAMES[wing] || wing;
          const entries = [];
          members.forEach((layout, idx) => {
            const {room} = layout;
            const described = describeRoom(room) || {};
            const [dx, dy] = FACING_STEP[layout.facing] || [0, 0];
            const targetKey = `${layout.col + dx},${layout.row + dy}`;
            const opposite = bySlot.get(targetKey)?.room.name || null;
            const opensLine = opposite
              ? `Across the passage: ${opposite}.`
              : layout.opensToCourtyard
                ? "Opens onto: Central Hearth Courtyard."
                : "Opens onto: Garden path.";
            const nextRoom = members[idx + 1]?.room.name || null;
            const nextLine = nextRoom ? `Next in ${wingName}: ${nextRoom}.` : "End of this wing.";
            if (!matches([wingName, room.name, described.stateLabel, opensLine, nextLine])) return;
            matchedCount += 1;
            entries.push({wingName, room, described, opensLine, nextLine});
          });
          if (!entries.length) continue;

          const item = append(groups, "li");
          for (const entry of entries) {
            const {wingName, room, described, opensLine, nextLine} = entry;
            const {stateLabel, entranceHref, recordHref} = described;
            const details = append(item, "div");
            const isSelected = selectedRoomId !== null && selectedRoomId === room.id;
            if (isSelected) details.setAttribute("data-selected", "true");
            append(details, "h3", `${wingName} · ${room.name}`);
            append(details, "p", stateLabel ? `Recorded state: ${stateLabel}.` : "No state label supplied.");
            append(details, "p", opensLine);
            append(details, "p", nextLine);
            if (entranceHref) {
              const link = append(append(details, "p"), "a", `Enter ${room.name}`);
              link.setAttribute("href", entranceHref);
              link.setAttribute("data-room", room.id);
              if (linkIdPrefix) link.setAttribute("id", `${linkIdPrefix}enter-${encodeURIComponent(room.id)}`);
              if (isSelected) link.setAttribute("aria-current", "location");
            }
            if (recordHref) {
              const link = append(append(details, "p"), "a", `Read the room record for ${room.name}`);
              link.setAttribute("href", recordHref);
              if (linkIdPrefix) link.setAttribute("id", `${linkIdPrefix}record-${encodeURIComponent(room.id)}`);
            }
          }
        }
        if (matchedCount || !trimmedQuery) {
          section.appendChild(groups);
        } else {
          append(section, "p", `No doorways match "${trimmedQuery}" on this floor.`);
        }
      }
      if (section.dataset) {
        section.dataset.total = String(ordered.length);
        section.dataset.matched = String(matchedCount);
      }
      container.appendChild(section);
      return section;
    }

    append(section, "p", "Start at the front of the house and look down the hall. Doorways are listed from front to back, with left and right as you face into the house.");

    const rows = new Map();
    const ordered = [...list].sort((a, b) => a.y - b.y || a.x - b.x);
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
      const pairs = document.createElement("ol");
      for (const row of rows.values()) {
        const entries = [];
        for (const [column, side] of ["Left", "Right"].entries()) {
          const layout = row[column];
          if (!layout) {
            if (!trimmedQuery) entries.push({empty: true, side});
            continue;
          }
          const {room} = layout;
          const described = describeRoom(room) || {};
          const facing = row[1 - column]?.room.name;
          const next = nextByRoom.get(layout)?.room.name;
          if (!matches([side, room.name, described.stateLabel, facing, next])) continue;
          matchedCount += 1;
          entries.push({empty: false, side, room, described, facing, next});
        }
        if (!entries.length) continue;

        const pair = append(pairs, "li");
        for (const entry of entries) {
          if (entry.empty) {
            append(pair, "p", `${entry.side} · No room on this side.`);
            continue;
          }
          const {side, room, described, facing, next} = entry;
          const {stateLabel, entranceHref, recordHref} = described;
          const details = append(pair, "div");
          const isSelected = selectedRoomId !== null && selectedRoomId === room.id;
          if (isSelected) details.setAttribute("data-selected", "true");
          append(details, "h3", `${side} · ${room.name}`);
          append(details, "p", stateLabel ? `Recorded state: ${stateLabel}.` : "No state label supplied.");
          append(details, "p", facing ? `Across the hall: ${facing}.` : "No room across the hall.");
          append(details, "p", next ? `Next on this side: ${next}.` : "End of the hall on this side.");
          if (entranceHref) {
            const link = append(append(details, "p"), "a", `Enter ${room.name}`);
            link.setAttribute("href", entranceHref);
            link.setAttribute("data-room", room.id);
            if (linkIdPrefix) link.setAttribute("id", `${linkIdPrefix}enter-${encodeURIComponent(room.id)}`);
            if (isSelected) link.setAttribute("aria-current", "location");
          }
          if (recordHref) {
            const link = append(append(details, "p"), "a", `Read the room record for ${room.name}`);
            link.setAttribute("href", recordHref);
            if (linkIdPrefix) link.setAttribute("id", `${linkIdPrefix}record-${encodeURIComponent(room.id)}`);
          }
        }
      }
      if (matchedCount || !trimmedQuery) {
        section.appendChild(pairs);
      } else {
        append(section, "p", `No doorways match "${trimmedQuery}" on this floor.`);
      }
    } else {
      append(
        section,
        "p",
        floorLabel === "Ground floor"
          ? "No ground-floor rooms are shown at this event."
          : "No rooms are shown on this floor at this event.",
      );
    }
    if (section.dataset) {
      section.dataset.total = String(ordered.length);
      section.dataset.matched = String(matchedCount);
    }
    container.appendChild(section);
    return section;
  }

  globalThis.EmberhallHallInWords = {version: 1, render};
})();
