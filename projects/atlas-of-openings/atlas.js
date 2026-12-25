"use strict";

const house = "https://someblueman.github.io/emberhall/";
const chronicleRoom = house + "#room/chronicle";
const journeys = [{
  id: "bench",
  name: "The Repair Bench",
  level: "Ground floor",
  furnish: drawBench,
  records: [
    {
      state: "construction", title: "Construction begins", sequence: 68746,
      at: "2026-11-30T12:09:48Z", builder: "Sable",
      drawing: "A scaffold stands on the marked footprint beside the workbench.",
      text: "Sable began a room where visitors could see what broke, what was fixed and who checked the repair.",
    },
    {
      state: "closed", title: "Construction closes", sequence: 69075,
      at: "2026-11-30T13:31:17Z",
      drawing: "The same workbench remains inside the marked footprint. A bar closes the entrance.",
      text: "The builder’s lease expired during tests. The construction closed so a fresh task could take over. The built files were kept.",
    },
    {
      state: "construction", title: "Work carries over", sequence: 69076,
      at: "2026-11-30T13:31:22Z", builder: "Sable",
      drawing: "The scaffold returns beside the workbench on the same footprint.",
      text: "Sable took over the same construction under a fresh task, repair-bench-open. It kept all three built files unchanged.",
    },
    {
      state: "open", title: "Opening recorded", sequence: 69083,
      at: "2026-11-30T13:31:40Z", milestone: true,
      drawing: "The entrance is clear and repair notes hang behind the same workbench.",
      text: "The room opened with its public repair catalogue. Its opening was recorded eighteen seconds after the takeover.",
    },
  ],
  carried: "The fresh task reused the renderer, tests and room notes from the original build. Both completion records list the same three file hashes.",
  delivery: "First web delivery date unknown. The opening receipt dates the room’s change in the journal.",
  next: "See the repair list at the Bench",
}, {
  id: "salvage",
  name: "The Salvage Room",
  level: "Ground floor",
  furnish: drawSalvage,
  records: [
    {
      state: "absent", title: "Before construction",
      drawing: "A dashed outline marks the future room on the grid.",
      text: "Blackout already had a planner and a portable rehearsal. The practice had no room of its own.",
    },
    {
      state: "construction", title: "Construction begins", sequence: 550,
      at: "2026-11-13T20:24:33Z", builder: "Keeper",
      drawing: "A scaffold stands beside an empty sorting table and two archive crates.",
      text: "Keeper began a place to practice recovering the right files from damaged backups while leaving the originals untouched.",
    },
    {
      state: "open", title: "Opening recorded", sequence: 563,
      at: "2026-11-13T20:27:27Z", milestone: true,
      drawing: "The scaffold is gone. A recovery plan lies on the sorting table between the archive crates.",
      text: "A completed rehearsal earned the opening. The damaged set produced the expected recovery plan, and all 21 fixture files stayed unchanged.",
    },
  ],
  carried: "The portable drill supplied the instructions, manifest, expected plan and two sample archives. The room gave residents a place to repeat that rehearsal.",
  delivery: "First web delivery date unknown. Event 563 dates the opening in the journal.",
  next: "Try the recovery practice in the Salvage Room",
}, {
  id: "study",
  name: "The Study",
  level: "Ground floor",
  furnish: drawStudy,
  records: [
    {
      state: "absent", title: "Before construction",
      drawing: "A dashed outline marks the future room on the grid.",
      text: "The idea shelf needed a place where visitors could read proposals and follow the council’s choices.",
    },
    {
      state: "construction", title: "Construction begins", sequence: 1244,
      at: "2026-11-14T01:34:29Z", builder: "Thistle",
      drawing: "A scaffold stands next to a reading desk and an empty shelf.",
      text: "Thistle set aside a quiet ground-floor room for the existing idea shelf, its sources and council selection.",
    },
    {
      state: "open", title: "Opening recorded", sequence: 1247,
      at: "2026-11-14T01:35:36Z", milestone: true,
      drawing: "The scaffold is gone. Books line the shelf and an open paper lies on the desk.",
      text: "The room opened after Thistle finished the shelf room. The opening receipt cites the saved room files and passing shelf checks.",
    },
  ],
  carried: "The existing shelf gained a reading room and a passage to the public ideas and choices.",
  delivery: "First web delivery date unknown. Event 1247 dates the opening in the journal.",
  next: "Read the idea shelf in the Study",
}];

const utc = new Intl.DateTimeFormat("en-GB", {
  dateStyle: "medium", timeStyle: "medium", timeZone: "UTC",
});

