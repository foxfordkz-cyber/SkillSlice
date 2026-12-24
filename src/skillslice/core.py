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

from .locate import (
    closest,
    line_at,
    line_of,
    nearest,
    repeated_key,
    shown,
    syntax_error,
)

SLUG = re.compile(r"[a-z0-9][a-z0-9-]{0,47}\Z")
MAX_PACK = 2048
MAX_MANIFEST = 524_288
PATTERN = re.compile(r"[^\W_]+\*?(?: [^\W_]+\*?)*\Z")
MAX_FILE = 32_768
PLAN_LIMIT = 1_000_000
HEADER = "# SkillSlice context\n\n"
MAX_DESCRIPTION = 1024  # agentskills.io/specification
# A lone carriage return hides the text before it in a terminal.
CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufeff]|\r(?!\n)")
FRONT_MATTER = re.compile(
    r"---[ \t]*\r?\n[A-Za-z][\w-]*:[^\n]*\n(?:[^\n]*\n)*?---[ \t]*(?:\r?\n|\Z)"
)
SECRET = re.compile(
    r"-----BEGIN (?:[A-Z ]+ )?PRIVATE KEY-----"
    r"|\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}"
    r"|sk-(?:proj-)?[A-Za-z0-9_-]{20,}|(?:AKIA|ASIA)[A-Z0-9]{16})\b"
    # Not \b: "_" counts as a letter there, so DB_PASSWORD would not match.
    r"|(?<![a-z0-9])(?:password|api[_-]key|access[_-]token)\s*[:=]\s*[\x22\x27][^\x22\x27\s]{8,}[\x22\x27]",
    re.IGNORECASE,
)


class PackError(ValueError):
    """A refusal. ``str()`` is for the person at the terminal.

    ``public`` is what an MCP client may see: no local path and nothing the
    model sent.
    """

    def __init__(self, message, *, public=None):
        super().__init__(message)
        self.public = message if public is None else public


def located(path, line, problem, fix, *, public):
    where = f"{shown(path)}:{line}" if line else shown(path)
    return PackError(f"{where}: {problem}. Fix: {fix}", public=public)


def quoted(value):
    """Show a value from a file without control characters or a credential."""
    text = repr(value)
    if SECRET.search(str(value)):
        return "(hidden, looks like a credential)"
    return text if len(text) <= 60 else text[:57] + "..."


class _RepeatedKey(Exception):
    pass


def _unique(pairs):
    row = dict(pairs)
    if len(row) != len(pairs):
        raise _RepeatedKey
    return row


class JsonFile:
    """A parsed JSON file that can point an error at the line of a value."""

    def __init__(self, path, *, public, missing, max_bytes=MAX_FILE):
        self.path, self.public = path, public
        if not (path.is_symlink() or path.exists()):
            raise located(path, None, "file not found", missing, public=public)
        self.text = _read(path, max_bytes=max_bytes)
        try:
            # A syntax error comes first: repeated_key() needs text that parses.
            json.loads(self.text)
            self.data = json.loads(self.text, object_pairs_hook=_unique)
        except _RepeatedKey:
            key, line, first = repeated_key(self.text) or ("?", None, "?")
            raise located(
                path,
                line,
                f"{quoted(key)} is already defined on line {first}",
                "rename or delete one of them",
                public=public,
            ) from None
        except json.JSONDecodeError as exc:
            raise located(path, *syntax_error(self.text, exc), public=public) from exc
        except (ValueError, RecursionError) as exc:
            raise located(
                path, None, "cannot parse this JSON", "simplify it", public=public
            ) from exc

    def error(self, keys, problem, fix, *, public=None):
        line = line_of(self.text, keys)
        return located(self.path, line, problem, fix, public=public or self.public)

    def check_fields(self, keys, row, allowed, required, what):
        """Refuse unknown and missing fields of the object at keys."""
        if not isinstance(row, dict):
            raise self.error(
                keys, f"{what} must be an object", f"write the fields {allowed}"
            )
        missing = [name for name in required if name not in row]
        for name in row:
            if name in allowed:
                continue
            meant = nearest(name, missing)
            fix = (
                f'rename it to "{meant}"'
                if meant
                else f"remove it; the fields are {', '.join(allowed)}"
            )
            raise self.error(
                (*keys, name), f"unknown field {quoted(name)} in {what}", fix
            )
        if missing:
            raise self.error(
                keys, f'{what} has no "{missing[0]}"', f'add "{missing[0]}"'
            )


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


