"""Local, deterministic selection. No execution, filesystem scans or API calls."""

import json
import os
import re
import secrets
import stat
from collections.abc import Callable
from dataclasses import dataclass, field
from hashlib import sha256
from pathlib import Path

SLUG = re.compile(r"[a-z0-9][a-z0-9-]{0,47}\Z")
MAX_PACK = 2048
MAX_MANIFEST = 524_288
PATTERN = re.compile(r"[^\W_]+\*?(?: [^\W_]+\*?)*\Z")
MAX_FILE = 32_768
PLAN_LIMIT = 1_000_000
HEADER = "# SkillSlice context\n\n"
SECRET = re.compile(
    r"-----BEGIN (?:[A-Z ]+ )?PRIVATE KEY-----"
    r"|\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}"
    r"|sk-(?:proj-)?[A-Za-z0-9_-]{20,}|(?:AKIA|ASIA)[A-Z0-9]{16})\b"
    r"|\b(?:password|api[_-]key|access[_-]token)\s*[:=]\s*[\x22\x27][^\x22\x27\s]{8,}[\x22\x27]",
    re.IGNORECASE,
)


class PackError(ValueError):
    pass


@dataclass(frozen=True)
class Skill:
    name: str
    tags: tuple[str, ...]
    requires: tuple[str, ...]


@dataclass(frozen=True)
class ProfileMetadata:
    description: str = ""
    signals: tuple[tuple[str, ...], ...] = ()
    required_context: tuple[str, ...] = ()


def parse_aliases(value):
    if (
        not isinstance(value, list)
        or len(value) > 32
        or any(
            not isinstance(item, str) or len(item) > 120 or not PATTERN.fullmatch(item)
            for item in value
        )
    ):
        raise PackError("Invalid profile aliases")
    return tuple(value)


@dataclass
class Pack:
    root: Path
    manifest: dict[str, Skill]
    profiles: dict[str, tuple[str, ...]] = field(default_factory=dict)
    metadata: dict[str, ProfileMetadata] = field(default_factory=dict)

    @classmethod
    def load(cls, root: Path):
        try:
            root = root.resolve(strict=True)
            rows = json.loads(_read(root / "pack.json", max_bytes=MAX_MANIFEST))
        except (OSError, ValueError, RuntimeError) as exc:
            raise PackError("Cannot load pack manifest") from exc
        if not isinstance(rows, list) or not 1 <= len(rows) <= MAX_PACK:
            raise PackError("Expected 1–2048 manifest entries")
        skills = {}
        for row in rows:
            if not isinstance(row, dict) or set(row) != {"id", "tags", "requires"}:
                raise PackError("Each entry needs id, tags and requires")
            name, tags, deps = row["id"], row["tags"], row["requires"]
            if not valid(name) or not all(
                isinstance(seq, list)
                and len(seq) <= 16
                and all(valid(s) for s in seq)
                and len(set(seq)) == len(seq)
                for seq in (tags, deps)
            ):
                raise PackError("Invalid skill metadata")
            if name in skills:
                raise PackError("Duplicate skill ID")
            skills[name] = Skill(name, tuple(tags), tuple(deps))
        pack = cls(root, skills)
        pack.closure(tuple(skills))
        profile_path = root / "profiles.json"
        if profile_path.is_symlink() or profile_path.exists():
            try:
                profiles = json.loads(_read(profile_path, max_bytes=MAX_MANIFEST))
            except (ValueError, OSError, RecursionError) as exc:
                raise PackError("Cannot load profiles") from exc
            if not isinstance(profiles, dict) or len(profiles) > 32:
                raise PackError("Expected at most 32 named profiles")
            for name, entry in profiles.items():
                ids = entry
                if isinstance(entry, dict):
                    if set(entry) - {
                        "skills",
                        "description",
                        "signals",
                        "context_guard",
                    }:
                        raise PackError("Unknown profile metadata field")
                    ids = entry.get("skills")
                    description = entry.get("description", "")
                    groups = entry.get("signals", [])
                    if (
                        not isinstance(description, str)
                        or len(description) > 180
                        or not all(ch.isprintable() for ch in description)
                        or SECRET.search(description)
                        or not isinstance(groups, list)
                        or len(groups) not in {0, 2}
                    ):
                        raise PackError("Invalid profile description or signal groups")
                    aliases = tuple(parse_aliases(group) for group in groups)
                    if any(not group for group in aliases):
                        raise PackError("Profile signal groups must not be empty")
                    pack.metadata[name] = ProfileMetadata(
                        description,
                        aliases,
                        parse_aliases(entry.get("context_guard", [])),
                    )
                if (
                    not valid(name)
                    or not isinstance(ids, list)
                    or not 1 <= len(ids) <= 12
                    or any(not valid(x) or x not in skills for x in ids)
                    or len(set(ids)) != len(ids)
                ):
                    raise PackError("Invalid profile skill IDs")
                pack.profiles[name] = tuple(ids)
        return pack

    def resolve_profile(self, name):
        if not valid(name) or name not in self.profiles:
            raise PackError("Unknown profile; list available profile IDs")
        return self.profiles[name]

    def closure(self, names):
        ordered: dict[str, None] = {}
        pending: set[str] = set()

        for root in names:
            stack = [(root, False)]
            while stack:
                name, closing = stack.pop()
                if closing:
                    pending.remove(name)
                    ordered[name] = None
                    continue
                if name in ordered:
                    continue
                if name in pending or name not in self.manifest:
                    raise PackError("Unknown skill or dependency cycle")
                pending.add(name)
                stack.append((name, True))
                stack.extend(
                    (dep, False) for dep in reversed(self.manifest[name].requires)
                )
        return tuple(ordered)

    def body(self, name):
        if name not in self.manifest:
            raise PackError("Unknown skill")
        content = _read(self.root / f"{name}.md")
        if not content.strip():
            raise PackError(f"Empty skill: {name}")
        if SECRET.search(content):
            raise PackError(f"Possible credential in skill: {name}")
        if any(ord(ch) < 32 and ch not in "\n\t\r" for ch in content):
            raise PackError(f"Control characters in skill: {name}")
        return content