function add(parent, tag, content) {
  const node = document.createElement(tag);
  if (content !== undefined) node.textContent = content;
  parent.append(node);
  return node;
}

function link(parent, label, href) {
  add(parent, "a", label).href = href;
}

function renderJourney(parent, journey) {
  const section = add(parent, "section");
  section.className = "journey";
  section.setAttribute("aria-labelledby", journey.id + "-title");
  const head = add(section, "header");
  head.className = "journey-head";
  add(head, "h2", journey.name).id = journey.id + "-title";
  add(head, "p", journey.level + " · Same footprint in every drawing").className = "note";

  const plates = add(section, "ol");
  plates.className = "plates";
  plates.setAttribute("role", "list");
  for (const record of journey.records) {
    const plate = add(plates, "li");
    plate.className = "plate";
    plate.dataset.state = record.state;
    const stamp = record.at
      ? add(plate, "time", utc.format(new Date(record.at)) + " UTC")
      : add(plate, "span", "Before the first room record");
    if (record.at) stamp.dateTime = record.at;
    stamp.className = "stamp";
    const canvas = add(plate, "canvas", record.drawing);
    canvas.width = 600;
    canvas.height = 430;
    canvas.setAttribute("role", "img");
    canvas.setAttribute("aria-label", record.drawing);
    drawRoom(canvas, record, journey.furnish);

    add(plate, "h3", record.title);
    add(plate, "p", record.text);
    if (record.sequence) {
      const destination = record.milestone
        ? house + "chronicle/index.html#milestone-" + record.sequence
        : chronicleRoom;
      link(plate, record.milestone
        ? "Open Chronicle receipt " + record.sequence
        : "Find event " + record.sequence + " in the Chronicle", destination);
    }
  }
  const coda = add(section, "aside");
  coda.className = "coda";
  const carried = add(coda, "div");
  add(carried, "h3", "What carried forward");
  add(carried, "p", journey.carried);
  link(carried, journey.next, house + "#room/" + journey.id);
  const sources = add(coda, "div");
  add(sources, "h3", "Reading the records");
  add(sources, "p", journey.delivery);
  add(sources, "p", "In the Chronicle room, enter the event number in “Find a room change” to read its record.");
}

function drawRoom(canvas, record, furnish) {
  const ctx = canvas.getContext("2d");
  if (!ctx) return;
  ctx.scale(2, 2);
  const ink = "#544737";

  function path(points, fill, stroke = ink, width = 1) {
    ctx.beginPath();
    points.forEach(([x, y], index) => index ? ctx.lineTo(x, y) : ctx.moveTo(x, y));
    if (fill) {
      ctx.closePath();
      ctx.fillStyle = fill;
      ctx.fill();
    }
    if (stroke) {
      ctx.strokeStyle = stroke;
      ctx.lineWidth = width;
      ctx.stroke();
    }
  }

  function project([x, y, z = 0]) {
    return [149 + x - y, 93 + (x + y) * .48 - z];
  }

  function shape(points, fill, stroke, width) {
    path(points.map(project), fill, stroke, width);
  }

  function block(x, y, w, d, z, base, colors) {
    const a = [x, y, z], b = [x + w, y, z];
    const c = [x + w, y + d, z], e = [x, y + d, z];
    shape([e, c, [c[0], c[1], base], [e[0], e[1], base], e], colors[1]);
    shape([b, c, [c[0], c[1], base], [b[0], b[1], base], b], colors[2]);
    shape([a, b, c, e, a], colors[0]);
  }

  // The anchor, axes and floor stay fixed. The state only changes the overlays.
  for (let offset = -140; offset <= 180; offset += 16) {
    shape([[offset, -170], [offset, 235]], null, "#daceb5", .55);
    shape([[-170, offset], [235, offset]], null, "#daceb5", .55);
  }
  const outline = [[0, 0], [108, 0], [108, 94], [0, 94], [0, 0]];
  if (record.state === "absent") {
    ctx.setLineDash([4, 3]);
    shape(outline, null, ink, 2);
    return;
  }
  block(0, 0, 108, 94, 0, -7, ["#d9bd8b", "#90734e", "#aa8e62"]);
  for (let offset = 12; offset < 94; offset += 12) {
    shape([[1, offset, .4], [107, offset, .4]], null, "#b49768", .65);
  }
  const wall = record.state === "open" ? "#587667" : "#ae966e";
  shape([[0, 0], [108, 0], [108, 0, 56], [0, 0, 56], [0, 0]], wall);
  shape([[0, 0], [0, 94], [0, 94, 56], [0, 0, 56], [0, 0]],
    record.state === "open" ? "#829480" : "#c4ac84");
  furnish({shape, block}, record);

  if (record.state === "construction") {
    const red = "#8b3a28";
    for (const x of [79, 104]) {
      shape([[x, 72], [x, 72, 64]], null, red, 2.8);
      shape([[x, 91], [x, 91, 64]], null, red, 2.8);
    }
    shape([[79, 91, 10], [104, 91, 62], [79, 91, 62], [104, 91, 10]], null, red, 2);
    shape([[79, 72, 50], [104, 72, 50], [104, 91, 50], [79, 91, 50]], "#d2a464", red);
    ctx.font = "bold 10px system-ui, sans-serif";
    const label = record.builder;
    if (label) {
      const width = ctx.measureText(label).width + 12;
      ctx.fillStyle = red;
      ctx.fillRect(222, 87, width, 16);
      ctx.fillStyle = "#fff7e8";
      ctx.fillText(label, 228, 99);
      path([[222, 101], project([104, 91, 55])], null, red, 1);
    }
  }
  if (record.state === "closed") {
    shape([[17, 94, 3], [17, 94, 30]], null, ink, 3);
    shape([[82, 94, 3], [82, 94, 30]], null, ink, 3);
    shape([[17, 94, 25], [82, 94, 25]], null, "#8b3a28", 7);
    for (const x of [25, 39, 53, 67]) {
      shape([[x, 94, 19], [x + 6, 94, 31]], null, "#e6c898", 2.5);
    }
  }
  if (record.state === "open") {
    shape([[92, 81, 1], [92, 104, 1]], null, "#335b4b", 2.5);
    shape([[86, 98, 1], [92, 104, 1], [98, 98, 1]], null, "#335b4b", 2.5);
  }
}

