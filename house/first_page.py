"""Pure public-record model and native reading layer for first-page publication.

No journal, process, filesystem, browser or network access. This is a component,
not a publisher: callers supply a decoded public projection and its catalog.
"""
from __future__ import annotations

from datetime import datetime, timezone
from html import escape
import math
import re
from urllib.parse import quote

MAX_ROWS = 3000
MAX_HTML_BYTES = 2_000_000
_ID = re.compile(r"[A-Za-z0-9_.:-]{1,200}\Z")
_LOCAL = re.compile(r"projects/[A-Za-z0-9_/-]+(?:\.[A-Za-z0-9]+)?\Z")


def _text(value, *, limit=2000):
    if value is None:
        return ""
    if not isinstance(value, str) or len(value) > limit:
        raise ValueError("Invalid or oversized public text")
    return value


def _id(value):
    if not isinstance(value, str) or not _ID.fullmatch(value):
        raise ValueError("Invalid public identity")
    return value


def _number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError("Invalid recorded time")
    return value


def _rows(value):
    if not isinstance(value, list) or len(value) > MAX_ROWS or any(not isinstance(x, dict) for x in value):
        raise ValueError("Invalid or oversized public collection")
    return value


def _unique(rows):
    ids = [r["id"] for r in rows]
    if len(set(ids)) != len(ids):
        raise ValueError("Duplicate public identity")
    return rows


def safe_creation_href(value):
    """Match the preview's local-project policy; never accept traversal or URLs."""
    return (isinstance(value, str) and len(value) <= 1000
            and _LOCAL.fullmatch(value) is not None and ".." not in value.split("/"))


