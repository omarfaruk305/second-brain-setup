---
name: brain-doctor
description: Health check of the second-brain installation. It checks the config, Python path, vault folders, index freshness, installed skills, agents and instruction blocks, and hook wiring. Use when the user asks "is my brain working", "check the second-brain install" or "why isn't the vault saving or loading", or when vault commands fail. It is not for checking note content (use brain-review).
---

# Brain doctor

- **Runtime:** `{{BRAIN}}`
- **Setup repo:** `{{SETUP_REPO}}`

## Steps

1. Run `{{BRAIN}} doctor` and read every `[FAIL]` and `[WARN]` line.
2. Explain each problem in plain words, with its likely cause and fix:

   | Finding | Likely cause | Fix |
   |---|---|---|
   | no config / no manifest | not installed, or installed under another user | `{{PYTHON}} "{{SETUP_REPO}}/install.py"` in the setup repo |
   | python interpreter not found | Python was upgraded or moved | `{{PYTHON}} "{{SETUP_REPO}}/install.py" --update` (it records the new interpreter) |
   | vault folder not found | the vault was moved or renamed | `{{PYTHON}} "{{SETUP_REPO}}/install.py" --update --vault <new path>` |
   | vault folder missing | a standard folder was deleted | `{{PYTHON}} "{{SETUP_REPO}}/install.py" --update` recreates the empty folders |
   | index.md is stale | a write happened without the hook | `{{BRAIN}} reindex` (safe, only rewrites index.md) |
   | managed file edited locally | someone edited an installed skill or agent | keep the edit (updates will skip it), or re-run the installer with `--force` to take the new version |
   | instructions block missing | the block was removed from the instructions file | `{{PYTHON}} "{{SETUP_REPO}}/install.py" --update` |
   | hooks not wired | hooks were turned off or removed | `{{PYTHON}} "{{SETUP_REPO}}/install.py" --update --hooks` |

3. **Do not run fixes yourself** without the user's go-ahead. The only exception is `{{BRAIN}} reindex`, which is always safe.
4. **If hooks are wired but do not seem to fire** (for example, the index goes stale after every save), ask the user which tool and surface they use. Some Copilot surfaces ignore user-level hooks. In that case suggest `{{PYTHON}} "{{SETUP_REPO}}/install.py" --update --no-hooks`, which switches the skills to running `after-write` explicitly.
5. Run `{{BRAIN}} doctor` again after fixes and report the result in one line.
