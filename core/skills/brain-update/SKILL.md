---
name: brain-update
description: Update the second-brain setup on this machine, and review what changed in the reference repos it was built from (Avenox and claude-obsidian-kit) to decide what is worth porting. Use only when the user asks, e.g. "update my brain setup", "check for second-brain updates", "what's new upstream", "anything worth porting from Avenox". Never start it on your own.
---

# Brain update

- **Setup repo:** `{{SETUP_REPO}}`
- **Runtime:** `{{BRAIN}}`

There are two separate things here: updating this machine's install from the setup repo, and reviewing the upstream reference repos for ideas. Ask which one the user means if it is unclear.

## A. Update this machine from the setup repo

1. `git -C "{{SETUP_REPO}}" status --short`. If there are local changes, show them and ask before continuing.
2. `git -C "{{SETUP_REPO}}" pull --ff-only`. If this fails, stop and explain; never force anything.
3. Show what changed: the new `CHANGELOG.md` entries, and `git log --oneline <old>..HEAD`.
4. `{{PYTHON}} "{{SETUP_REPO}}/install.py" --update --dry-run`. Show the planned changes.
5. Ask the user. With approval, run `{{PYTHON}} "{{SETUP_REPO}}/install.py" --update`.
6. Run `{{BRAIN}} doctor` and report the result in one line.

The update never touches notes in the vault. It only refreshes the managed block in the vault's `AGENTS.md`, plus any missing standard folders and templates. Managed files the user edited are skipped with a warning.

## B. Review the upstream reference repos

1. Run `{{BRAIN}} upstream`. It fetches each reference repo and lists the commits, the diff size and any changed release notes since the last review recorded in `UPSTREAM.json`.
2. For each repo with changes, read the release notes or changelog files it lists, and summarize in plain words what is new.
3. Judge each change against this setup's goals: **simple, generic (works with Claude Code and Copilot), token-efficient, safe**. Sort the changes into:
   - **Worth porting.** Explain what it would look like in this repo and which files it would touch.
   - **Not needed.** Give a one-line reason, e.g. "depends on their SQLite index" or "persona feature we don't use".
4. Do not change the setup repo unless the user approves specific ports. When porting:
   - rewrite in English
   - keep the generic-core/adapter split
   - add a `CHANGELOG.md` entry
   - bump `VERSION`
   - record the port in `UPSTREAM.md`
5. After the user has reviewed, run `{{BRAIN}} upstream --mark <name>`, or `--mark all`, to record the reviewed commit.