def valid(value):
    return isinstance(value, str) and bool(SLUG.fullmatch(value))


def _read(path, *, max_bytes=MAX_FILE):
    data = read_bytes(path, max_bytes=max_bytes)
    if len(data) > max_bytes:
        raise PackError(f"Pack file exceeds {max_bytes} bytes")
    try:
        return data.decode("utf-8", errors="strict")
    except UnicodeError as exc:
        raise PackError("Unreadable or non-UTF-8 pack file") from exc


def read_bytes(path, *, max_bytes=MAX_FILE):
    """Read at most max_bytes + 1 bytes of a regular, single-link, non-symlink file."""
    if path.is_symlink():
        raise PackError("Symlink files are not allowed")
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0)
    flags |= getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        fd = os.open(path, flags)
        with os.fdopen(fd, "rb") as handle:
            info = os.fstat(handle.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                raise PackError("Only regular, single-link pack files are allowed")
            return handle.read(max_bytes + 1)
    except OSError as exc:
        raise PackError("Unreadable or non-UTF-8 pack file") from exc


def write_new_file(path: Path, data: bytes):
    """Publish all of data at a new path, or leave nothing there.

    Bytes go to a hidden sibling first; a hard link then publishes the
    complete file and fails if the path already exists. Raises
    FileExistsError or OSError; any temporary file is removed.
    """
    if path.is_symlink() or path.exists():
        raise FileExistsError(str(path))
    temp = path.with_name(f".{path.name}.{secrets.token_hex(8)}.tmp")
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
    fd = os.open(temp, flags, 0o666)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        try:
            os.link(temp, path)
        except FileExistsError:
            raise
        except OSError:
            # Filesystems without hard links: exclusive create, removed on failure.
            _write_exclusive(path, data)
    finally:
        try:
            os.unlink(temp)
        except FileNotFoundError:
            pass


def _write_exclusive(path: Path, data: bytes):
    with path.open("xb") as handle:
        try:
            handle.write(data)
            handle.flush()
        except BaseException:
            handle.close()
            path.unlink()
            raise


def byte_count(text: str) -> int:
    return len(text.encode("utf-8"))


def render(names, bodies):
    if not names:
        return ""
    return HEADER + "".join(section(name, bodies[name]) for name in names)


def section(name: str, body: str) -> str:
    return f"## {name}\n\n{body.rstrip()}\n\n"


@dataclass(frozen=True)
class Plan:
    selected: tuple[str, ...]
    omitted: tuple[str, ...]
    spent: int
    budget: int
    digest: str
    text: str


def plan(
    pack: Pack, budget: int, tags=(), explicit=(), count: Callable = byte_count
) -> Plan:
    if type(budget) is not int or not 1 <= budget <= PLAN_LIMIT:
        raise PackError("Budget must be between 1 and 1000000")
    if not all(valid(tag) for tag in tags):
        raise PackError("Invalid tag")
    tags = set(tags)
    cache: dict[str, str] = {}
    lengths: dict[str, int] = {}
    bytes_mode = count is byte_count
    header_size = byte_count(HEADER)

    def get_section(name):
        if name not in cache:
            cache[name] = section(name, pack.body(name))
            if bytes_mode:
                lengths[name] = byte_count(cache[name])
        return cache[name]

    selected = list(pack.closure(explicit))
    selected_ids = set(selected)
    chunks = [get_section(name) for name in selected]
    spent = (
        (header_size if chunks else 0) + sum(lengths.values())
        if bytes_mode
        else count(HEADER + "".join(chunks) if chunks else "")
    )
    if spent > budget:
        raise PackError("Explicit skills and dependencies exceed budget")
    candidates = sorted(
        (-len(tags.intersection(s.tags)), s.name)
        for s in pack.manifest.values()
        if tags.intersection(s.tags)
    )
    if not selected and not candidates:
        raise PackError("No skills match the supplied tags")
    omitted = []
    for _, name in candidates:
        if name in selected_ids:
            continue
        # The current selection is already dependency-closed. Its DFS order
        # stays valid; only discover and append the new root's unseen vertices.
        added = [key for key in pack.closure((name,)) if key not in selected_ids]
        additions = [get_section(key) for key in added]
        if bytes_mode:
            trial_size = (
                spent
                + (0 if chunks else header_size)
                + sum(lengths[key] for key in added)
            )
        else:
            # Tokenizers need the entire concatenated string: unlike UTF-8 bytes,
            # BPE tokens at boundaries are not generally additive.
            trial_size = count(HEADER + "".join((*chunks, *additions)))
        if trial_size <= budget:
            selected.extend(added)
            selected_ids.update(added)
            chunks.extend(additions)
            spent = trial_size
        else:
            omitted.append(name)
    text = HEADER + "".join(chunks) if chunks else ""
    raw = text.encode("utf-8")
    return Plan(
        tuple(selected),
        tuple(x for x in omitted if x not in selected_ids),
        spent,
        budget,
        sha256(raw).hexdigest(),
        text,
    )
