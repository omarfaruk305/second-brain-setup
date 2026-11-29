# SAVE: capture knowledge from a conversation

## 1. Decide whether it is worth saving

**Save right away, without asking:**
- The user explicitly asks: "save this", "remember", "note that", "this is useful", in any language.
- A **decision**, together with its reason ("we chose X because Y").
- A **preference or fact the user states** about themselves, their work or their life. What the user says directly is not an inference; record it as stated.
- A **correction** of how you work ("don't do X", "always Y"). It becomes a rule (see step 4).
- A **non-obvious solution or learning** that would take real effort to rediscover.
- **People context**: who someone is, their role, and what was agreed with them.
- **Project status** that matters next time: milestone reached, blocker found, direction changed.

**Do not save:**
- Code. It lives in the repo. Save the *decision* or *lesson*, not the code.
- Transient debugging steps, tool output, logs or transcripts.
- Greetings, trivia, or things that are obvious or easy to look up.
- Anything still being explored. If it would change tomorrow, wait until it settles.
- Duplicates of what the vault already says.
- Secrets of any kind.

When unsure, ask in one short line: "Worth saving X to your vault?"

## 2. Find the existing page

Run `{{BRAIN}} search <2-4 key terms>`. Use English terms plus any original-language terms the user used.

- If a page on the topic exists, **update it** by adding a dated bullet or a section, and set `updated:` to today.
- If two pages overlap, update the more canonical one and link the other to it.

## 3. Create a page only if none exists

```
{{BRAIN}} new <type> "<Title>" [--project <name>] --summary "<one sentence>"
```

The command prints the new path. Open the file and fill in the template sections; delete sections that stay empty. If it prints `exists:`, edit that page instead.

**Type guide:**

| Type | Use for |
|---|---|
| `decision` | A project choice with options and reasons. Use `--project`. For a life decision, add a dated bullet under `## Decisions` on the `areas/` page instead. |
| `project` | A project's `overview.md`: goal, status, stack, key decisions. Create it the first time a project produces knowledge worth keeping. |
| `architecture` | A project's system shape. |
| `design` | UI/UX decisions. |
| `session` | A meaningful work session: outcomes, lessons, next steps. Never a transcript. Use sparingly. |
| `concept` | A reusable idea, pattern, how-to or lesson. |
| `entity` | A tool, service, library or organization. |
| `person` | A person. Record stated facts under `## Stated` and your guesses under `## Inferred (unconfirmed)`. |
| `area` | A life area such as `areas/health` or `areas/finance`. Sensitive areas are private by default. |
| `note` | A quick capture to `inbox/` when the right place is unclear. |

## 4. Corrections become rules

When the user corrects how you work, add one bullet to `## Rules` in `me/preferences.md` immediately:

```
- **rule:** <what to do or not do> **why:** <the user's reason, short>
```

- If the rule applies to only one project, put it in that project's `overview.md` under `## Rules`, and add a one-line pointer in `me/preferences.md`.
- Never leave two contradicting rules side by side. Replace the old one and mention the change in your confirmation.

## 5. Write well

- **English**, concise, standalone: it must make sense without this conversation.
- `## Context` says *why* the note exists, and decisions always include *why*.
- Link related pages under `## Related` with vault-relative links and a reason, e.g. `- [[entities/postgres]] - the database chosen here`.
- Set `source:`:
  - `conversation` for something from this chat
  - `user` for something the user stated about themselves
  - `raw/<file>` or a URL for a document
- Keep one idea per page. Split a page when it grows past about 300 lines.

## 6. Contradictions

If the new information contradicts a note, keep both and add:

```
> [!conflict] <topic>
> - <old claim> (source, date)
> - <new claim> (source, date)
```

Then ask the user which is right. Once they decide, update the note and record the resolution with its date.

## 7. Confirm

Reply with one line per file touched, e.g. `Saved -> concepts/retry-with-backoff.md`. Do not paste the note.