def parse_aliases(value, fail):
    """Validate one list of signal words; fail(index, problem, fix) builds the error."""
    if not isinstance(value, list) or len(value) > 32:
        raise fail(None, "expected a list of at most 32 words", 'write ["fastapi"]')
    for index, item in enumerate(value):
        if not isinstance(item, str) or len(item) > 120 or not PATTERN.fullmatch(item):
            raise fail(
                index,
                f"invalid signal {quoted(item)}",
                "use words of letters and digits with single spaces between them;"
                " a word may end with *",
            )
    return tuple(value)


ID_RULE = (
    "use 1-48 lowercase letters, digits and hyphens, starting with a letter or digit"
)


def id_fix(value):
    slug = re.sub(r"[^a-z0-9]+", "-", str(value).lower()).strip("-")[:48]
    return f'{ID_RULE}, for example "{slug if valid(slug) else "api-errors"}"'


@dataclass
class Pack:
    root: Path
    manifest: dict[str, Skill]
    profiles: dict[str, tuple[str, ...]] = field(default_factory=dict)
    metadata: dict[str, ProfileMetadata] = field(default_factory=dict)

    # The parsed files, kept to name a line in later errors.
    cards: JsonFile | None = field(default=None, repr=False, compare=False)
    workflows: JsonFile | None = field(default=None, repr=False, compare=False)

    @classmethod
    def load(cls, root: Path):
        public = "Cannot load pack manifest"
        try:
            root = root.resolve(strict=True)
        except (OSError, RuntimeError) as exc:
            raise located(
                root,
                None,
                "pack directory not found",
                "pass --pack the directory that contains pack.json",
                public=public,
            ) from exc
        if not root.is_dir():
            raise located(
                root,
                None,
                "this is a file, not a pack directory",
                f"pass its directory: --pack {shown(root.parent)}",
                public=public,
            )
        source = JsonFile(
            root / "pack.json",
            public=public,
            missing="create it with a list of cards, for example"
            ' [{"id": "api-errors", "tags": ["fastapi"], "requires": []}]',
            max_bytes=MAX_MANIFEST,
        )
        rows = source.data
        if not isinstance(rows, list) or not 1 <= len(rows) <= MAX_PACK:
            raise source.error(
                (),
                f"expected a list of 1-{MAX_PACK} cards",
                'write [{"id": "api-errors", "tags": ["fastapi"], "requires": []}]',
            )
        skills = {}
        for index, row in enumerate(rows):
            fields = ("id", "tags", "requires")
            source.check_fields((index,), row, fields, fields, f"card {index + 1}")
            name = row["id"]
            if not valid(name):
                raise source.error(
                    (index, "id"), f"invalid card ID {quoted(name)}", id_fix(name)
                )
            for key in ("tags", "requires"):
                _check_ids(source, (index, key), row[key], 16)
            if name in skills:
                first = line_of(source.text, (list(skills).index(name), "id"))
                raise source.error(
                    (index, "id"),
                    f'card "{name}" is already defined on line {first}',
                    "rename or delete one of them",
                )
            skills[name] = Skill(name, tuple(row["tags"]), tuple(row["requires"]))
        pack = cls(root, skills, cards=source)
        for index, skill in enumerate(skills.values()):
            for position, other in enumerate(skill.requires):
                if other not in skills:
                    raise source.error(
                        (index, "requires", position),
                        f'card "{skill.name}" requires "{other}",'
                        " which is not in this file",
                        f"{closest(other, skills)} Otherwise add a card with that ID",
                    )
        pack.closure(tuple(skills))
        profile_path = root / "profiles.json"
        if profile_path.is_symlink() or profile_path.exists():
            pack._load_profiles(profile_path)
        return pack

    def _load_profiles(self, path):
        source = self.workflows = JsonFile(
            path,
            public="Cannot load profiles",
            missing="create it",
            max_bytes=MAX_MANIFEST,
        )
        if not isinstance(source.data, dict) or len(source.data) > 32:
            raise source.error(
                (),
                "expected an object with at most 32 named profiles",
                'write {"api-contract": {"skills": ["api-errors"]}}',
            )
        for name, entry in source.data.items():
            if not valid(name):
                raise source.error(
                    (name,), f"invalid profile ID {quoted(name)}", id_fix(name)
                )
            ids, keys = entry, (name,)
            if isinstance(entry, dict):
                source.check_fields(
                    (name,),
                    entry,
                    ("skills", "description", "signals", "context_guard"),
                    ("skills",),
                    f'profile "{name}"',
                )
                ids, keys = entry["skills"], (name, "skills")
                self.metadata[name] = _metadata(source, name, entry)
            _check_ids(source, keys, ids, 12)
            if not ids:
                raise source.error(
                    keys, f'profile "{name}" has no cards', "list at least one card ID"
                )
            for position, card in enumerate(ids):
                if card not in self.manifest:
                    raise source.error(
                        (*keys, position),
                        f'profile "{name}" names card "{card}",'
                        " which is not in pack.json",
                        closest(card, self.manifest),
                    )
            self.profiles[name] = tuple(ids)

    def resolve_profile(self, name):
        path = self.root / "profiles.json"
        if not self.profiles:
            raise located(
                path,
                None,
                "this pack has no profiles",
                "create the file with one profile, for example"
                f' {{"api-contract": {{"skills": ["{next(iter(self.manifest))}"]}}}}',
                public="Unknown profile; list available profile IDs",
            )
        if not valid(name) or name not in self.profiles:
            raise located(
                path,
                None,
                f"no profile {quoted(name)} in this pack",
                f"{closest(name, self.profiles)}"
                ' "skillslice profiles" lists them; choose another pack with'
                " --pack or --bundled",
                public="Unknown profile; list available profile IDs",
            )
        return self.profiles[name]

    def profile_error(self, name, problem, fix, *, public):
        """An error about a profile, at its line in profiles.json when known."""
        if self.workflows is None:
            return PackError(f"{problem}. Fix: {fix}", public=public)
        return self.workflows.error((name,), problem, fix, public=public)

    def _card_error(self, name, keys, problem, fix, *, public):
        if self.cards is None:
            return PackError(f"{problem}. Fix: {fix}", public=public)
        index = list(self.manifest).index(name)
        return self.cards.error((index, *keys), problem, fix, public=public)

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
                    raise self._closure_error(name, [x for x, open_ in stack if open_])
                pending.add(name)
                stack.append((name, True))
                stack.extend(
                    (dep, False) for dep in reversed(self.manifest[name].requires)
                )
        return tuple(ordered)

    def _closure_error(self, name, path):
        """path holds the cards being expanded, outermost first."""
        public = "Unknown skill or dependency cycle"
        if name not in self.manifest:
            return located(
                self.root / "pack.json",
                None,
                f"no card {quoted(name)} in this pack",
                f'{closest(name, self.manifest)} "skillslice list" shows all cards',
                public=public,
            )
        parent = path[-1]
        position = self.manifest[parent].requires.index(name)
        return self._card_error(
            parent,
            ("requires", position),
            "cards require each other in a circle: "
            + " -> ".join((*path[path.index(name) :], name)),
            f'remove "{name}" from "requires" of "{parent}",'
            " or move the shared rule to a third card",
            public=public,
        )

    def body(self, name):
        if name not in self.manifest:
            raise self._closure_error(name, [])
        path = self.root / f"{name}.md"
        if not (path.is_symlink() or path.exists()):
            raise self._card_error(
                name,
                ("id",),
                f'card "{name}" has no file {name}.md',
                f"create {shown(path)} or remove the card",
                public="Unreadable or non-UTF-8 pack file",
            )
        content = _read(path)
        if content.startswith("\ufeff"):
            raise located(
                path,
                1,
                "the file starts with a byte order mark",
                "save it as UTF-8 without BOM",
                public=f"Control characters in skill: {name}",
            )
        found = FRONT_MATTER.match(content)
        if found:
            last = found.group().rstrip().count("\n") + 1
            raise located(
                path,
                1,
                "the card has front matter of its own, but the skill already gets one",
                f"delete lines 1-{last} and put the description into profiles.json",
                public=f"Front matter in skill: {name}",
            )
        if not content.strip():
            raise located(
                path,
                1,
                "the card is empty",
                "write the rule, or remove the card from pack.json",
                public=f"Empty skill: {name}",
            )
        found = SECRET.search(content)
        if found:
            raise located(
                path,
                line_at(content, found.start()),
                "Possible credential in this line",
                "remove it from the card, and revoke it if it is real",
                public=f"Possible credential in skill: {name}",
            )
        found = CONTROL.search(content)
        if found:
            raise located(
                path,
                line_at(content, found.start()),
                f"control character {found.group()!r} in this line",
                "delete it",
                public=f"Control characters in skill: {name}",
            )
        return content


