"""Small, dependency-free reader for KiCad s-expression files.

KiCad writes UTF-8 text with atoms, quoted strings and nested lists.  The
reader returns nested Python lists; the head of each list is the node tag.
"""

from __future__ import annotations

from typing import Any, Iterable

__all__ = [
    "ParseError",
    "parse",
    "parse_file",
    "tag",
    "child",
    "child_all",
    "find",
    "find_all",
    "has",
    "value",
    "values",
    "floats",
    "flag",
    "justify",
]


class ParseError(ValueError):
    pass


_ESCAPES = {
    "n": "\n",
    "r": "\r",
    "t": "\t",
    "\\": "\\",
    '"': '"',
}


def parse(text: str) -> list:
    """Parse one top-level s-expression."""
    text = text.lstrip("\ufeff")
    pos = 0
    size = len(text)

    def string() -> str:
        nonlocal pos
        pos += 1  # opening quote
        out: list[str] = []
        while pos < size:
            ch = text[pos]
            if ch == '"':
                pos += 1
                return "".join(out)
            if ch == "\\" and pos + 1 < size:
                nxt = text[pos + 1]
                out.append(_ESCAPES.get(nxt, nxt))
                pos += 2
                continue
            out.append(ch)
            pos += 1
        raise ParseError(f"unterminated string at offset {pos}")

    def atom() -> str:
        nonlocal pos
        start = pos
        while pos < size and text[pos] not in ' \t\r\n()"':
            pos += 1
        if start == pos:
            raise ParseError(f"empty atom at offset {pos}")
        return text[start:pos]

    def expr() -> list:
        nonlocal pos
        while pos < size and text[pos] in " \t\r\n":
            pos += 1
        if pos >= size or text[pos] != "(":
            raise ParseError(f"expected '(' at offset {pos}")
        pos += 1
        node: list = []
        while True:
            while pos < size and text[pos] in " \t\r\n":
                pos += 1
            if pos >= size:
                raise ParseError("unterminated list")
            ch = text[pos]
            if ch == ")":
                pos += 1
                return node
            if ch == "(":
                node.append(expr())
            elif ch == '"':
                node.append(string())
            else:
                node.append(atom())

    root = expr()
    while pos < size and text[pos] in " \t\r\n":
        pos += 1
    if pos != size:
        raise ParseError(f"trailing data at offset {pos}")
    return root


def parse_file(path) -> list:
    with open(path, "r", encoding="utf-8-sig") as handle:
        return parse(handle.read())


def tag(node: Any) -> str | None:
    return node[0] if isinstance(node, list) and node and isinstance(node[0], str) else None


def child(node: Any, name: str) -> Any | None:
    for entry in node[1:] if isinstance(node, list) else ():
        if isinstance(entry, list) and entry and entry[0] == name:
            return entry
    return None


def child_all(node: Any, name: str) -> list:
    return [
        entry
        for entry in (node[1:] if isinstance(node, list) else ())
        if isinstance(entry, list) and entry and entry[0] == name
    ]


def find(node: Any, name: str) -> Any | None:
    """Breadth-first search for the first node with the given tag."""
    queue = [node]
    while queue:
        current = queue.pop(0)
        if isinstance(current, list):
            if current and current[0] == name:
                return current
            queue.extend(entry for entry in current[1:] if isinstance(entry, list))
    return None


def find_all(node: Any, name: str) -> list:
    found = []
    for entry in node[1:] if isinstance(node, list) else ():
        if isinstance(entry, list):
            if entry and entry[0] == name:
                found.append(entry)
            else:
                found.extend(find_all(entry, name))
    return found


def has(node: Any, name: str) -> bool:
    return child(node, name) is not None


def value(node: Any, name: str, default: Any = None) -> Any:
    entry = child(node, name)
    if entry is None or len(entry) < 2:
        return default
    return entry[1]


def values(node: Any, name: str) -> list:
    entry = child(node, name)
    return list(entry[1:]) if entry is not None else []


def floats(node: Any, name: str) -> tuple[float, ...]:
    out = []
    for value in values(node, name):
        try:
            out.append(float(value))
        except (TypeError, ValueError):
            break
    return tuple(out)


def flag(node: Any, name: str) -> bool:
    """Read KiCad 10 ``(tag yes/no)`` and older ``(tag)`` booleans."""
    entry = child(node, name)
    if entry is None:
        return False
    if len(entry) == 1:
        return True
    return str(entry[1]) not in ("no", "false", "0")


def justify(node: Any) -> tuple[str, str]:
    """Return (horizontal, vertical) justification from an effects node."""
    entry = child(node, "justify")
    horizontal, vertical = "center", "center"
    if entry:
        for item in entry[1:]:
            if item in ("left", "right"):
                horizontal = item
            elif item in ("top", "bottom"):
                vertical = item
    return horizontal, vertical


def iter_nodes(node: Any, name: str) -> Iterable[list]:
    yield from find_all(node, name)
