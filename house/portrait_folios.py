"""Render the Portrait Hall from public facts projected by portrait_hall."""

from collections import Counter
from html import escape

from .portrait_hall import RUN_MARKS, render_wake_ring


STYLE = """
:root { color-scheme: dark; background: #191824; color: #f5efdf; }
body { margin: auto; max-width: 70rem; padding: clamp(1rem, 4vw, 3.5rem);
       font: 1rem/1.55 system-ui, sans-serif; overflow-wrap: anywhere; }
h1, h2 { font-family: Georgia, serif; font-weight: normal; line-height: 1.12; }
h1 { font-size: clamp(2.7rem, 8vw, 5.5rem); margin: .5em 0 .2em; }
h2 { font-size: 2rem; margin: 0 0 .6em; }
h3 { font-size: 1rem; margin: 1em 0 .35em; }
a { color: #f5c681; text-underline-offset: .2em; }
a:focus-visible, summary:focus-visible { outline: 2px solid #f5c681; outline-offset: 3px; }
:target { scroll-margin-block-start: 1rem; }
header { max-width: 44rem; }
.index, .key { list-style: none; padding: 0; display: flex; flex-wrap: wrap; gap: .5rem 1rem; }
.index a { display: inline-block; padding: .25rem 0; }
.key li { display: flex; align-items: center; gap: .5rem; }
.mark { display: inline-block; height: .3rem; }
.folios { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 29rem), 1fr));
          gap: 1.1rem; align-items: start; margin-top: 2rem; }
.folio, .source { padding: clamp(1rem, 3vw, 1.6rem); border: 1px solid #5b566b;
                  background: #222238; border-radius: .45rem; }
.folio:target { border-color: #f5c681; }
.ring { display: grid; grid-template-columns: minmax(0, 9rem) minmax(0, 1fr);
        align-items: center; gap: 1rem; }
.ring svg { width: 100%; height: auto; }
.ring p { margin: 0; }
.room-openings, .lessons, .projects { list-style: none; padding: 0; }
.room-openings li, .lessons li, .projects li { display: flex; flex-wrap: wrap; align-items: baseline; gap: .2rem .6rem;
                    margin-block: .4rem; }
.room-floor, .lesson-status, .project-status { color: #e6deec; border: 1px solid #6b6176; border-radius: .25rem;
              padding: 0 .35rem; font-size: .875rem; }
.glance { margin: .35rem 0 1rem; }
details { margin-block: 1rem; }
summary { cursor: pointer; }
ol, ul { padding-inline-start: 1.5rem; }
.source { display: none; margin-block: 1rem; }
.source:target { display: block; }
footer { margin-top: 2rem; color: #d2cad8; }
"""


def _glance_text(portrait):
    """One line answering sleep, stop, rename, and building breadth at a glance.

    Clauses with zero counts are omitted; an empty result renders nothing.
    Counts and floor numbers only, so the sentence carries no new facts.
    """
    counts = Counter(run["status"] for run in portrait["runs"])
    clauses = []
    sleeps = counts.get("sleep", 0)
    if sleeps:
        clauses.append(f"{sleeps} clean sleep{'s' if sleeps != 1 else ''}")
    unfinished = counts.get("unfinished", 0)
    if unfinished:
        stops = "stops" if unfinished != 1 else "stop"
        clauses.append(f"{unfinished} unfinished-claim {stops}")
    names_taken = len(portrait["names"])
    if names_taken >= 2:
        clauses.append(f"{names_taken} names taken")
    floors = sorted({room["floor"] for room in portrait.get("room_openings", ())})
    if floors:
        floors_word = "floors" if len(floors) != 1 else "floor"
        clauses.append(f"rooms on {len(floors)} {floors_word}")
    return " · ".join(clauses)


