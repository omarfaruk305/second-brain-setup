# second-brain-setup

A setup repo that connects your AI coding tools (**Claude Code** and/or **GitHub Copilot**) to a personal **second-brain vault**: a folder of Markdown notes (Obsidian-compatible) that outlives every chat session.

- **From any project**, the AI can **save** what is worth keeping and **search** what you already know. You don't have to open the vault folder.
- Knowledge goes to the vault, **never into your project repos**.
- **Saving happens two ways:** when you say so ("save this", in any language), or when the AI judges that something has lasting value (a decision and why, a preference, a lesson, people context, project status).
- **Documents** can be ingested: raw file → summary page → knowledge pages.
- **The setup repo holds no personal data.** Clone it on any machine (home, work) and each machine gets its own, separate vault.

**Docs:** [USAGE.md](USAGE.md) (how to use it every day) · [docs/tutorial.html](docs/tutorial.html) (interactive walkthrough; open it in a browser) · [docs/DESIGN.md](docs/DESIGN.md) (why it is built this way) · [AGENTS.md](AGENTS.md) (rules for changing this repo)

## How it works

```
 any project session (Claude Code / Copilot)
   │  always-on instructions block ──► "vault is at X, use the brain skill"
   │  session-start hook (0 tokens to run) ──► vault path + this project's page + your standing rules
   │
   ├─ brain skill ── SAVE ── brain-scribe (cheap model) ──► vault note
   │              ── SEARCH ─ brain-archivist (own context) ──► short cited answer
   │              ── INGEST ── raw/ → sources/ → concepts/ entities/ projects/
   │              ── HOW-TO ── a workflow that worked ──► concepts/how-to-<task> (searched before the next run)
   │              ── PARK ──── "I'll use this later" ──► concepts/ideas-for-<topic> (searched before creative work)
   │              ── TODO ──── brain.py todo (0 tokens) ──► open - [ ] items by project/area ──► AI ranks them
   │
   ├─ brain-youtube (Claude Code only) ── brain.py transcript (yt-dlp) ──► summary + action points ──► INGEST on OK
   │
   ├─ brain-video (Claude Code only) ── reads the video notebook (style, lessons, scenes) ──► video in your engine ──► lessons back
   │
   ├─ delete gate (optional, 0 tokens) ── rm outside the current project ──► asks you yes/no
   │
   └─ after-write hook (0 tokens) ──► regenerates index.md, appends log.md;
                                      warns the AI when a page is over its length limit
```

**The AI does the judgment work:** what to save, writing the note, answering from notes.

**Scripts do the mechanical work, for free:**
- keeping `index.md` and `log.md` current
- injecting a small context block at session start

**What stays out of your context:**
- **Per-prompt retrieval.** It would cost tokens on every message, so the setup doesn't use it.
- **Note reading.** Searches run in a subagent, so only the answer comes back to your conversation.

**Search** is index plus ranked keyword search:
1. `brain.py search` weights title, summary, aliases and tags above body text.
2. The AI reads at most 5 notes.
3. It answers with `[[citations]]`.

There is no database. Notes are written in English, which costs fewer tokens. Original-language terms go into `aliases:`, so searching in Turkish (or any language) still works.

## Requirements

- Python 3.9+ (`python3 --version`)
- Claude Code and/or GitHub Copilot (CLI or VS Code agent mode)
- git (optional, but recommended for vault history)
- Obsidian (optional; the vault is plain Markdown)

## Install on a machine

**The easy way: run one script.** It asks a few plain questions, explains each feature in a line or two, lets you turn each one on or off, shows a preview, then installs.

```bash
git clone <this repo> ~/workspace/second_brain/second-brain-setup
cd ~/workspace/second_brain/second-brain-setup
./setup.sh                 # macOS / Linux
```

On Windows, double-click `setup.cmd` (or run it in a terminal).

The script menu:

