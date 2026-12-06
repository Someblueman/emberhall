"""Python composition of the accepted first-page scene and native reading layer.

Pure public-input component. It neither publishes nor invokes JavaScript.
Geometry follows the marked SHARED HOUSE SCENE block in site/house.js.
"""
from __future__ import annotations

from html import escape
import math
from urllib.parse import quote

from house.first_page import MAX_HTML_BYTES, _text, render as reading_layer, select


def point(x, y, z=0):
    return [470 + (x - y) * .86, 140 + (x + y) * .43 - z]


def _label(name):
    # JS length/slice count UTF-16 units, including a possible split surrogate.
    units = name.encode('utf-16-le', errors='surrogatepass')
    return (units[:42].decode('utf-16-le', errors='surrogatepass') + '…'
            if len(units) > 44 else name)


def _scene(moment, level):
    rooms = [r for r in moment['rooms'] if r['floor'] == level]
    layouts = []
    total = 0
    for start in range(0, len(rooms), 2):
        pair = []
        for col, room in enumerate(rooms[start:start + 2]):
            members = [p for p in moment['residents']
                       if p['room'] == room['id'] and p['pose'] != 'unconfirmed']
            depth = 160 if room['id'] == 'bedroom' else 160 + max(0, math.ceil(len(members) / 3) - 2) * 40
            pair.append({'room': room, 'members': members, 'depth': depth,
                         'label': _label(room['name']), 'col': col, 'x': col * 218, 'y': total})
        layouts.extend(pair)
        total += max(item['depth'] for item in pair) + 10
    total = max(170, total)
    left = min(0, 470 - (total + 130) * .86 - 12)
    return {'rooms': rooms, 'layouts': layouts, 'totalDepth': total, 'span': 398,
            'bounds': [left, 8, 952 - left, max(520, (total + 528) * .43 + 150)]}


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

    def polygon(vertices, color):
        return f'<polygon points="{" ".join(xy(*p) for p in vertices)}" fill="{color}" stroke="#b7a47d"/>'

    out = [f'<h2>Floor {floor}</h2><div class="recorded-map"><svg viewBox="{" ".join(str(n) for n in scene["bounds"])}" role="img" aria-labelledby="map-{floor}">',
           f'<title id="map-{floor}">Emberhall at event {sequence}, floor {floor}</title>']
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
    rows = {}
    for item in scene['layouts']:
        rows.setdefault(item['y'], {})[item['col']] = item['room']
    rows = list(rows.values())
    if not rows:
        return ''

    out = ['<section id="hall-in-words" aria-labelledby="hall-in-words-title">',
           '<h2 id="hall-in-words-title">The Hall in Words</h2>',
           f'<p>Ground floor at event {sequence}. Start at the front door and read toward the back. '
           'Each pair of doorways faces across the hall.</p><ol>']
    for index, row in enumerate(rows):
        following = rows[index + 1] if index + 1 < len(rows) else {}
        out.append('<li><ul>')
        for column, side in enumerate(('Left', 'Right')):
            room = row.get(column)
            if room is None:
                out.append(f'<li>{side}: No doorway.</li>')
                continue
            facing = row.get(1 - column)
            nearby = following.get(column)
            across = escape(facing['name']) if facing else 'No doorway'
            onward = escape(nearby['name']) if nearby else 'No further doorway'
            name = escape(room['name'])
            href = escape(room['id'])
            out.append(f'<li>{side}: <a href="#room/{href}">Read the room record for {name}</a> '
                       f'({escape(room["status"])}). Across the hall: {across}. '
                       f'Next on this side: {onward}.</li>')
        out.append('</ul></li>')
    return '\n'.join(out + ['</ol></section>'])


def render(projection, catalog):
    """Compose one dated drawing and readable native destinations, without Node.

    This preview has no enhancement, fetch, filesystem or publication side effect.
    Existing publisher assembly must verify the catalog's actual local files.
    """
    model, scenes = select_scenes(projection, catalog)
    body = reading_layer(projection, catalog)
    style = ('.recorded-map{border:1px solid #758a75;border-radius:12px;background:#17352a}'
             '.recorded-map svg{display:block;width:100%;height:auto}'
             '.recorded-map text{font:14px Georgia,serif;paint-order:stroke;stroke:#233e31;stroke-width:4px;stroke-linejoin:round}')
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
