# Changelog

Versions before 0.15.0 have no entries here; see the commits.

## Not released yet

Input that was accepted before and is refused now:

- A credential in a setting with a prefix, for example `DB_PASSWORD = "..."` or
  `STRIPE_API_KEY = "..."`. Only the bare names `password`, `api_key` and
  `access_token` were found.

Fixed:

- The bundled rules work when `uv` installed the tool. It makes hard links from its
  cache, and every command without `--pack` refused such files.
- A JSON file with a name defined twice and a syntax error below it gives a message
  and exit code 2. Before, it ended in a traceback and exit code 1.
- `verify-suite` reported every card in `missing_sections` for a skill that Git had
  checked out with Windows line ends, although no card was missing.
- The example calls in the client guide work with the default rules. They named
  cards and a profile of the optional catalog.
- The MCP server reads `pack.json` and `profiles.json` again for every call. Before,
  it kept the ones from its start: a card that a changed rule now requires was
  missing, and a digest was still confirmed as unchanged.

## 0.15.0

Input that was accepted before and is refused now:

- A card that starts with the front matter of a `SKILL.md`. It ended up in the
  middle of the new skill.
- A card with a byte order mark or a lone carriage return. Both are invisible in
  an editor.
- `audit` fails for a profile that `export` cannot build, for example because it
  is larger than 32 KiB. Its report has the new field `profiles_checked`.
- `verify-suite` refuses a path through a Windows junction, as it does for a
  symlink.
- A profile name that is used twice in `profiles.json`. Before, the first one was
  dropped silently.

Added:

- A description can have 1,024 characters, as in the Agent Skills specification.
  The limit was 180.
- `audit` names each relative link in a card, because it will not work in the
  built skill. This is a note, not an error.
- `skillslice --version`.
- `--pack` and `--bundled` are also accepted after the command.
- The example `examples/parcel-team` and two counts of loaded text,
  `scripts/measure_tasks.py` and `scripts/measure_public_skills.py`.

Fixed:

- An export that is killed leaves no temporary file on Linux and Windows.
- The `mkdir` command in an error message works if several directories are missing.
- Errors in the input files name the file, the line and the fix.
- `scripts/reviewer_check.py` works on macOS. It compared a path through a symlink
  with the real one and failed.
