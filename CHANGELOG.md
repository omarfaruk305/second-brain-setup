# Changelog

## 0.1.0 - 2026-11-29

First version.

- **Easy setup scripts:** `setup.sh` (macOS/Linux) and `setup.cmd` (Windows). A menu (install, update, uninstall, self-tests) plus plain-language feature questions, then they run `install.py`.
- **Installer** (`install.py`):
  - modes: interactive, `--yes`, `--dry-run`, `--update`, `--uninstall`, `--force`
  - tools: Claude Code, GitHub Copilot, or both
  - optional hooks; optional `git init` of a new vault
  - optional save reminder (`--nudge`, Claude Code only, off by default, throttled to one per ~15 prompts)
- **Runtime** (`~/.second-brain/bin/brain.py`), Python standard library only. Commands:
  - `hook` (`session-start`, `after-write`, `stop`), `after-write`, `reindex`, `context`
  - `search`, `new`, `lint`
  - `doctor`, `upstream`
- **Skills:**
  - `brain`: save, search, ingest
  - `brain-import`: pull what other AI apps know about you (quick paste, or guided rounds)
  - `brain-review`, `brain-doctor`, `brain-update`, `brain-onboard`
- **Agents:** `brain-scribe` (cheap writer) and `brain-archivist` (read-only reader).
- **Vault template:**
  - folders: inbox, raw, sources, concepts, entities, people, projects/<project>/{overview, architecture, decisions, design, sessions}, areas, me, archive
  - 11 note templates
  - generated `index.md` and an append-only `log.md`
- **Docs:**
  - `USAGE.md` for everyday use
  - `docs/tutorial.html`, an interactive walkthrough
  - `docs/DESIGN.md` with requirements, decisions and a session log
  - `AGENTS.md`, rules for changing this repo
- **Linter:** adapted from claude-obsidian-kit (see NOTICE).
