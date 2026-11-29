# Working on second-brain-setup

Rules for any AI session that changes this repo. (`CLAUDE.md` imports this file.)

Start by reading [docs/DESIGN.md](docs/DESIGN.md): the goal, the requirements and why things are built the way they are.

## Ground rules

- **English only** in every file: names, text, comments, examples. The user may write to you in Turkish. Answer in the conversation language, but write the repo in English.
- **Don't run the installer against the real home folder**, and don't run anything the user hasn't asked for. The user runs `setup.sh`, `install.py` and the tests themselves. Static checks are fine: `python3 -m py_compile ...`, `bash -n setup.sh`.
- **Tests use a temporary HOME only.** Keep the real-home guard in `tests/test_install.py`.
- **Keep the split:** behavior goes in `core/` (generic), tool details go in `adapters/<tool>.py`, and bookkeeping goes in `runtime/brain.py`.
- **Keep ownership intact:** anything the installer writes is a managed file, a marker block or a merged settings entry, so update and uninstall keep working.
- **Python standard library only**, Python 3.9+.

## When you change a feature, update all of these in the same change

| What changed | Update |
|---|---|
| Any behavior | `tests/`, `CHANGELOG.md` |
| An installer question or flag | `install.py`, **both** `setup.sh` and `setup.cmd`, README "Install", USAGE "Your features", tutorial chapter 3 (configurator) |
| What gets installed where | README "What gets installed where", tutorial chapter 3 (`cfgRender`) |
| A hook, skill, agent or the save/search/ingest flow | README "How it works", tutorial chapter 2 (`SCENARIOS`), tutorial chapter 6 (cost table) |
| Vault folders, templates or frontmatter | `vault-template/`, `core/vault-rules.md`, the `brain` skill, README "Vault structure", tutorial chapter 4 (`TREE`) |
| Search scoring | `runtime/brain.py`, tutorial chapter 5 (`sRender`, `NOTES`) |
| Something the user does day to day | `USAGE.md`, tutorial chapter 9 (cheat sheet) |
| A design decision, or something ported from upstream | `docs/DESIGN.md` (decisions table + session log), `UPSTREAM.md` |
| A release | `VERSION`, `runtime/brain.py` `VERSION`, `CHANGELOG.md`, the version in the tutorial header and footer |

The tutorial is `docs/tutorial.html`: one self-contained page whose data lives in plain JS arrays at the bottom (`SCENARIOS`, `TREE`, `NOTES`). If the user keeps a published copy of it, update that too.

## Before you finish

1. `python3 -m py_compile install.py adapters/*.py runtime/*.py tests/*.py` and `bash -n setup.sh`
2. Remove any `__pycache__` folders.
3. Grep for non-English text.
4. Add a line to the session log in `docs/DESIGN.md`.
5. Tell the user what is untested and what to run.
