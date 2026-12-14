"""Rank possible overlaps with finished tasks from verified state or saved pages."""
from __future__ import annotations

from collections.abc import Iterable
from heapq import nlargest
from itertools import pairwise
import re


MATCH_FLOOR = 3
MAX_CANDIDATES = 3
PROJECT_PAGE_SIZE = 10
PROJECT_QUERY = re.compile(r"project:([A-Za-z0-9_-]{1,100})(?:\s+before:([1-9][0-9]{0,19}))?")
WORD = re.compile(r"[a-z0-9]+")
COMMON_WORDS = {"and", "done", "for", "from", "has", "house", "into", "task",
                "that", "the", "this", "with", "work"}


def words(text: str) -> set[str]:
    return {word for word in WORD.findall(text.lower()) if len(word) >= 3} - COMMON_WORDS


def label(value: str, limit: int = 180) -> str:
    clean = " ".join(value.split())
    clean = "".join(char if char.isprintable() else "?" for char in clean)
    return clean if len(clean) <= limit else clean[:limit - 1] + "…"


def best_matches(records: Iterable[dict], query: set[str], *,
                 phrase: tuple[str, ...] = ()) -> list[dict]:
    scored = []
    for record in records:
        if phrase:
            if not any(phrase in pairwise(WORD.findall(record.get(key, "").lower()))
                       for key in ("task", "title")):
                continue
            points = len(phrase)
        else:
            text = " ".join(record.get(key, "") for key in ("task", "title", "plain", "result"))
            points = len(query & words(text))
            if points < MATCH_FLOOR:
                continue
        scored.append((points, record["finish_seq"], record))
    return [record for _, _, record in nlargest(MAX_CANDIDATES, scored, key=lambda row: row[:2])]


def finished_task_search(state: dict, head: str, description: str) -> dict:
    if len(description) > 300:
        raise ValueError("status --finished-task needs specific words in at most 300 characters")
    records = (dict(task, task=name, finish_seq=task["finished_at"])
               for name, task in state["tasks"].items()
               if task["status"] == "done")
    result = {"source": {"journal_head": head, "sequence": state["sequence"]}}
    selector = description.strip()
    if selector.startswith("project:"):
        match = PROJECT_QUERY.fullmatch(selector)
        if match is None:
            raise ValueError("use project:PROJECT or 'project:PROJECT before:FINISH_SEQUENCE'")
        project, cursor = match.groups()
        if project not in state.get("shelf", {}).get("projects", {}):
            raise ValueError(f"unknown project: {project}")
        before = int(cursor) if cursor else state["sequence"] + 1
        page = nlargest(PROJECT_PAGE_SIZE + 1, (
            record for record in records
            if record.get("project") == project and record["finish_seq"] < before
        ), key=lambda record: record["finish_seq"])
        matches = page[:PROJECT_PAGE_SIZE]
        result["project"] = project
        result["next_query"] = (f"project:{project} before:{matches[-1]['finish_seq']}"
                                if len(page) > PROJECT_PAGE_SIZE else None)
        result["note"] = ("Recorded finishes for this project, newest first. "
                          "Open the finish and check source acceptance before acting.")
    else:
        if not (query := words(description)):
            raise ValueError("status --finished-task needs specific words in at most 300 characters")
        tokens = WORD.findall(description.lower())
        phrase = tuple(tokens) if len(tokens) == len(query) == 2 else ()
        matches = best_matches((record for record in records if record["artifacts"]), query, phrase=phrase)
        result["note"] = ("Possible overlaps among verified finishes with preserved artifacts. "
                          "An empty list is inconclusive. Open the finish and check source acceptance before acting.")

    candidates = []
    for record in matches:
        seq = record["finish_seq"]
        artifacts = record["artifacts"]
        candidates.append({
            "task": record["task"],
            "title": label(record["title"]),
            "finish_sequence": seq,
            "read": {"after": seq - 1, "limit": 1},
            "artifact_sha256": {path: artifacts[path]["sha256"] for path in sorted(artifacts)[:3]},
        })
    result["candidates"] = candidates
    return result
