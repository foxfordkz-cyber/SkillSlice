"""Point an error at a file and a line.

json.loads forgets where a value was, so the text is walked a second time, and
only after something went wrong. Nothing here runs for a valid pack.
"""

import json
from difflib import get_close_matches
from pathlib import Path

# The deepest path an error names: profile, "signals", group, alias.
MAX_DEPTH = 4
DECODER = json.JSONDecoder()


def _skip(text, pos):
    while text[pos : pos + 1] in {" ", "\t", "\n", "\r"}:
        pos += 1
    return pos


def _walk(text, pos, path, found):
    """Record the offset of every value below path; return the offset after it."""
    if text[pos] not in "[{" or len(path) == MAX_DEPTH:
        return DECODER.raw_decode(text, pos)[1]
    is_object = text[pos] == "{"
    pos = _skip(text, pos + 1)
    index = 0
    while text[pos] not in "]}":
        start, step = pos, index
        if is_object:
            step, pos = DECODER.raw_decode(text, pos)
            pos = _skip(text, _skip(text, pos) + 1)
        found.append(((*path, step), start))
        pos = _skip(text, _walk(text, pos, (*path, step), found))
        if text[pos] == ",":
            pos = _skip(text, pos + 1)
        index += 1
    return pos + 1


def offsets(text):
    """List (path, offset) for text that json.loads has already accepted.

    An object member is found at its key, a list item at its first character.
    """
    found = [((), _skip(text, 0))]
    _walk(text, found[0][1], (), found)
    return found


def line_at(text, offset):
    return text.count("\n", 0, offset) + 1


def line_of(text, path):
    """1-based line of path, or of its nearest parent when path is absent."""
    known = dict(offsets(text))
    path = tuple(path)
    while path not in known:
        path = path[:-1]
    return line_at(text, known[path])


def repeated_key(text):
    """Return (key, line, first line) of a repeated object key, or None.

    json.loads keeps the last one silently, which would drop a whole profile.
    """
    seen = {}
    for path, offset in offsets(text):
        if path in seen:
            return path[-1], line_at(text, offset), line_at(text, seen[path])
        seen[path] = offset
    return None


def syntax_error(text, exc):
    """Turn a JSONDecodeError into (line, problem, fix)."""
    if not text.strip():
        return 1, "the file is empty", "write the JSON or restore the file"
    if text.startswith("\ufeff"):
        return (
            1,
            "the file starts with a byte order mark",
            "save it as UTF-8 without BOM",
        )
    at = _skip(text, exc.pos)
    before = len(text[: exc.pos].rstrip()) - 1
    # Python 3.13 points at the comma itself, older versions at the bracket.
    if text[at : at + 1] == "," and text[_skip(text, at + 1) :][:1] in {"]", "}"}:
        before, at = at, _skip(text, at + 1)
    if text[at : at + 1] in {"]", "}"} and before >= 0 and text[before] == ",":
        return (
            line_at(text, before),
            f"comma after the last item, before '{text[at]}'",
            "delete that comma",
        )
    if "',' delimiter" in exc.msg and before >= 0:
        return (
            line_at(text, before),
            "a comma is missing after this line's last value",
            "add the comma",
        )
    column = exc.pos - text.rfind("\n", 0, exc.pos)
    return (
        line_at(text, exc.pos),
        f"invalid JSON at column {column}: {exc.msg}",
        "correct the JSON there",
    )


def shown(path):
    """The path as the reader would type it: relative when it is below here."""
    try:
        return str(Path(path).relative_to(Path.cwd().resolve()))
    except (OSError, ValueError):
        return str(path)


def nearest(word, known):
    """The known name that was probably meant, or None."""
    return next(iter(get_close_matches(str(word), sorted(known), n=1)), None)


def closest(word, known):
    """Say which known name was probably meant, or list a few of them."""
    match = nearest(word, known)
    if match:
        return f'did you mean "{match}"?'
    known = sorted(known)
    listed = ", ".join(known[:8]) + (", ..." if len(known) > 8 else "")
    return f"use one of: {listed}." if known else "there are none yet."