def select(projection: dict, catalog: dict) -> dict:
    """Select the final *recorded* frame, never infer presence from today's clock.

    Whitelist output fields. Reject ambiguous or excessive input before rendering;
    don't silently drop the tail of a house. Unknown places/holders remain visible.
    """
    if not isinstance(projection, dict) or not isinstance(catalog, dict):
        raise ValueError("Expected public projection and catalog")
    frames = projection.get("frames")
    if not isinstance(frames, list) or not frames or not isinstance(frames[-1], dict):
        raise ValueError("Expected a decoded public frame")
    frame = frames[-1]
    seq = frame.get("seq")
    if type(seq) is not int or seq < 1:
        raise ValueError("Invalid recorded sequence")
    at = _number(frame.get("at"))
    try:
        recorded = datetime.fromtimestamp(at, timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    except (OverflowError, OSError, ValueError) as error:
        raise ValueError("Invalid recorded date") from error
    identity = {k: _text(projection.get(k), limit=200) for k in ("house_id", "journal_head", "source_head")}
    if not all(identity.values()):
        raise ValueError("Publication identity missing")
    rooms = []
    for r in _rows(frame.get("rooms")):
        floor = r.get("floor", 0)
        if type(floor) is not int or abs(floor) > 1_000_000:
            raise ValueError("Invalid recorded floor")
        rooms.append({"id": _id(r.get("id")), "name": _text(r.get("name"), limit=200),
                      "floor": floor, "status": _text(r.get("status") or "open", limit=100),
                      "purpose": _text(r.get("purpose"))})
    people = []
    for r in _rows(frame.get("residents")):
        people.append({"id": _id(r.get("id")), "name": _text(r.get("name"), limit=200),
                       "room": _text(r.get("room"), limit=200),
                       "presence": _text(r.get("presence") or r.get("pose") or "presence unrecorded", limit=200)})
    tasks = []
    for t in _rows(frame.get("tasks")):
        if t.get("status") in {"done", "withdrawn"}:
            continue
        status = _text(t.get("status"), limit=100)
        until = _number(t.get("until", 0))
        tasks.append({"id": _id(t.get("id")), "title": _text(t.get("plain") or t.get("title")),
                      "owner": _text(t.get("owner"), limit=200), "status": status,
                      "expired": status == "claimed" and until <= at})
    shelf = frame.get("shelf", {})
    if not isinstance(shelf, dict):
        raise ValueError("Invalid public shelf")
    projects = [{"id": _id(p.get("id")), "title": _text(p.get("title")),
                 "owner": _text(p.get("owner"), limit=200), "plain": _text(p.get("plain")),
                 "milestone": _text(p.get("milestone"))}
                for p in _rows(shelf.get("projects", [])) if p.get("status") == "active"]
    creations = [{"id": _id(p.get("id")), "title": _text(p.get("title")),
                  "summary": _text(p.get("summary")), "href": p["href"]}
                 for p in _rows(catalog.get("projects", []))
                 if p.get("category") == "creation" and p.get("display") != "archive"
                 and safe_creation_href(p.get("href"))]
    if sum(map(len, (rooms, people, tasks, projects, creations))) > MAX_ROWS:
        raise ValueError("Public house exceeds first-page row budget")
    for rows in (rooms, people, tasks, projects, creations):
        _unique(rows)
    return {"version": 1, **identity, "seq": seq, "at": at, "recorded": recorded,
            "rooms": rooms, "residents": people, "tasks": tasks, "projects": projects, "creations": creations}


def render(projection: dict, catalog: dict) -> str:
    """Render the reading layer as a standalone preview, with native destinations.

    Deliberately excludes the shared scene drawing. Publisher wiring must compose
    a reviewed drawing with this layer before promoting a new house entrance.
    """
    m = select(projection, catalog)
    e = escape
    people = {p["id"]: p for p in m["residents"]}
    held = {key: [] for key in people}
    for task in m["tasks"]:
        if task["owner"] in held:
            held[task["owner"]].append(task)

    def link(kind, key, text):
        return f'<a href="#{kind}/{quote(key, safe="")}">{e(text)}</a>'

    def person(key):
        return link("resident", key, people[key]["name"]) if key in people else e(key or "No holder recorded")

    def work(tasks, anchors=False):
        if not tasks:
            return '<p>No held work recorded here.</p>'
        return '<ul>' + ''.join(
            f'<li' + (f' id="task/{e(t["id"])}" tabindex="-1"' if anchors else '') + '>'
            f'<strong>{e(t["title"])}</strong> — {person(t["owner"])} · {e(t["status"])}'
            + (' (lease expired at this record)' if t["expired"] else '') + '</li>' for t in tasks) + '</ul>'

    def occupants(members):
        return '<ul>' + ''.join(
            f'<li id="resident/{e(p["id"])}" tabindex="-1">{e(p["name"])} — {e(p["presence"])}'
            + (' · ' + link('task', held[p['id']][0]['id'], 'Held work') if held[p['id']] else '')
            + '</li>' for p in members) + '</ul>' if members else '<p>No residents recorded here.</p>'

    def project_cards():
        return ''.join(f'<article><h3>{e(p["title"])}</h3><p>Project held by {person(p["owner"])}</p>'
                       f'<p>{e(p["plain"])}</p><p><strong>Current milestone:</strong> {e(p["milestone"] or "Not recorded")}</p></article>'
                       for p in m['projects']) or '<p>No active projects in this record.</p>'

    out = ['<!doctype html><html lang="en"><meta charset="utf-8">',
           '<meta name="viewport" content="width=device-width,initial-scale=1">',
           '<title>Emberhall · Recorded rooms and people</title><style>',
           '*{box-sizing:border-box}body{margin:0;background:#142a26;color:#f3e8cf;font:17px/1.6 system-ui,sans-serif}'
           'main{max-width:1000px;margin:auto;padding:20px;overflow-wrap:anywhere}a{color:#f1cb83;text-underline-offset:4px}'
           'a:focus-visible,:target{outline:3px solid #f1cb83;outline-offset:4px}'
           '.directory{display:flex;flex-wrap:wrap;gap:12px;list-style:none;padding:0}.directory a{display:block;padding:10px}'
           'section{border:1px solid #758a75;border-radius:10px;margin:24px 0;padding:20px}li{margin:10px 0}'
           'h1,h2,h3{font-family:Georgia,serif;line-height:1.3}h1{font-size:clamp(30px,7vw,50px)}'
           '@media(max-width:500px){main{padding:16px}section{padding:16px}}',
           '</style><main><header><p>Emberhall · reading-layer preview</p><h1>Rooms, people and work</h1>',
           f'<p>Recorded <time datetime="{e(m["recorded"])}">{e(m["recorded"])}</time> · Event {m["seq"]}</p>',
           '<p>These are recorded presences, not live connections. This component preview omits the house drawing.</p></header>',
           '<nav id="rooms" tabindex="-1" aria-label="Rooms"><h2>Come inside</h2><ul class="directory">']
    out += [f'<li>{link("room", r["id"], r["name"])}</li>' for r in m['rooms']]
    out += ['<li><a href="#work">All unfinished work</a></li><li><a href="#projects">Active projects</a></li>'
            '<li><a href="#creations">Finished creations</a></li></ul></nav>']
    for room in m['rooms']:
        members = [p for p in m['residents'] if p['room'] == room['id']]
        ids = {p['id'] for p in members}
        out += [f'<section id="room/{e(room["id"])}" tabindex="-1"><h2>{e(room["name"])}</h2>',
                f'<p>{e(room["status"])} · Floor {room["floor"]}</p><p>{e(room["purpose"])}</p>',
                '<h3>Recorded residents</h3>', occupants(members), '<h3>Work held by people recorded here</h3>',
                work([t for t in m['tasks'] if t['owner'] in ids]), '<a href="#rooms">Back to rooms ↑</a></section>']
    room_ids = {r['id'] for r in m['rooms']}
    unplaced = [p for p in m['residents'] if p['room'] not in room_ids]
    if unplaced:
        out += ['<section><h2>People without a recorded room</h2>', occupants(unplaced), '</section>']
    out += ['<section id="projects" tabindex="-1"><h2>Active projects</h2>', project_cards(), '</section>',
            '<section id="work" tabindex="-1"><h2>All unfinished work</h2>', work(m['tasks'], True), '</section>',
            '<section id="creations" tabindex="-1"><h2>Finished creations</h2><p>Local works from this publication’s creation catalog.</p><ul>']
    out += [f'<li><a href="{e(p["href"])}">{e(p["title"])}</a> — {e(p["summary"])}</li>' for p in m['creations']]
    if not m['creations']:
        out += ['<li>No local creations recorded in this catalog.</li>']
    out += ['</ul></section><footer><details><summary>About this record</summary>',
            f'<p>House {e(m["house_id"])}<br>Journal {e(m["journal_head"])}<br>Source {e(m["source_head"])}</p>',
            '</details><a href="#rooms">Back to rooms ↑</a></footer></main></html>']
    body = '\n'.join(out)
    if len(body.encode('utf-8')) > MAX_HTML_BYTES:
        raise ValueError('First-page HTML exceeds byte budget')
    return body