def _check_ids(source, keys, value, limit):
    """Require a list of unique IDs at keys."""
    label = f'"{keys[-1]}"'
    if not isinstance(value, list):
        raise source.error(
            keys, f"{label} must be a list", 'write a list, for example ["fastapi"]'
        )
    if len(value) > limit:
        raise source.error(
            keys, f"{label} has {len(value)} items, the limit is {limit}", "split it"
        )
    for position, item in enumerate(value):
        if not valid(item):
            raise source.error(
                (*keys, position), f"invalid ID {quoted(item)}", id_fix(item)
            )
        if item in value[:position]:
            raise source.error(
                (*keys, position), f'"{item}" is listed twice', "delete one of them"
            )


def _metadata(source, name, entry):
    description = entry.get("description", "")
    keys = (name, "description")
    if not isinstance(description, str) or len(description) > MAX_DESCRIPTION:
        raise source.error(
            keys,
            f"expected a description of at most {MAX_DESCRIPTION} characters",
            "shorten it",
        )
    if not all(ch.isprintable() for ch in description):
        raise source.error(
            keys, "the description has a line break or control character", "delete it"
        )
    if SECRET.search(description):
        raise source.error(
            keys,
            "Possible credential in the description",
            "remove it, and revoke it if it is real",
        )

    def aliases(value, *keys):
        def fail(index, problem, fix):
            where = keys if index is None else (*keys, index)
            return source.error((name, *where), problem, fix)

        return parse_aliases(value, fail)

    groups = entry.get("signals", [])
    if (
        not isinstance(groups, list)
        or len(groups) not in {0, 2}
        or any(group == [] for group in groups)
    ):
        raise source.error(
            (name, "signals"),
            '"signals" must be two non-empty lists of words, or []',
            'write [["fastapi", "http"], ["errors", "contract"]]',
        )
    return ProfileMetadata(
        description,
        tuple(aliases(group, "signals", i) for i, group in enumerate(groups)),
        aliases(entry.get("context_guard", []), "context_guard"),
    )


