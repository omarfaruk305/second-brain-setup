# Changelog

## Unreleased

- **Video notebook** (Claude Code only): new `brain-video` skill. Before a video it reads the project's `topics/video-style.md`, `video-scenes.md` and `video-references.md`; feedback goes back in as dated lessons in the same turn. It works with the engine the project already has and installs nothing. For a company with clients it has two levels: shared rules in the company project, differences in the client project, and the client wins.
- **Delete gate** (optional, off by default): `--guard` adds a pre-tool hook to Claude Code and GitHub Copilot (`brain.py hook guard`, new runtime file `shell_guard.py`). A shell command that deletes work outside the current project (`rm`, `find -delete`, `git -C ../other reset --hard`...) makes the tool ask you yes or no first. Deletes inside the project, temp folders and caches pass. PowerShell deletes are covered for Copilot on Windows. An update asks once whether you want it. `--guard-root <folder>` moves the boundary from the current project to a folder you choose, such as the one that holds all your projects; updates remember it.
- **Parked ideas:** "I'll use this later" goes into one `concepts/ideas-for-<topic>.md` note per topic, and the AI searches those notes before creative work.
- **Subagents only when worth it:** the `brain` skill uses `brain-archivist` and `brain-scribe` only for work large enough to repay loading a new context; the user's own thresholds come first.
- **Todo:** `brain.py todo` skips a project's `history.md`, so checklists moved there no longer show up twice.
- **Rules from corrections:** a first correction applies to the task at hand only. It becomes a rule when it is repeated and you agree, or when you state it as standing ("always", "never").
- **Overview as entry page:** a project's `overview.md` is now a map: goal, current status, and a `## Pages` list saying what each page holds and when to open it. Subject knowledge goes to the new `topic` note type, `projects/<project>/topics/<slug>.md` (`brain.py new topic ... --project X`). The save rules route project knowledge to a page first instead of defaulting to the overview.
- **Tighter overview limit:** 80 lines or 6,000 characters (was 120 lines only, which a few paragraph-long bullets slipped under).
- **Not-linked warning:** `after-write` and the Claude Code hook now also report a page in `topics/` or `design/`, or directly in the project folder, that the project's overview doesn't link.
- **Short project overviews:** `overview.md` now holds the current state only (about 8 Status bullets). Dated entries, finished checklists and full decision text go to the new `history` note type, `projects/<project>/history.md` (`brain.py new history ... --project X`). The save rules, `brain-scribe`, the vault rules and the project template (now with `## Next steps`) say so.
- **Length warning:** after a write, `brain.py after-write` prints `too long:` for an overview over its limit or another note over 300 (history exempt). In Claude Code the after-write hook passes the warning to the AI, so it trims the page in the same turn. The note itself is never changed by the hook.
- **YouTube to vault** (Claude Code only): new `brain-youtube` skill. Share a link to get a summary, timestamped takeaways and personal action points; on OK the transcript goes to `raw/youtube-<id>.md` and a source page is created.
- **Runtime:** `brain.py transcript <url> [--out FILE|DIR]` reads YouTube captions through `yt-dlp`, preferring the spoken language over translated or dubbed tracks. `yt-dlp` is optional and only needed for this command; the runtime stays standard-library only.
- **How-tos from workflows that worked:** the save rules and the always-on block now treat a successful multi-step task as knowledge. It is saved as `concepts/how-to-<task>.md` (When to use, Steps, Pitfalls, Last used) and searched before the same kind of task is repeated. The save reminder mentions it too.
- **Open items:** `brain.py todo [--folder X] [--private] [--json]` lists every unchecked `- [ ]` item, grouped by project and area. It skips code fences, comments, raw/, archive/, and deprecated notes, and hides private notes unless asked. The `brain` skill uses it for "what should I do today?". Claude Code allows it without a prompt (read-only).
- **Installer:** a skill can be limited to some tools with `adapters: [claude]` in its `SKILL.md` frontmatter.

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
