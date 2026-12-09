"""Python composition of the accepted first-page scene and native reading layer.

Pure public-input component. It neither publishes nor invokes JavaScript.
Geometry follows the marked SHARED HOUSE SCENE block in site/house.js.
"""
from __future__ import annotations

from html import escape
import math
from urllib.parse import quote

from house.first_page import MAX_HTML_BYTES, _text, render as reading_layer, select


COURTYARD_WINGS = {
    'living': 'Threshold & Living',
    'memory': 'Memory & Assay',
    'making': 'Making & Exhibits',
    'council': 'Council & Study',
    'annex': 'Courtyard Annex',
}
WING_ORDER = ('living', 'memory', 'making', 'council', 'annex')
COURTYARD_SLOTS = {
    'bedroom': {'col': 0, 'row': 0, 'wing': 'living', 'facing': 'south'},
    'door': {'col': 1, 'row': 0, 'wing': 'living', 'facing': 'south'},
    'hearth': {'col': 2, 'row': 0, 'wing': 'living', 'facing': 'south'},
    'parlor': {'col': 3, 'row': 0, 'wing': 'living', 'facing': 'south'},
    'library': {'col': 0, 'row': 1, 'wing': 'memory', 'facing': 'east'},
    'archive': {'col': 1, 'row': 1, 'wing': 'memory', 'facing': 'east'},
    'workshop': {'col': 3, 'row': 1, 'wing': 'making', 'facing': 'west'},
    'toolshed': {'col': 4, 'row': 1, 'wing': 'making', 'facing': 'west'},
    'chronicle': {'col': 0, 'row': 2, 'wing': 'memory', 'facing': 'east'},
    'proof': {'col': 2, 'row': 2, 'wing': 'memory', 'facing': 'north'},
    'bench': {'col': 4, 'row': 2, 'wing': 'making', 'facing': 'west'},
    'assay': {'col': 0, 'row': 3, 'wing': 'memory', 'facing': 'east'},
    'counting': {'col': 1, 'row': 3, 'wing': 'memory', 'facing': 'north'},
    'council': {'col': 2, 'row': 3, 'wing': 'council', 'facing': 'north'},
    'gallery': {'col': 3, 'row': 3, 'wing': 'making', 'facing': 'north'},
    'salvage': {'col': 4, 'row': 3, 'wing': 'making', 'facing': 'west'},
    'anteroom': {'col': 0, 'row': 5, 'wing': 'annex', 'facing': 'north'},
    'seedhouse': {'col': 0, 'row': 4, 'wing': 'memory', 'facing': 'north'},
    'longtable': {'col': 1, 'row': 4, 'wing': 'council', 'facing': 'north'},
    'study': {'col': 2, 'row': 4, 'wing': 'council', 'facing': 'north'},
    'charter': {'col': 3, 'row': 4, 'wing': 'council', 'facing': 'north'},
    'steward': {'col': 4, 'row': 4, 'wing': 'council', 'facing': 'north'},
}
_COURTYARD_CELLS = {(2, 1), (1, 2), (2, 2), (3, 2)}
_FACING_STEP = {'north': (0, -1), 'south': (0, 1), 'east': (1, 0), 'west': (-1, 0)}


def point(x, y, z=0):
    return [470 + (x - y) * .86, 140 + (x + y) * .43 - z]


def _label(name):
    # JS length/slice count UTF-16 units, including a possible split surrogate.
    units = name.encode('utf-16-le', errors='surrogatepass')
    return (units[:42].decode('utf-16-le', errors='surrogatepass') + '…'
            if len(units) > 44 else name)