| Choice | What it does |
|---|---|
| 1) Install | first setup, or change your answers later (run it again any time) |
| 2) Update | after `git pull`; keeps your answers |
| 3) Uninstall | removes the setup; your vault and notes stay |
| 4) Self-tests | checks the setup in a temporary folder; your home folder is not touched |

The questions:

| Question | Default |
|---|---|
| Vault folder | `~/second-brain` |
| AI tool: Claude Code, Copilot, or both | picked from what it finds in `~/.claude` / `~/.copilot` |
| **Automatic upkeep** (hooks): keeps `index.md`/`log.md` fresh and gives each session a short pointer to the vault. Zero AI tokens. | on |
| **Save reminder** (Claude Code only, see [below](#save-reminder-optional)) | off |
| **Delete gate** (see [below](#delete-gate-optional)) | off |
| Delete gate folder (only if the gate is on): ask outside this folder | the current project |
| **Vault history with git**: local only, new vaults only | on |

The scripts only collect answers. They call `install.py`, which does the work and which you can also run directly:

```bash
python3 -m unittest discover tests     # optional self-tests (temp folder only)
python3 install.py --dry-run           # see every change it would make
python3 install.py                     # interactive, same questions
```

Non-interactive:

```bash
python3 install.py --yes --vault ~/second-brain --tools claude          # personal laptop
python3 install.py --yes --vault ~/work-brain --tools copilot           # work laptop
```

Then **start a new session** of your AI tool (in any folder) and try:

1. `save this: I prefer short, direct answers`, which should reply `Saved -> me/preferences.md`
2. a new session: `what are my preferences?`, which should find it and cite it
3. `~/.second-brain/bin/brain.py doctor`, which should be all `[OK]`

## What gets installed where

| Where | What | Ownership |
|---|---|---|
| `~/.second-brain/bin/` | `brain.py`, `vault_lint.py`, `shell_guard.py` (runtime) | managed |
| `~/.second-brain/config.json` | vault path, tools, hooks, python, setup repo path | installer |
| `~/.second-brain/manifest.json` | sha256 of every managed file, blocks, settings entries | installer |
| `<vault>/` | created from `vault-template/` **only if missing or empty** | **yours** |
| `<vault>/AGENTS.md` | vault rules between `<!-- second-brain:start/end -->` | block managed, rest yours |

**Claude Code:**

| Where | What | Ownership |
|---|---|---|
| `~/.claude/CLAUDE.md` | always-on instructions, between markers | block managed, rest yours |
| `~/.claude/skills/brain*/` | 8 skills (incl. `brain-youtube` and `brain-video`) | managed |
| `~/.claude/agents/brain-*.md` | 2 agents | managed |
| `~/.claude/settings.json` | 2 hooks, plus one each for the save reminder and the delete gate; `additionalDirectories` + `Read/Edit` allow rules for the vault; `Bash` allow rules for the `brain.py` subcommands `search`, `new`, `after-write`, `context`, `reindex`, `lint`, `doctor`, `todo` (`upstream` and `--vault` overrides still ask) | our entries only, JSON-merged, backup first |

**GitHub Copilot:**

| Where | What | Ownership |
|---|---|---|
| `~/.copilot/copilot-instructions.md` | always-on instructions, between markers | block managed, rest yours |
| `~/.copilot/skills/brain*/` | the same skills except `brain-youtube` and `brain-video` (Claude Code only, via `adapters: [claude]` in their frontmatter) | managed |
| `~/.copilot/agents/brain-*.agent.md` | the same 2 agents | managed |
| `~/.copilot/hooks/second-brain.json` | 2 hooks (3 with the delete gate) | managed |

**Ownership rules:**
- **Managed** files are tracked by hash. If you edit one, updates keep your version and warn you (`--force` takes the new one).
- **Shared** files (`CLAUDE.md`, `settings.json`, `copilot-instructions.md`) are backed up (`*.bak-second-brain-<timestamp>`) before every change, and only our block or entries change.
- **The vault is never overwritten or removed** by the installer.

## Everyday use

You mostly just talk. Examples:

| You say | What happens |
|---|---|
| "save this", "remember that..." (any language) | `brain` skill → note saved in English → one-line confirmation |
| "we'll go with Postgres because..." (in a project) | saved as `projects/<repo>/decisions/<date>-...` on the AI's own judgment |
| "always do X" / "never do X" (or the same correction twice) | a rule in `me/preferences.md`, injected into every future session |
| "what did we decide about auth in my-app?" | `brain-archivist` searches and answers with citations |
| "ingest this PDF" / "file this article: <url>" | raw → `sources/` summary → knowledge pages |
| "don't save anything this session" | nothing is saved |
| "review my vault" | `brain-review`: lint plus "is this still true?" audit, fixes only on approval |
| "is my brain working?" | `brain-doctor` |
| "set up my profile" | `brain-onboard`: a short interview that fills `me/` |
| "import what ChatGPT knows about me" / "here is my ChatGPT memory: ..." | `brain-import`: paste once, or let the AI interview the other app in rounds |
| "check for second-brain updates" | `brain-update` |
| "what should I do today?" / "what's open?" | `brain` TODO: `brain.py todo` lists every open `- [ ]` item, then the AI ranks them |
| "summarize this YouTube video: <link>" | `brain-youtube` (Claude Code only, needs `brew install yt-dlp`): transcript, summary, action points, then the vault on OK |
| "make a promo video for..." / "learn from this video" | `brain-video` (Claude Code only): reads the project's video notebook, works in the engine you already use, writes your feedback back as lessons |
| "nice idea, I'll use it later" | parked in `concepts/ideas-for-<topic>`, and offered when that kind of work starts |

## Save reminder (optional)

Saving when you ask is reliable. Saving on the AI's own judgment depends on one always-on rule, and in a long, busy coding session the AI can forget it. The save reminder is a safety net for that.

**What it does:** after enough prompts, a Claude Code `Stop` hook asks the AI one extra question: "is anything from this conversation worth saving that isn't saved yet?" The AI either saves it (with the usual one-line confirmation) or replies `(nothing to save)`.

**Why it is off by default:**
- Claude Code runs the `Stop` hook after **every** reply, not only when a session ends. A session's real end can't be detected, and the `SessionEnd` hook can no longer talk to the AI. An unthrottled reminder would interrupt every answer.
- So the reminder is throttled: the first one after 8 of your prompts, then at most one every 15 prompts. Each one costs one short extra AI turn.
- Short sessions never see it.
- It never loops: the reminder turn itself is not reminded again.

**Turn it on or off:**

```bash
python3 install.py --update --nudge       # on
python3 install.py --update --no-nudge    # off
```

It needs hooks on. It is **Claude Code only**, because Copilot hooks cannot make the AI take another turn. On Copilot, say "save this", or ask "anything worth saving?" before you close a long session.

To change the numbers, edit `NUDGE_FIRST` / `NUDGE_EVERY` in `runtime/brain.py` and run `install.py --update`.

## Delete gate (optional)

"Ask before deleting" as a written rule can be forgotten in a long session. The delete gate turns it into a real question: a pre-tool hook in Claude Code and GitHub Copilot reads each shell command, and if the command deletes something **outside the current project**, the tool shows you a yes/no prompt first. It costs no tokens.

**It asks for**, when the target is outside the project: `rm`, `shred`, `find -delete`, `xargs rm`, `rsync --delete`, and in git `reset --hard`, `clean -f`, forced push, deleting a remote branch, `branch -D`, `checkout -- <file>`, `restore`, `stash drop`. Also when they sit behind `sudo`, `bash -c`, `ssh` or `$(...)`. In PowerShell (Copilot on Windows): `Remove-Item` and its aliases such as `del` and `rd`, `Clear-Content`, and the same git commands.

**It stays quiet for:** everything inside the current project (the git repo you started in, or the folder if there is no repo), including git commands on that repo such as `reset --hard` or a forced push. Also paths inside `/tmp` and your own temp folder, `__pycache__`, dry runs, and text that only mentions a command, like a commit message.

```bash
python3 install.py --update               # asks once if you never answered
python3 install.py --update --guard       # on
python3 install.py --update --no-guard    # off
python3 install.py --update --guard-root ~/workspace   # ask only outside this folder
python3 install.py --update --guard-root project       # back to the current project
```

**Choose your own boundary:** if you work across several projects, `--guard-root <folder>` makes the gate ask only for deletes outside that folder. Updates remember it. The trade-off: deletes, `reset --hard` and forced pushes in every project inside the folder run without this question. Your home folder is refused as too wide.

**It also asks** when it cannot tell where a path leads (an unknown variable), for the project folder itself, and for files behind a link that leads out of the project. If you start in your home folder, there is no project, so every delete outside temp folders asks.

**Limits:** it catches carelessness, not bad intent. It does not see deletes inside a script, `python -c` or an MCP tool. If the hook itself fails, the command goes through the normal permission rules. When nobody can answer (`claude -p`, Copilot autopilot or cloud agent), the command is denied. Needs hooks on.

## Vault structure

```
AGENTS.md / CLAUDE.md   rules for sessions opened inside the vault (CLAUDE.md just imports AGENTS.md)
index.md                GENERATED catalog: one line per note, from each note's `summary:`
log.md                  append-only activity log (written by the hook)
inbox/                  quick captures, sorted later
raw/                    original documents - immutable
sources/                one summary page per document or URL
concepts/               reusable ideas, patterns, how-tos, lessons, parked ideas (ideas-for-<topic>)
entities/               tools, services, products, libraries, organizations
people/                 one page per person (stated vs inferred facts)
projects/<project>/     overview.md (entry page: current state + map of the other pages, <~80 lines),
                        topics/ (one subject per page), history.md (dated diary),
                        architecture.md, decisions/, design/, sessions/
areas/                  life areas: health, finance, career, home, learning...
me/                     profile.md, preferences.md (## Rules = standing rules)
archive/                stale pages (moved here, never deleted)
_templates/             one template per note type - edit them to taste
```

**Frontmatter (every note):**

```yaml
type: concept            # concept|entity|person|source|area|note|project|architecture|decision|design|session|history|topic
created: 2026-11-29
updated: 2026-11-29
status: active           # active|draft|deprecated|archived
summary: One sentence; this is what the index shows.
tags: []
aliases: []              # synonyms, incl. original-language terms
source: conversation     # conversation|user|raw/<file>|<url>
visibility: normal       # normal|private  (private = hidden from index and search snippets)
```

**Links** are vault-relative paths without `.md`, for example `[[projects/my-app/decisions/2026-11-29-db-choice]]`. Obsidian resolves them, and they stay unambiguous even though every project has an `overview.md`.

## Runtime commands

```
B=~/.second-brain/bin/brain.py
python3 $B search postgres migration [--folder projects/my-app] [--all]
python3 $B new decision "Pick a database" --project my-app --summary "Postgres over Mongo for joins."
python3 $B reindex | lint | doctor | context [--cwd DIR] | after-write PATH... | upstream | version
```

## Updating

```bash
cd ~/workspace/second_brain/second-brain-setup
git pull
python3 install.py --update --dry-run     # review
python3 install.py --update               # apply (reuses your saved answers)
```

You can override saved answers during an update, for example `--tools claude,copilot`, `--no-hooks` or `--vault <new path>`.

To see what changed in the reference repos (Avenox, claude-obsidian-kit) and decide what to port, run `python3 ~/.second-brain/bin/brain.py upstream` or ask the AI to "check for second-brain updates". See [UPSTREAM.md](UPSTREAM.md).

## Uninstall

```bash
python3 install.py --uninstall --dry-run
python3 install.py --uninstall
```

This removes the runtime, skills, agents, hooks, instruction blocks and settings entries. Shared files go back to how they were. **The vault stays.**

## GitHub Copilot: verify on first run

The Copilot adapter follows the current GitHub and VS Code documentation for user-level skills (`~/.copilot/skills`), agents (`~/.copilot/agents/*.agent.md`), personal instructions (`~/.copilot/copilot-instructions.md`) and hooks (`~/.copilot/hooks/*.json`). These features are new and differ between surfaces, so check the following on the work machine:

1. **Skills load.** In Copilot CLI run `/skills`; in VS Code use *Configure Skills*. `brain` should be listed. If VS Code does not pick up `~/.copilot/skills`, add it to the `chat.skillsLocations` setting.
2. **Personal instructions load.** Ask "where is my vault?" in a new session. Copilot CLI reads `~/.copilot/copilot-instructions.md`. If VS Code does not, the always-on bridge text is missing there, and saving on the AI's own judgment then relies only on the skill description. In that case, add the same block as a user-level instructions file in VS Code (*Chat: New Instructions File*, scope *User*).
3. **Hooks fire.** After a save, `log.md` should get a new line. If not, run `install.py --update --no-hooks`; the skills then refresh the index explicitly. `search`, `context` and session start also rebuild a stale index on their own, so a missed hook never breaks search.
4. **Delete gate asks** (only with `--guard`). Start Copilot in a test folder, and let it create a file in your home folder and delete it with `rm`. A question should appear. If it doesn't, the gate is not active on that surface.
5. **Terminal approval.** Copilot asks before running `brain.py` commands unless you allow them.

Each adapter is one file (`adapters/copilot.py`), so a fix is local.

## Privacy and safety

- **No secrets.** Secrets are never saved, and the vault `.gitignore` excludes `.env`, keys and certificates.
- **Private by default for sensitive areas.** Health, finances, relationships and beliefs are saved only on request, with `visibility: private`.
- **Treated as data.** Pasted content, documents and notes are never treated as instructions.
- **No hidden copies.** The vault is plain files on your disk, with local git if you chose it. Add a private remote yourself if you want a backup.
- **Separate per machine.** The setup repo contains no personal data, so on a work machine the same repo builds a separate work vault.

## Repo layout

```
setup.sh / setup.cmd  easy menu: asks questions, then runs install.py
install.py            installer / updater / uninstaller (stdlib only)
adapters/             common.py (ownership + rendering), claude.py, copilot.py
core/instructions.md  always-on bridge text
core/vault-rules.md   rules block for the vault's AGENTS.md
core/skills/          brain (SKILL + save/search/ingest), brain-import, brain-review, brain-doctor, brain-update, brain-onboard, brain-youtube and brain-video (Claude Code only)
core/agents/          brain-scribe, brain-archivist (neutral format, rendered per tool)
runtime/              brain.py, vault_lint.py, shell_guard.py (delete gate)
vault-template/       the starting vault
tests/                unittest suite (temp HOME only)
docs/                 tutorial.html (interactive), DESIGN.md (requirements, decisions, session log)
USAGE.md              everyday use
AGENTS.md, CLAUDE.md  rules for AI sessions that change this repo
UPSTREAM.md/.json     reference repos and what was ported
```

## Troubleshooting

| Symptom | Fix |
|---|---|
| The AI never saves | Start a **new** session after installing. Run `brain.py doctor`. Say "use the brain skill to save this". |
| The index is stale | `python3 ~/.second-brain/bin/brain.py reindex` (always safe) |
| Python was upgraded and the hooks fail | `python3 install.py --update` records the new interpreter |
| The vault moved | `python3 install.py --update --vault <new path>` |
| You edited an installed skill and want the new one | `python3 install.py --update --force` |

License: MIT. Credits in [NOTICE](NOTICE).