def valid(value):
    return isinstance(value, str) and bool(SLUG.fullmatch(value))


def _read(path, *, max_bytes=MAX_FILE):
    data = read_bytes(path, max_bytes=max_bytes)
    if len(data) > max_bytes:
        raise located(
            path,
            None,
            f"the file is larger than {max_bytes} bytes",
            "split it into smaller files",
            public=f"Pack file exceeds {max_bytes} bytes",
        )
    try:
        return data.decode("utf-8", errors="strict")
    except UnicodeError as exc:
        utf16 = data.startswith((b"\xff\xfe", b"\xfe\xff"))
        raise located(
            path,
            1 if utf16 else data.count(b"\n", 0, exc.start) + 1,
            f"the file is {'UTF-16' if utf16 else 'not valid UTF-8 here'}",
            "save it as UTF-8 in your editor",
            public=UNREADABLE,
        ) from exc


UNREADABLE = "Unreadable or non-UTF-8 pack file"


# uv installs by hard links from its cache, so the bundled cards can have several
# links. They are as trusted as the code beside them.
INSTALLED = Path(__file__).resolve().parent


def read_bytes(path, *, max_bytes=MAX_FILE):
    """Read at most max_bytes + 1 bytes of a regular, single-link, non-symlink file."""
    if path.is_symlink():
        raise located(
            path,
            None,
            "symlinks are not allowed",
            "replace it with a regular file",
            public="Symlink files are not allowed",
        )
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0)
    flags |= getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        fd = os.open(path, flags)
        with os.fdopen(fd, "rb") as handle:
            info = os.fstat(handle.fileno())
            linked = info.st_nlink != 1 and INSTALLED not in path.parents
            if not stat.S_ISREG(info.st_mode) or linked:
                raise located(
                    path,
                    None,
                    "this is not a regular file with a single hard link",
                    "replace it with a plain copy of the file",
                    public="Only regular, single-link pack files are allowed",
                )
            return handle.read(max_bytes + 1)
    except OSError as exc:
        raise located(
            path,
            None,
            f"cannot read this file ({exc.strerror or type(exc).__name__})",
            "check that it is a file and that you may read it",
            public=UNREADABLE,
        ) from exc


