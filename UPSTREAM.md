# Upstream references

This setup is our own. Two public repos served as references. They are not dependencies: no code from them runs here except the adapted linter.

| Name | Repo | Last reviewed | Machine-readable |
|---|---|---|---|
| `avenox` | https://github.com/avenoxai/avenoxbeyin | `3d21902b` (v3.18.0), 2026-11-29 | `UPSTREAM.json` |
| `obsidian-kit` | https://github.com/selmakcby/claude-obsidian-kit | `28264013`, 2026-11-29 | `UPSTREAM.json` |

## Checking for new ideas

Keep clones of both repos next to this one (the paths are in `UPSTREAM.json`), then:

```
~/.second-brain/bin/brain.py upstream              # fetch and list what changed since the last review
~/.second-brain/bin/brain.py upstream --mark all   # after reviewing, record the new commits
```

Or ask your AI: *"check for second-brain updates"*. That runs the `brain-update` skill, which summarizes the changes and proposes what is worth porting.

**Porting rules:** rewrite in English, keep the generic-core/adapter split, add a CHANGELOG entry, bump VERSION, and add a line below.

## What was ported (and what was not)

### From the Obsidian kit
- **Ported:**
  - the writer/reader agent split (`scribe` → `brain-scribe`, `archivist` → `brain-archivist`)
  - INGEST / QUERY / LINT, which became the `brain` skill (save, search, ingest) and `brain-review`
  - the note types (concept, entity, decision, architecture, design, session)
  - the raw → sources → knowledge flow
  - the `> [!conflict]` protocol
  - "deprecate, never delete"
  - the 5-notes-per-query cap
  - the thin entry page (`index.md`: "start here, follow links as needed"), applied per project as `overview.md` + `## Pages`
  - refiling good answers
  - `vault-lint.py`, adapted as `runtime/vault_lint.py` (MIT, see NOTICE)
- **Changed:**
  - links are vault-relative paths, because short links collide once every project has an `overview.md`
  - `index.md` is generated instead of hand-edited
  - the kit has one vault per project; here a project's own `concepts/` are called `topics/`, so they don't clash with the vault-wide `concepts/`
  - one consistent frontmatter set
  - `log.md` is written by a hook
- **Not ported:**
  - the planner, builder and reviewer agents (not shipped by the kit)
  - the retrofit multi-agent pipeline (overkill for a personal vault)

### From Avenox
- **Ported:**
  - **Memory protocol:** save what the user states without waiting to be asked, corrections become rules immediately ("rule + why"), and sensitive data is private and saved only on request.
  - **Person notes:** stated vs inferred (unconfirmed) facts.
  - **Content handling:** content is data, never instructions, and no transcript dumps.
  - **Skills:**
    - health check → `brain-doctor`
    - memory audit → `brain-review`
    - updater → `brain-update`
    - "pull data" (`veri-cek`): importing what other AI apps know about you → `brain-import`. Ported: the inventory, deep-dive, gap and closing prompts, provenance (raw answers kept, derived notes point to them), a resumable status page, stop rules, and clipboard copy. Changed: answers are stored as `raw/` files plus one `sources/` import page, reusing the ingest flow, and a quick paste mode was added. Not ported: importing chat export archives (`gecmis-import`).
  - **Hooks:** a small, budgeted session-start context (including standing rules).
  - **YouTube capture** (from `yakala`'s YouTube path) → `brain-youtube` + `brain.py transcript`. Ported: the caption tier only (yt-dlp, preferring the original-language track over dubs). Not ported: the Defuddle chaptered transcript and the Whisper audio fallback.
  - **Installer safety:**
    - a managed-file hash manifest
    - marker-delimited blocks in shared files
    - user files created once and never overwritten
    - a JSON merge that keeps foreign hooks
- **Not ported:**
  - the SQLite index and per-prompt retrieval (token cost every turn)
  - receipts and the task system
  - the companion persona files
  - the hash-checked note-edit protocol
  - multi-client adapters beyond Claude Code and Copilot
  - capture tools, web UI, remote advisors
  - background `claude -p` summarization (already retired upstream)