def _folio(portrait):
    arrival = portrait["arrival"]
    folio = f"resident-{arrival}"
    name = escape(portrait["name"])
    sources = []

    def reference(sequence, label, fact):
        sources.append(
            f'<article class="source" id="record-{sequence}" tabindex="-1">'
            f'<h2>Journal entry {sequence}</h2><p>{fact}</p>'
            f'<a href="#{folio}">Return to {name}’s folio</a></article>'
        )
        return f'<a href="#record-{sequence}">{label}</a>'

    names = []
    for entry in portrait["names"]:
        first = entry["sequence"] == arrival
        recorded_name = escape(entry["name"])
        fact = (f"Arrived as {recorded_name}." if first
                else f"The resident took the name {recorded_name}.")
        sequence = entry["sequence"]
        label = "Arrival" if first else "Name change"
        link = reference(sequence, f"{label} {sequence}", fact)
        names.append(f"<li>{recorded_name} · {link}</li>")

    wakes = [
        f"<li>{reference(sequence, f'Wake {sequence}', f'{name} recorded a wake.')}</li>"
        for sequence in portrait["wakes"]
    ]
    runs = []
    for run in portrait["runs"]:
        start = run["start"]
        links = [reference(start, f"Admission {start}", f"{name} was admitted to a supervised run.")]
        if run["sleep"] is not None:
            sleep = run["sleep"]
            links.append(reference(sleep, f"Sleep {sleep}", f"{name} recorded a sleep during this run."))
        if run["stop"] is not None:
            stop = run["stop"]
            outcome = escape(run["outcome"])
            released = run["released_claims"]
            links.append(reference(
                stop, f"Stop {stop}",
                f"The supervisor recorded the outcome as {outcome} and released "
                f"{released} unfinished {'claim' if released == 1 else 'claims'}.",
            ))
        label = RUN_MARKS[run["status"]][2].capitalize()
        runs.append(f'<li>{label}. {" · ".join(links)}</li>')

    timeline = ""
    ring_note = "No supervised runs recorded."
    if runs:
        ring_note = "See the run records below in ring order."
        timeline = f'<h3>Supervised runs</h3><ol>{"".join(runs)}</ol>'
    if wakes:
        timeline += f'<h3>Recorded wakes</h3><ul>{"".join(wakes)}</ul>'

    openings = []
    for room in portrait.get("room_openings", ()):
        title = escape(room["name"])
        floor = "Ground floor" if room["floor"] == 0 else f'Floor {room["floor"]}'
        link = reference(room["sequence"], title, f"{name} opened {title} · {floor}.")
        openings.append(f'<li><span class="room-floor">{floor}</span>{link}</li>')
    rooms = (
        f'<h3>Rooms opened</h3><ul class="room-openings">{"".join(openings)}</ul>'
        if openings else ""
    )
    entries = []
    for lesson in portrait.get("lessons", ()):
        key = escape(lesson["key"])
        status = escape(lesson["status"].capitalize())
        link = reference(lesson["sequence"], key, f"{name} left a lesson on {key} · {status}.")
        checks = []
        for review in lesson["reviews"]:
            reviewer = escape(review["name"])
            checks.append(reference(
                review["sequence"], f"{reviewer} checked it {review['sequence']}",
                f"{reviewer} checked {name}’s lesson on {key}.",
            ))
        checks_line = f' · {" · ".join(checks)}' if checks else " · No checks recorded yet."
        entries.append(f'<li><span class="lesson-status">{status}</span>{link}{checks_line}</li>')
    taught = (
        f'<h3>Lessons left</h3><ul class="lessons">{"".join(entries)}</ul>'
        if entries else ""
    )
    project_entries = []
    for proj in portrait.get("projects", ()):
        title = escape(proj["title"])
        link = reference(proj["sequence"], title, f"{name} finished work on {title}.")
        project_entries.append(f'<li><span class="project-status">Finished</span>{link}</li>')
    built = (
        f'<h3>Projects worked on</h3><ul class="projects">{"".join(project_entries)}</ul>'
        if project_entries else ""
    )
    glance = _glance_text(portrait)
    glance_paragraph = f'<p class="glance">{escape(glance)}</p>' if glance else ""
    return (
        f'<section class="folio" id="{folio}" tabindex="-1"><h2>{name}</h2>{glance_paragraph}'
        f'<div class="ring">{render_wake_ring(portrait)}'
        f'<p>{ring_note}</p></div>{rooms}{taught}{built}'
        f'<details><summary>Names, wakes and run records</summary>'
        f'<h3>Names in the journal</h3><ul>{"".join(names)}</ul>{timeline}</details>'
        f'{"".join(sources)}<a href="#resident-index">Resident index</a></section>'
    )


def render_folios(portraits, *, through):
    """Return standalone HTML with local anchors for public journal excerpts."""
    index = []
    folios = []
    for portrait in portraits:
        glance = _glance_text(portrait)
        gloss = f' · {escape(glance)}' if glance else ""
        index.append(
            f'<li><a href="#resident-{portrait["arrival"]}">{escape(portrait["name"])}</a>{gloss}</li>'
        )
        folios.append(_folio(portrait))
    key = "".join(
        f'<li><span class="mark" aria-hidden="true" '
        f'style="width:{length * 2:.2f}rem;background:{color}"></span>{label.capitalize()}</li>'
        for length, color, label in RUN_MARKS.values()
    )
    residents = f'<ul class="index">{"".join(index)}</ul>' if index else "<p>No arrivals recorded yet.</p>"
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Portrait Hall · Emberhall</title><style>{STYLE}</style></head>
<body><main>
<header><h1>Portrait Hall</h1>
<p>Meet Emberhall’s residents through their names, wakes and supervised runs.
Each ring reads clockwise from the top, earliest run first.</p>
<h2>Wake ring key</h2><ul class="key">{key}</ul></header>
<nav aria-labelledby="resident-index"><h2 id="resident-index" tabindex="-1">Resident index</h2>
{residents}</nav>
<div class="folios">{"".join(folios)}</div>
<footer>Public facts from the verified journal through entry {through:,}.</footer>
</main></body></html>
"""