def _scene(moment, level):
    width = 180
    rooms = [r for r in moment['rooms'] if r['floor'] == level]
    if not rooms:
        return {'rooms': rooms, 'layouts': [], 'totalDepth': 170, 'span': 398,
                'courtyard': None, 'bounds': [0, 8, 952, 520]}
    has_known = any(r['id'] in COURTYARD_SLOTS for r in rooms)
    taken = set()
    annex_idx = 0
    placed = []
    for room in rooms:
        members = [p for p in moment['residents']
                   if p['room'] == room['id'] and p['pose'] != 'unconfirmed']
        depth = 160 if room['id'] == 'bedroom' else 160 + max(0, math.ceil(len(members) / 3) - 2) * 40
        known = COURTYARD_SLOTS.get(room['id'])
        if known is not None and (known['col'], known['row']) not in taken:
            slot = known
        else:
            while True:
                col = 1 + (annex_idx % 4) if has_known else annex_idx % 2
                row = 5 + (annex_idx // 4) if has_known else annex_idx // 2
                annex_idx += 1
                if (col, row) not in taken:
                    facing = 'north' if has_known else ('west' if col == 1 else 'east')
                    slot = {'col': col, 'row': row, 'wing': 'annex', 'facing': facing}
                    break
        taken.add((slot['col'], slot['row']))
        placed.append({
            'room': room, 'members': members, 'depth': depth,
            'label': _label(room['name']), 'col': slot['col'], 'row': slot['row'],
            'wing': slot['wing'], 'wingName': COURTYARD_WINGS[slot['wing']],
            'facing': slot['facing'],
        })

    used_cols = sorted({i['col'] for i in placed})
    used_rows = sorted({i['row'] for i in placed})
    col_x = {}
    cx = 0
    for idx, c in enumerate(used_cols):
        if idx > 0:
            prev = used_cols[idx - 1]
            gap = 14
            if c - prev > 1:
                gap = width + 28
            elif (prev == 1 and c == 2) or (prev == 2 and c == 3):
                gap = 28
            cx += width + gap
        col_x[c] = cx

    row_depth = {}
    for item in placed:
        row_depth[item['row']] = max(row_depth.get(item['row'], 0), item['depth'])
    row_y = {}
    cy = 0
    for idx, r in enumerate(used_rows):
        if idx > 0:
            prev = used_rows[idx - 1]
            gap = 16
            if prev < 2 and r > 2:
                gap = 120
            elif r - prev > 1:
                gap = 64
            elif prev == 0 and r == 1:
                gap = 28
            elif prev == 3 and r == 4:
                gap = 20
            cy += row_depth[prev] + gap
        row_y[r] = cy

    layouts = sorted(
        [dict(item, x=col_x[item['col']], y=row_y[item['row']]) for item in placed],
        key=lambda i: (i['row'], i['col']),
    )

    wings = {i['wing'] for i in layouts}
    courtyard = None
    if has_known and len(wings) >= 2:
        zones = []
        if 2 in col_x and 1 in row_y and (2, 1) not in taken:
            zones.append({'kind': 'forecourt', 'x': col_x[2], 'y': row_y[1], 'w': width, 'h': row_depth[1]})
        if 2 in row_y:
            free = [c for c in (1, 2, 3) if c in col_x and (c, 2) not in taken]
            # A room in the plaza row splits the plaza into contiguous runs.
            run = []
            for c in free:
                if run and c - run[-1] > 1:
                    zones.append({'kind': 'plaza', 'x': col_x[run[0]], 'y': row_y[2],
                                  'w': col_x[run[-1]] + width - col_x[run[0]], 'h': row_depth[2]})
                    run = []
                run.append(c)
            if run:
                zones.append({'kind': 'plaza', 'x': col_x[run[0]], 'y': row_y[2],
                              'w': col_x[run[-1]] + width - col_x[run[0]], 'h': row_depth[2]})
        else:
            before = [r for r in used_rows if r < 2]
            after = [r for r in used_rows if r > 2]
            if before and after:
                rb, ra = before[-1], after[0]
                y0, y1 = row_y[rb] + row_depth[rb] + 10, row_y[ra] - 10
                x0 = col_x[1] if 1 in col_x else col_x[used_cols[0]]
                x1 = (col_x[3] if 3 in col_x else col_x[used_cols[-1]]) + width
                if y1 > y0 and x1 > x0:
                    zones.append({'kind': 'plaza', 'x': x0, 'y': y0, 'w': x1 - x0, 'h': y1 - y0})
        if zones:
            main = next((z for z in zones if z['kind'] == 'plaza'), zones[0])
            courtyard = {'zones': zones, 'cx': main['x'] + main['w'] / 2, 'cy': main['y'] + main['h'] * .34}

    zones = courtyard['zones'] if courtyard else []
    for item in layouts:
        dx, dy = _FACING_STEP[item['facing']]
        target = (item['col'] + dx, item['row'] + dy)
        kind = 'forecourt' if target == (2, 1) else 'plaza'
        axis, extent = ('y', 'h') if dx else ('x', 'w')
        midpoint = item[axis] + (item['depth'] if dx else width) / 2
        item['opensToCourtyard'] = target in _COURTYARD_CELLS and any(
            zone['kind'] == kind and zone[axis] <= midpoint <= zone[axis] + zone[extent]
            for zone in zones
        )

    span = max(i['x'] + width for i in layouts)
    total = max(170, max(i['y'] + i['depth'] for i in layouts))
    min_x, max_x, min_y, max_y = math.inf, -math.inf, math.inf, -math.inf

    def include(px, py, pz):
        nonlocal min_x, max_x, min_y, max_y
        sx, sy = point(px, py, pz)
        if sx < min_x:
            min_x = sx
        if sx > max_x:
            max_x = sx
        if sy < min_y:
            min_y = sy
        if sy > max_y:
            max_y = sy

    for item in layouts:
        x, y, depth = item['x'], item['y'], item['depth']
        include(x, y, 62)
        include(x + width, y, 62)
        include(x, y + depth, 62)
        include(x + width, y, 0)
        include(x, y + depth, 0)
        include(x + width, y + depth, 0)
        if item['room']['id'] == 'door':
            include(x + 78, y - 74, 0)
        if item['room']['id'] == 'hearth':
            include(x + 67, y - 17, 118)

    left = min_x - 66
    top = min(8, min_y - 48)
    bw = max(520, max_x + 66 - left)
    bh = max(420, max_y + 72 - top)
    return {'rooms': rooms, 'layouts': layouts, 'totalDepth': total, 'span': span,
            'courtyard': courtyard, 'bounds': [left, top, bw, bh]}


def select_scenes(projection, catalog):
    """Validate public data once and select drawing-only fields without mutation.

    Unconfirmed people remain in the readable directory but not the symbolic
    drawing, matching the accepted scene. Pose is recorded, never inferred.
    """
    model = select(projection, catalog)
    original = projection['frames'][-1]
    poses = {p['id']: _text(p.get('pose'), limit=200) for p in original['residents']}
    moment = {'rooms': model['rooms'], 'residents': [dict(p, pose=poses[p['id']]) for p in model['residents']]}
    return model, [_scene(moment, floor) for floor in sorted({r['floor'] for r in model['rooms']})]


def _svg(scene, sequence, floor):
    def e(text):
        # A JS slice can end in a lone high surrogate. Browsers display U+FFFD.
        return escape(text.encode('utf-16-le', errors='surrogatepass').decode('utf-16-le', errors='replace'))

    def xy(x, y, z=0):
        return ','.join(f'{n:.2f}' for n in point(x, y, z))

    def polygon(vertices, color, stroke='#b7a47d', cls=None):
        klass = f' class="{cls}"' if cls else ''
        return f'<polygon{klass} points="{" ".join(xy(*p) for p in vertices)}" fill="{color}" stroke="{stroke}"/>'

    out = [f'<h2 id="floor-{floor}-drawing">Floor {floor}</h2>'
           f'<div class="recorded-map" role="region" aria-labelledby="floor-{floor}-drawing" tabindex="0">'
           f'<svg viewBox="{" ".join(str(n) for n in scene["bounds"])}" role="img" aria-labelledby="map-{floor}">',
           f'<title id="map-{floor}">Emberhall at event {sequence}, floor {floor}</title>']
    courtyard = scene.get('courtyard')
    if courtyard and courtyard.get('zones'):
        for zone in courtyard['zones']:
            zx, zy, zw, zh = zone['x'], zone['y'], zone['w'], zone['h']
            out.append(polygon(
                [(zx - 6, zy - 6, -2), (zx + zw + 6, zy - 6, -2),
                 (zx + zw + 6, zy + zh + 6, -2), (zx - 6, zy + zh + 6, -2)],
                '#968665', '#6d634b', 'courtyard-plaza',
            ))
        fore = next((z for z in courtyard['zones'] if z['kind'] == 'forecourt'), None)
        plaza = next((z for z in courtyard['zones'] if z['kind'] == 'plaza'), None)
        if fore and plaza and plaza['y'] > fore['y'] + fore['h']:
            out.append(polygon(
                [(fore['x'] + 24, fore['y'] + fore['h'] - 2, -2),
                 (fore['x'] + fore['w'] - 24, fore['y'] + fore['h'] - 2, -2),
                 (fore['x'] + fore['w'] - 24, plaza['y'] + 2, -2),
                 (fore['x'] + 24, plaza['y'] + 2, -2)],
                '#968665', '#6d634b', 'courtyard-walkway',
            ))
        cx, cy = point(courtyard['cx'], courtyard['cy'], 0)
        out.append(f'<ellipse class="courtyard-garden" cx="{cx:.2f}" cy="{cy:.2f}" rx="34" ry="17" fill="#2c5741" stroke="#b8a47a" stroke-width="2"/>')
        out.append(f'<ellipse cx="{cx:.2f}" cy="{cy:.2f}" rx="20" ry="10" fill="#8d7e60" stroke="#d0b984" stroke-width="1.2"/>')
        out.append(f'<ellipse cx="{cx:.2f}" cy="{cy - 2:.2f}" rx="8" ry="4" fill="#5d4a3a" stroke="#c9a36b" stroke-width="1.2"/>')
        out.append(f'<circle class="courtyard-lantern" cx="{cx:.2f}" cy="{cy - 5:.2f}" r="3.8" fill="#f4c777"/>')
    for item in scene['layouts']:
        room, members = item['room'], item['members']
        x, y, depth = item['x'], item['y'], item['depth']
        lit = room['status'] != 'closed' and any(p['pose'] not in ('sleeping', 'unconfirmed') for p in members)
        out += [f'<a href="#room/{quote(room["id"], safe="")}"><title>{e(room["name"])}: {len(members)} recorded occupants, {e(room["status"])}</title>',
                polygon([(x, y), (x+180, y), (x+180, y+depth), (x, y+depth)], '#b99b6d' if lit else '#78816a'),
                polygon([(x, y), (x+180, y), (x+180, y, 62), (x, y, 62)], '#526e60'),
                polygon([(x, y), (x, y+depth), (x, y+depth, 62), (x, y, 62)], '#899e87')]
        label_x, label_y = point(x+92, y+2, 43)
        out.append(f'<text x="{label_x}" y="{label_y}" text-anchor="middle" fill="#fff0cb">{e(item["label"])}</text>')
        for i, person in enumerate(members[:6] if room['id'] == 'bedroom' else members):
            px, py = point(x+36+i % 3*53, y+97+i // 3*40, 15)
            color = '#d1c8bb' if person['pose'] == 'sleeping' else '#f4d28c'
            out.append(f'<circle cx="{px}" cy="{py}" r="5" fill="{color}"><title>{e(person["name"])} · {e(person["presence"])}</title></circle>')
        out.append('</a>')
    return '\n'.join(out + ['</svg></div>'])


def _hall_reading(scene, sequence):
    layouts = scene['layouts']
    if not layouts:
        return ''
    by_slot = {(i['col'], i['row']): i for i in layouts}
    by_wing = {}
    for item in layouts:
        by_wing.setdefault(item['wing'], []).append(item)
    wings = [w for w in WING_ORDER if w in by_wing] + [w for w in by_wing if w not in WING_ORDER]

    intro = ('Walk the wings around the Hearth Courtyard.' if any(i['opensToCourtyard'] for i in layouts)
             else 'Rooms are grouped by architectural wing.')
    out = ['<section id="hall-in-words" aria-labelledby="hall-in-words-title">',
           '<h2 id="hall-in-words-title">The Hall in Words</h2>',
           f'<p>Ground floor at event {sequence}. {intro} '
           'Each entry describes what its doorway faces.</p><ol>']
    for wing in wings:
        members = by_wing[wing]
        wing_name = escape(members[0]['wingName'])
        out.append('<li><ul>')
        for idx, item in enumerate(members):
            room = item['room']
            dx, dy = _FACING_STEP.get(item['facing'], (0, 0))
            target = (item['col'] + dx, item['row'] + dy)
            opposite = by_slot.get(target)
            if opposite is not None:
                opens = f'Across the passage: {escape(opposite["room"]["name"])}.'
            elif item['opensToCourtyard']:
                opens = 'Opens onto: Central Hearth Courtyard.'
            else:
                opens = 'Opens onto: Garden path.'
            next_room = members[idx + 1]['room']['name'] if idx + 1 < len(members) else None
            onward = f'Next in {wing_name}: {escape(next_room)}.' if next_room else 'End of this wing.'
            name = escape(room['name'])
            href = escape(room['id'])
            out.append(f'<li>{wing_name}: <a href="#room/{href}">Read the room record for {name}</a> '
                       f'({escape(room["status"])}). {opens} {onward}</li>')
        out.append('</ul></li>')
    return '\n'.join(out + ['</ol></section>'])


def render(projection, catalog):
    """Compose one dated drawing and readable native destinations, without Node.

    This preview has no enhancement, fetch, filesystem or publication side effect.
    Existing publisher assembly must verify the catalog's actual local files.
    """
    model, scenes = select_scenes(projection, catalog)
    body = reading_layer(projection, catalog)
    style = ('.recorded-map{overflow-x:auto;overscroll-behavior-x:contain;border:1px solid #758a75;border-radius:12px;background:#17352a}'
             '.recorded-map:focus-visible{outline:3px solid #f3e8cf;outline-offset:2px}'
             '.recorded-map svg{display:block;width:100%;height:auto}'
             '.recorded-map text{font:14px Georgia,serif;paint-order:stroke;stroke:#233e31;stroke-width:4px;stroke-linejoin:round}'
             '@media(max-width:600px){.recorded-map svg{width:960px;max-width:none}}')
    body = body.replace('</style>', style + '</style>', 1)
    body = body.replace('reading-layer preview', 'dated house preview', 1).replace(
        'This component preview omits the house drawing.',
        'The architecture and small figures are symbolic. Every recorded name is readable in the rooms below.', 1)
    floors = dict(zip(sorted({r['floor'] for r in model['rooms']}), scenes))
    drawing = '\n'.join(_svg(scene, model['seq'], floor) for floor, scene in floors.items())
    reading = _hall_reading(floors[0], model['seq']) if 0 in floors else ''
    if reading:
        body = body.replace('<li><a href="#work">', '<li><a href="#hall-in-words">Read the ground floor</a></li>'
                            '<li><a href="#work">', 1)
    marker = '</ul></nav>'
    if body.count(marker) != 1:
        raise ValueError('Reading-layer composition boundary changed')
    body = body.replace(marker, '\n'.join((marker, drawing, reading)), 1)
    if len(body.encode('utf-8')) > MAX_HTML_BYTES:
        raise ValueError('Composed first-page HTML exceeds byte budget')
    return body