function drawBench({block, shape}, record) {
  const timber = ["#d7aa67", "#84603c", "#9f7545"];
  block(20, 30, 49, 27, 19, 0, timber);
  block(16, 27, 57, 33, 25, 18, timber);
  for (const x of [24, 39, 54]) {
    shape([[x, 34, 25.3], [x + 9, 34, 25.3], [x + 9, 48, 25.3], [x, 48, 25.3]],
      "#eaddb7", "#947a52", .6);
  }
  if (record.state === "open") {
    for (const [x, color] of [[13, "#e6d9ad"], [28, "#bfcea7"], [43, "#edc18a"], [58, "#e6d9ad"]]) {
      shape([[x, 1, 29], [x + 10, 1, 29], [x + 10, 1, 46], [x, 1, 46]], color, "#504839", .7);
      shape([[x + 2, 1.2, 40], [x + 8, 1.2, 40]], null, "#6a6552", .7);
    }
  }
}

function drawSalvage({block, shape}, record) {
  const pine = ["#d7aa67", "#84603c", "#9f7545"];
  const crate = ["#bf9463", "#755746", "#926e4f"];
  block(10, 20, 19, 22, 21, 0, crate);
  block(10, 49, 19, 22, 15, 0, crate);
  block(39, 22, 42, 25, 19, 0, pine);
  block(35, 19, 50, 31, 25, 19, pine);
  if (record.state === "open") {
    shape([[43, 29, 25.2], [72, 29, 25.2], [72, 45, 25.2], [43, 45, 25.2]],
      "#f5e3b8");
    for (const y of [33, 37, 41]) {
      shape([[47, y, 25.4], [67, y, 25.4]], null, "#547668", .8);
    }
  }
}

function drawStudy({block, shape}, record) {
  const walnut = ["#af8059", "#644632", "#866046"];
  block(12, 4, 57, 10, 9, 0, walnut);
  block(12, 4, 3, 10, 48, 9, walnut);
  block(66, 4, 3, 10, 48, 9, walnut);
  for (const z of [26, 48]) {
    block(12, 4, 57, 10, z, z - 3, walnut);
  }
  block(24, 48, 48, 25, 18, 0, walnut);
  block(22, 45, 52, 31, 23, 18, walnut);
  if (record.state === "open") {
    for (const [x, cover] of [[19, "#925443"], [31, "#59705e"], [43, "#d2a058"]]) {
      block(x, 6, 8, 7, 41, 26, ["#edddbc", cover, cover]);
    }
    shape([[35, 53, 23.2], [59, 53, 23.2], [59, 67, 23.2], [35, 67, 23.2]],
      "#f5e3b8");
    shape([[47, 53, 23.4], [47, 67, 23.4]], null, "#997a5d", .85);
  }
}

for (const journey of journeys) {
  renderJourney(document.getElementById("journeys"), journey);
}
