# Design notes

Why this repo is built the way it is. Read this before changing or extending it, for example when Avenox or claude-obsidian-kit ships a feature you want. A new AI session can pick up from here: see [Continuing in a new session](#continuing-in-a-new-session).

## Goal

A personal second brain that the AI tools you already use can reach from any project.

**Requirements:**
1. **Reachable from every project.** You work in project folders and never want to open the vault to use it. The bridge lives at the AI tool's user level.
2. **Knowledge goes only to the vault.** Nothing is written into project repos.
3. **Two ways to save.** When you ask ("save this", in any language), and when the AI judges something to have lasting value.
4. **Documents and conversations.** Both can be captured. Raw conversation transcripts are never dumped.
5. **Personal life and projects** in one vault, with per-project folders.
6. **Same architecture, separate vaults per machine.** Home laptop (Claude Code) and work laptop (GitHub Copilot) are effectively different users. The repo holds no personal data.
7. **Generic across tools.** Claude Code and GitHub Copilot, chosen at install time. Prefer shared formats over tool-specific ones.
8. **Safe and simple for a beginner.** Easy setup script, preview before changes, backups, nothing lost on update or uninstall.
9. **Token efficient.** Hooks do mechanical work for free. Notes are in English. No per-prompt injection.
10. **English only in the repo.** You may talk to the AI in Turkish or any language; notes are written in English.
11. **Upstream ideas stay reviewable.** New Avenox and obsidian-kit releases can be checked and selectively ported.
12. **You run everything yourself.** The AI writes the repo; you review it, run the tests and run the installer.

## Architecture

```
core/            generic: instructions, skills (Agent Skills SKILL.md), agents (neutral frontmatter)
adapters/        thin per-tool renderers: claude.py, copilot.py (+ common.py for ownership)
runtime/         brain.py + vault_lint.py, installed to ~/.second-brain/bin (stdlib Python)
vault-template/  the starting vault
install.py       installer / updater / uninstaller; setup.sh + setup.cmd are friendly front ends
```

| Piece | Claude Code | GitHub Copilot |
|---|---|---|
| Always-on bridge text | marker block in `~/.claude/CLAUDE.md` | marker block in `~/.copilot/copilot-instructions.md` |
| Skills | `~/.claude/skills/<name>/` | `~/.copilot/skills/<name>/` |
| Subagents | `~/.claude/agents/<name>.md` | `~/.copilot/agents/<name>.agent.md` |
| Hooks | merged into `~/.claude/settings.json` | `~/.copilot/hooks/second-brain.json` |
| Permissions | vault dir + Read/Edit + named `brain.py` commands | none (Copilot asks) |

## Key decisions

| Decision | Why | Alternatives rejected |
|---|---|---|
| One generic core, thin adapters | One place to change behavior; adding a tool is one file | Separate Claude and Copilot copies (drift) |
| Agent Skills `SKILL.md` format | Both tools read it | Tool-specific prompts |
| Hooks do bookkeeping only (index, log, session pointer); the AI does judgment | Hooks cost zero tokens and can't make content mistakes | AI maintains the index by hand (costly, error-prone) |
| The after-write hook never modifies the written note | Changing a file after the AI wrote it breaks the tool's "file changed since read" tracking | Stamping `updated:` from the hook |
| Freshness never depends on hooks: `search`, `context` and session start rebuild a stale index | Hooks may be off or broken (especially on Copilot) | Trusting hooks |
| Session start injects at most 1,500 characters, once | Small, fixed cost | Avenox-style per-prompt retrieval, which costs tokens on every message |
| Search = generated `index.md` + ranked keyword search (frontmatter ×5), at most 5 notes read | Fast, no dependencies, explainable | Vector DB / embeddings; SQLite FTS5 is the upgrade path past about 3,000 notes |
| Pure-Python search | Works on any machine | `rg` dependency (dropped) |
| Subagents: `brain-archivist` (read-only) and `brain-scribe` (cheap model) | Reading happens outside your conversation; writing costs less | Doing everything in the main context |
| English notes, original terms in `aliases:` | Fewer tokens; cross-language search still works | Notes in the language of the conversation |
| Links are vault-relative paths without `.md` | Every project has an `overview.md`, so short links collide | Obsidian short links |
| `index.md` is generated from each note's `summary:` | Never stale, never hand-edited | Hand-maintained index (obsidian-kit) |
| Ownership: hash manifest, marker blocks, JSON merge with backups, vault files created once | Updates and uninstall never destroy your changes | Overwrite on update |
| Narrow Claude permissions (named subcommands only) | A blanket rule would allow `--vault <anywhere>` and network calls without asking | `Bash(brain.py:*)` |
| Commands use absolute paths; nothing on PATH | Works regardless of shell setup | Installing a `brain` command |
| Save reminder: opt-in Stop hook, throttled (first at 8 prompts, then every 15), Claude Code only | The Stop hook runs after every reply, and session end can't be detected; Copilot hooks can't prompt the AI | Unthrottled reminder; `SessionEnd` (can't talk to the AI) |
| A project overview is the current state (about 8 status bullets); dated entries go to `projects/<p>/history.md`. The after-write hook only warns (Claude Code `additionalContext`), it never rewrites the note | "Add a dated bullet" plus a 300-line split rule nobody checked turned a real overview into a 296-line diary in two weeks; a hook warning reaches the AI at the moment it writes, so the user never has to notice | A hard cap enforced by the hook (would change the note after the AI wrote it); only a lint check (runs on demand, too late) |
| A project overview is an entry page: a `## Pages` map with what each page holds and when to open it. Subjects live in `projects/<p>/topics/`. Limit 80 lines or 6,000 characters; the hook also reports pages the map doesn't link | With only a diary page to move things to, research, costs and folder layouts still piled up in the overview, and a line limit missed paragraph-long bullets (a real one had 103 lines but 13.6K characters). Reading the map plus one page costs less than reading everything | A generated page list (can't say *when* to open a page, and hooks never modify notes); a per-project `concepts/` as in the Obsidian kit (same name as the vault-wide folder); linking every decision and session (the map would grow again) |
| Importing what other AI apps know is its own skill, `brain-import`, with a quick paste mode and a guided mode | Clear trigger phrases; pasted answers reuse the ingest flow (`raw/` file + one `sources/` import page), so provenance and lint work unchanged | Folding it into `brain-onboard` (hard to trigger, too long); a separate import folder |
| YouTube support is a Claude-only skill (`brain-youtube`) plus an optional `brain.py transcript` command that shells out to `yt-dlp`; the URL is reduced to its video id first | The user's work machine uses Copilot and may not install third-party tools; the runtime stays stdlib-only and the command just reports "install yt-dlp" when it is missing. Caption-only for now; `-orig` tracks are preferred so dubbed videos give what was said | A pip dependency (`youtube-transcript-api`); a Whisper audio fallback (heavy, needs ffmpeg) |
| Skills can be limited to some tools with `adapters: [...]` in `SKILL.md` frontmatter (stripped on install) | Keeps tool gating in the generic core with one line, no adapter code per skill | Per-adapter skill lists |
| Workflows that worked are saved as `concept` notes titled `How to <task>` with a `how-to` tag, not a new note type | "Did it once, now it knows" (Avenox video, 2026-12-01). No template, folder or lint changes; the always-on block tells the AI to search `how to <task>` before repeating a task | A new `howto` note type (more moving parts); generating a skill per workflow (too heavy, tool-specific) |
| Open items are plain `- [ ]` checkboxes anywhere in the vault, listed by `brain.py todo` | Zero tokens to collect, works with YouTube action points and project pages, readable in Obsidian | Avenox's separate task system (not ported); a `tasks.md` file (one more place to keep in sync) |
| Video support is a memory (`brain-video`, Claude-only): three topic pages per project, no engine of its own | The user already has a Remotion engine; what gets lost between videos is taste and feedback. Topic pages reuse search, `## Pages` and the length warnings | Avenox's `video-motoru` as is (tied to HyperFrames, seven files in its own vault folder) |
| The delete gate only asks for targets outside the current project. It follows `cd`, simple variables and links; what it cannot work out counts as outside | Asking for every delete interrupted normal work many times a day (user, 2026-12-27), and a question that always comes gets a blind yes | Asking for every delete; a list of allowed folders to maintain |
| `--guard-root` lets the user replace the project with one wider folder (saved as `guard_root`, passed to the hook as `--root`) | Work that spans several projects still got too many questions (user, 2026-12-30). One folder is easy to understand and survives updates | Removing the gate; setting `CLAUDE_PROJECT_DIR` by hand in `settings.json`, which an update overwrites |
| The delete gate answers `ask`, so the user decides in the tool's own prompt (Claude Code and Copilot); opt-in, `runtime/shell_guard.py` | Per the hooks docs, `ask` normally reaches the prompt in auto mode too. The user sees the real command. It fails open: a broken hook must not stop work. Copilot denies the call when a `preToolUse` hook errors, so its command always exits 0 | Avenox's `silme-kapisi` protocol (the AI must quote the user's sentence, the hook searches the transcript): about 1,300 lines, depends on the transcript format, and one quote can be reused |
| Ideas for later are `Ideas for <topic>` concept notes with plain bullets | Found by the same search as how-tos, no new note type; checkboxes would flood `todo` | An `ideas/` folder or an `idea` note type |
| `setup.sh` / `setup.cmd` wrap `install.py` | Beginner-friendly questions, one installer to maintain | Rewriting the installer in shell |

## Vault structure

```
index.md, log.md          generated
inbox/                    quick captures
raw/                      originals, read-only
sources/                  one summary per document or URL
concepts/ entities/ people/   cross-project knowledge
projects/<project>/       overview.md (entry page), topics/, history.md, architecture.md, decisions/, design/, sessions/
areas/                    life areas (health, finance, career, home, learning)
me/                       profile.md, preferences.md (## Rules is injected each session)
archive/                  stale pages, never deleted
_templates/               13 note types
```

Frontmatter: `type, created, updated, status, summary, tags, aliases, source, visibility` (+ `project`, `deprecated_by`).

## Where the ideas came from

See [UPSTREAM.md](../UPSTREAM.md) for the full list of what was ported and what was changed.
- **Avenox (v3.18.0):** the memory protocol (save stated facts right away, corrections become rules, sensitive data private, no transcript dumps), the health-check, audit, update and import-from-other-AIs skills, a small session-start context, the optional nudge, and installer safety (hash manifest, marker blocks, user files created once).
- **claude-obsidian-kit:** the scribe and archivist agents, ingest / query / lint, the note-type templates, the raw → sources → knowledge flow, conflict callouts, "deprecate, never delete", and the linter (MIT).

## Status and known gaps

As of 0.1.0 (2026-11-29):
- **Never executed by the AI.** Only `py_compile` and `bash -n` ran. Run `python3 -m unittest discover tests` first; paste failures into a session.
- **Copilot details are unverified:** skill and agent locations, hook events and payloads, whether `sessionStart` output is injected, VS Code instruction loading. See README, "GitHub Copilot: verify on first run".
- **`setup.cmd` is untested** (written on macOS).
- **The save reminder depends on Claude Code's transcript format.** If the format differs, the counter stays at 0 and the reminder never fires (safe failure).
- **git identity** (`user.name`, `user.email`) must be set for the vault's first commit and for committing this repo.

## Ideas not built yet

- SQLite FTS5 search inside `brain.py` once the vault passes about 3,000 notes.
- A reminder alternative for Copilot, if Copilot hooks gain a way to prompt the AI.
- A scheduled "review my vault" reminder.
- Importing chat export archives (`conversations.json`, Google Takeout), as in Avenox's `gecmis-import`.
- YouTube videos without captions: download audio only, transcribe with local Whisper, delete the audio (Avenox's last tier).
- Quick capture (Avenox's Yakala): a hotkey or an iPhone share into `inbox/`, then "process my inbox". Wanted, but later (user, 2026-12-26).
- Rules first at session start: with a full `## Rules` list, the 700-character rules budget shows only the first two or three rules.

## Evaluating a new feature (for example from an upstream release)

1. **Does it need judgment or bookkeeping?** Judgment goes into a skill or agent. Bookkeeping goes into `brain.py` behind a hook.
2. **What does it cost in tokens, and when?** Avoid anything that runs on every prompt. Prefer on-demand skills and subagents.
3. **Does it work for both tools?** Put it in `core/`. If only one tool supports it, add it to that adapter and document the gap.
4. **Is it opt-in?** Anything that interrupts you or costs tokens repeatedly should be an installer question that defaults to off.
5. **Ownership:** new installed files must be managed files, marker blocks or merged entries, so update and uninstall keep working.
6. **Then do the checklist in [AGENTS.md](../AGENTS.md):** code, tests, every doc, CHANGELOG, this file, `UPSTREAM.md`.

## Continuing in a new session

Open Claude Code (or Copilot) in this repo folder and say, for example:

> Read docs/DESIGN.md and AGENTS.md. Avenox released a new version with feature X. Check whether it fits our design, then propose the change.

or simply: *"check for second-brain updates"*, which uses the installed `brain-update` skill.

## Session log

### 2026-11-29: first version (0.1.0)
1. Studied both reference repos and agreed the requirements above.
2. Chose the search design: generated index plus ranked keyword search, no database, no per-prompt injection.
3. Split into generic core plus Claude and Copilot adapters; hooks for zero-token bookkeeping.
4. Made everything English; adopted the obsidian-kit note types and per-project folders.
5. Wrote the runtime, installer, skills, agents, vault template, tests and docs.
6. Narrowed the Claude permission rules and the test guard after review.
7. Added the opt-in save reminder (`--nudge`).
8. Added `setup.sh` / `setup.cmd`, the interactive tutorial (`docs/tutorial.html`), `USAGE.md`, this file and the maintainer rules in `AGENTS.md`.
9. Ported Avenox's "pull data" (`veri-cek`) as the `brain-import` skill, with a quick paste mode; `brain-onboard` now offers it at the end.

### 2026-12-01: YouTube to vault (unreleased)
1. Added `brain.py transcript <url>` (yt-dlp captions, spoken-language track first, timestamped paragraphs) and the Claude-only `brain-youtube` skill (summary, takeaways and action points in chat; ingest on OK).
2. Added the `adapters:` skill frontmatter so the skill is not installed for Copilot (work machine, no third-party installs).
3. Tested live on an English video with creator subtitles and a Turkish video with auto captions (`tr-orig`).
4. Fixed on the first real use: on auto-dubbed videos the metadata language is the dub, so the spoken language now comes from the audio track marked "original".

### 2026-12-01: how-tos and open items (unreleased)
1. Reviewed Avenox's video "Bu Yapay Zeka Kendi Hafızasını Yazıyor" (the first real use of `brain-youtube`) against this setup. Picked two gaps: procedures are not remembered, and there is no open-items view.
2. Added the how-to save rule (`save.md` step 4, the always-on block, the save reminder text).
3. Added `brain.py todo` and the TODO operation in the `brain` skill, plus a Claude allow rule.
4. Not built yet, from the same review: a doctor warning when the session-start context is truncated, and a pushback-level question in `brain-onboard`.

### 2026-12-19: overview stays short (unreleased)
1. A real project overview had grown to 296 lines: 165 of them were a dated Status diary, plus a tool review and finished checklists. Cause: the template and the save rules said "add a dated bullet" and nothing pushed back.
2. Overview = current state; new `history` note type (`projects/<p>/history.md`) for the diary. Rules updated in the `brain` skill, `save.md`, `brain-scribe` and the vault rules; project template gained `## Next steps`.
3. `after_write` now reports pages over their limit (overview 120 lines, other notes 300, history exempt); the Claude Code hook passes it to the AI as `additionalContext`.

### 2026-12-23: overview becomes an entry page (unreleased)
1. Overviews still grew after the 2026-12-19 change: subject knowledge had no page type, and the 120-line limit missed long bullets.
2. Took the thin entry page from claude-obsidian-kit: new `topic` note type (`projects/<p>/topics/`), a `## Pages` map in the project template, and a routing table in `save.md`.
3. `after_write` now limits overviews to 80 lines or 6,000 characters and reports project pages the overview doesn't link (`unlinked`).
4. Existing vaults keep their own `_templates/project.md` (user files are created once), so the save rules say to add `## Pages` when it is missing.

### 2026-12-26: video notebook, delete gate, parked ideas (unreleased)
1. Reviewed Avenox v3.18.0 to v3.38.0 (no v4 release exists) against this setup and the user's vault. Picked three ideas; see `UPSTREAM.md`.
2. Added the Claude-only `brain-video` skill: a notebook of brand, lessons, scenes and references on top of whatever engine the project uses.
3. Added the opt-in delete gate: `runtime/shell_guard.py`, `brain.py hook guard`, `--guard` in the installer and both setup scripts.
4. Added idea parking to the save rules and the always-on block; `todo` now skips `history.md`.
5. Extended the delete gate to Copilot the same day (user request): `preToolUse` with top-level `permissionDecision`, plus PowerShell deletes. Written from GitHub's hooks reference, not tried in Copilot.
6. At that point only static checks had been run. The new tests and the real Claude Code prompt still need a run by the user; `setup.cmd` stays untested.

### 2026-12-27: gate only outside the project, video levels (unreleased)
1. The delete gate asked too often in real use. It now asks only for deletes outside the current project (`project_root`, `Scope` in `shell_guard.py`).
2. `brain-video` got a company level and a client level; the client wins.
3. The full test suite passed on macOS. Copilot and `setup.cmd` are still untried.

### 2026-12-30: choose the gate's folder (unreleased)
1. Added `--guard-root <folder>` to the installer, for both tools, and a question in both setup scripts.
2. The full test suite passed on macOS and the update was installed there. Copilot, `setup.cmd` and the new `setup.sh` question are still untried.
