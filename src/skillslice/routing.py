"""Conservative offline profile suggestions, never automatic loading."""

import re
import unicodedata
from dataclasses import dataclass

from .core import PackError

WORD = re.compile(r"[^\W_]+")
CLAUSE = re.compile(r"[.!?;:\n,]+")
EXCLUSION = re.compile(
    r"^\s*(?:ignore|skip|do\s+not|don['’]t|we\s+(?:are|will)\s+not|не)\b", re.IGNORECASE
)


def words(text):
    return WORD.findall(unicodedata.normalize("NFKC", text).casefold())


def matches(tokens, pattern):
    parts = pattern.split()
    for first in range(len(tokens) - len(parts) + 1):
        if all(
            token.startswith(piece[:-1]) if piece.endswith("*") else token == piece
            for token, piece in zip(
                tokens[first : first + len(parts)], parts, strict=True
            )
        ):
            return True
    return False


def signals(query, pack, *, exclude_negated=False):
    if not isinstance(query, str) or not query.strip() or len(query) > 512:
        raise PackError("Use a nonempty query of at most 512 characters")
    if exclude_negated:
        query = " ".join(
            clause for clause in CLAUSE.split(query) if not EXCLUSION.match(clause)
        )
    tokens = words(query)
    return {
        name: sum(
            any(matches(tokens, alias.casefold()) for alias in alternatives)
            for alternatives in meta.signals
        )
        for name, meta in pack.metadata.items()
        if meta.signals
    }


@dataclass(frozen=True)
class Route:
    profile: str | None
    status: str
    alternatives: tuple[str, ...] = ()


def assess(query, pack, *, apply_context_guard=True) -> Route:
    votes = signals(query, pack, exclude_negated=True)
    qualifying = tuple(sorted(name for name, score in votes.items() if score >= 2))
    if len(qualifying) > 1:
        return Route(None, "ambiguous", qualifying[:3])
    if qualifying:
        name = qualifying[0]
        context = pack.metadata[name].required_context
        if apply_context_guard and context:
            clauses = (
                clause for clause in CLAUSE.split(query) if not EXCLUSION.match(clause)
            )
            tokens = words(" ".join(clauses))
            if not any(matches(tokens, cue.casefold()) for cue in context):
                return Route(None, "weak")
        return Route(name, "suggested")
    status = "weak" if any(votes.values()) else "no_match"
    return Route(None, status)


def suggest(query, pack):
    return assess(query, pack).profile
