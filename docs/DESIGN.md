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
| Importing what other AI apps know is its own skill, `brain-import`, with a quick paste mode and a guided mode | Clear trigger phrases; pasted answers reuse the ingest flow (`raw/` file + one `sources/` import page), so provenance and lint work unchanged | Folding it into `brain-onboard` (hard to trigger, too long); a separate import folder |
| `setup.sh` / `setup.cmd` wrap `install.py` | Beginner-friendly questions, one installer to maintain | Rewriting the installer in shell |

## Vault structure

```
index.md, log.md          generated
inbox/                    quick captures
raw/                      originals, read-only
sources/                  one summary per document or URL
concepts/ entities/ people/   cross-project knowledge
projects/<project>/       overview.md, architecture.md, decisions/, design/, sessions/
areas/                    life areas (health, finance, career, home, learning)
me/                       profile.md, preferences.md (## Rules is injected each session)
archive/                  stale pages, never deleted
_templates/               11 note types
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