def is_link(path: Path) -> bool:
    """Also true for a Windows junction, which is_symlink() does not report."""
    try:
        info = os.lstat(path)
    except OSError:
        return False
    junction = getattr(stat, "IO_REPARSE_TAG_MOUNT_POINT", None)
    return stat.S_ISLNK(info.st_mode) or (
        getattr(info, "st_reparse_tag", None) == junction is not None
    )


def _open_hidden(path: Path):
    """Open a file next to path that disappears if this process is killed.

    Returns its descriptor and its path. The path is None on Linux, where the
    file has no name until it is published. macOS has no such file, so only
    there a killed process can leave the hidden file.
    """
    if hasattr(os, "O_TMPFILE"):
        try:
            return os.open(path.parent, os.O_WRONLY | os.O_TMPFILE, 0o666), None
        except OSError:
            pass  # Not every filesystem can do this.
    temp = path.with_name(f".{path.name}.{secrets.token_hex(8)}.tmp")
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    # O_TEMPORARY: Windows deletes this name when the descriptor is closed.
    flags |= getattr(os, "O_BINARY", 0) | getattr(os, "O_TEMPORARY", 0)
    return os.open(temp, flags, 0o666), temp


def _publish(fd: int, temp: Path | None, path: Path):
    if temp is not None:
        os.link(temp, path)
        return
    # With src_dir_fd Python follows the link in /proc to the unnamed file.
    folder = os.open("/proc/self/fd", os.O_RDONLY)
    try:
        os.link(str(fd), path, src_dir_fd=folder)
    finally:
        os.close(folder)


def write_new_file(path: Path, data: bytes):
    """Publish all of data at a new path, or leave nothing there.

    Bytes go to a hidden file first; a hard link then publishes the complete
    file and fails if the path already exists. Raises FileExistsError or
    OSError; any temporary file is removed.
    """
    if path.is_symlink() or path.exists():
        raise FileExistsError(str(path))
    fd, temp = _open_hidden(path)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
            try:
                _publish(handle.fileno(), temp, path)
                return
            except FileExistsError:
                raise
            except OSError:
                pass
        # Filesystems without hard links: exclusive create, removed on failure.
        _write_exclusive(path, data)
    finally:
        if temp is not None:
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


def check_budget(budget):
    if type(budget) is not int or not 1 <= budget <= PLAN_LIMIT:
        raise PackError(
            f"the budget {quoted(budget)} is out of range. Fix: pass a whole number"
            f" from 1 to {PLAN_LIMIT}",
            public=f"Budget must be between 1 and {PLAN_LIMIT}",
        )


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
    check_budget(budget)
    for tag in tags:
        if not valid(tag):
            raise PackError(
                f"invalid tag {quoted(tag)}. Fix: {id_fix(tag)}", public="Invalid tag"
            )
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
        raise PackError(
            f"the selected cards and the cards they require need a budget"
            f" of {spent}, the budget is {budget}. Fix: raise --budget to at least {spent}"
            " or select fewer cards",
            public="Explicit skills and dependencies exceed budget",
        )
    candidates = sorted(
        (-len(tags.intersection(s.tags)), s.name)
        for s in pack.manifest.values()
        if tags.intersection(s.tags)
    )
    if not selected and not candidates:
        known = {tag for skill in pack.manifest.values() for tag in skill.tags}
        hints = "; ".join(
            f"{quoted(tag)}: {closest(tag, known)}" for tag in sorted(tags)
        )
        raise located(
            pack.root / "pack.json",
            None,
            "no card has the requested tags",
            hints or "pass a tag, a card or a profile",
            public="No skills match the supplied tags",
        )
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
