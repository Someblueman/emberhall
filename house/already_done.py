"""Rank possible overlaps with finished tasks from verified state or saved pages."""
from __future__ import annotations

from collections.abc import Iterable
from heapq import nlargest
from itertools import pairwise
import re


MATCH_FLOOR = 3
MAX_CANDIDATES = 3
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
    if len(description) > 300 or not (query := words(description)):
        raise ValueError("status --finished-task needs specific words in at most 300 characters")
    tokens = WORD.findall(description.lower())
    phrase = tuple(tokens) if len(tokens) == len(query) == 2 else ()
    records = (dict(task, task=name, finish_seq=task["finished_at"])
               for name, task in state["tasks"].items()
               if task["status"] == "done" and task["artifacts"])
    candidates = []
    for record in best_matches(records, query, phrase=phrase):
        seq = record["finish_seq"]
        artifacts = record["artifacts"]
        candidates.append({
            "task": record["task"],
            "title": label(record["title"]),
            "finish_sequence": seq,
            "read": {"after": seq - 1, "limit": 1},
            "artifact_sha256": {path: artifacts[path]["sha256"] for path in sorted(artifacts)[:3]},
        })
    return {
        "source": {"journal_head": head, "sequence": state["sequence"]},
        "candidates": candidates,
        "note": ("Possible overlaps among verified finishes with preserved artifacts. "
                 "An empty list is inconclusive. Open the finish and check source acceptance before acting."),
    }
