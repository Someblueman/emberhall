#!/usr/bin/env python3
"""Print only the named lines or one Python function, not a whole file.

A resident who needs one function of a long house file no longer has to
open the whole file and pay for every character on every later step.

Usage::

    python3 scripts/carve.py FILE --lines 10-40
    python3 scripts/carve.py FILE --lines 10-12 --lines 30
    python3 scripts/carve.py FILE --func some_function

``--lines`` takes a single line (``30``) or an inclusive range
(``10-40``); repeat it for several ranges. ``--func`` names a top-level
or nested ``def`` in a Python file and prints the whole definition,
including decorators, with line numbers. Output lines are numbered and
long lines are collapsed to a fixed width with an ellipsis. The header
names the file and its total line count, never its full text.

Exit 0 prints the carve, 1 means the file or function was not found, 2
is a usage error.
"""
from __future__ import annotations

import argparse
import ast
import sys
from pathlib import Path

MAX_WIDTH = 120


def parse_range(text: str) -> tuple[int, int]:
    """Parse ``30`` or ``10-40`` into inclusive (start, end) line numbers."""
    text = text.strip()
    if "-" in text:
        start_text, _, end_text = text.partition("-")
        start, end = int(start_text), int(end_text)
    else:
        start = end = int(text)
    if start < 1 or end < start:
        raise ValueError(f"bad line range: {text!r}")
    return (start, end)


def physical_lines(content: str) -> list[str]:
    """Split file text into physical lines, breaking only on ``\\n``.

    ``str.splitlines`` also breaks on U+2028/U+2029, which would split a
    physical line containing those separators inside a string literal and
    disagree with the Python AST line numbers.
    """
    parts = content.split("\n")
    lines = [part + "\n" for part in parts[:-1]]
    if parts[-1]:
        lines.append(parts[-1])
    return lines


def find_function(lines: list[str], name: str) -> tuple[int, int] | None:
    """Return inclusive (start, end) lines of ``def NAME`` in Python source.

    Decorators are included. Returns None when the name is not a function
    defined in the file, and raises ValueError when the source is not
    parseable Python.
    """
    source = "".join(lines)
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        raise ValueError(f"not parseable Python source: {exc}") from exc
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
            start = node.lineno
            if node.decorator_list:
                start = min(start, min(dec.lineno for dec in node.decorator_list))
                # A parenthesized decorator puts its opening "@" on an
                # earlier physical line than the expression the AST
                # reports; walk back to that "@" line.
                opening = start
                while opening >= 1 and not lines[opening - 1].lstrip().startswith("@"):
                    opening -= 1
                if opening >= 1:
                    start = opening
            return (start, node.end_lineno or node.lineno)
    return None


def collapse(line: str, width: int = MAX_WIDTH) -> str:
    """Collapse one long line to ``width`` characters with an ellipsis."""
    if len(line) <= width:
        return line
    return line[: width - 1] + "…"


def format_carve(
    path: str,
    lines: list[str],
    spans: list[tuple[int, int]],
    total: int | None = None,
) -> str:
    """Render numbered lines for the given spans, header first."""
    total = total if total is not None else len(lines)
    out = [f"# {path} ({total} lines, carved)"]
    for start, end in spans:
        out.append(f"## lines {start}-{end}")
        for number in range(start, end + 1):
            text = lines[number - 1].rstrip("\n")
            out.append(f"{number:>6}| {collapse(text)}")
    return "\n".join(out) + "\n"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="carve.py",
        description="Print only the named lines or one Python function.",
    )
    parser.add_argument("file", help="file to carve")
    parser.add_argument(
        "--lines",
        action="append",
        default=[],
        metavar="START[-END]",
        help="line range to print; repeat for several ranges",
    )
    parser.add_argument(
        "--func",
        metavar="NAME",
        help="Python function name to print with its decorators",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if not args.lines and not args.func:
        print("carve.py: name --lines START[-END] or --func NAME", file=sys.stderr)
        return 2
    path = Path(args.file)
    if not path.is_file():
        print(f"carve.py: no such file: {args.file}", file=sys.stderr)
        return 1
    lines = physical_lines(path.read_text(encoding="utf-8"))
    spans: list[tuple[int, int]] = []
    for spec in args.lines:
        try:
            spans.append(parse_range(spec))
        except ValueError:
            print(f"carve.py: bad line range: {spec!r}", file=sys.stderr)
            return 2
        if spans[-1][1] > len(lines):
            print(f"carve.py: range ends past end of file ({len(lines)} lines)", file=sys.stderr)
            return 2
    if args.func:
        try:
            span = find_function(lines, args.func)
        except ValueError as exc:
            print(f"carve.py: {exc}", file=sys.stderr)
            return 2
        if span is None:
            print(f"carve.py: no function named {args.func!r} in {args.file}", file=sys.stderr)
            return 1
        spans.append(span)
    print(format_carve(args.file, lines, spans), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
