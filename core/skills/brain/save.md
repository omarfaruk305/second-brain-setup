# SAVE: capture knowledge from a conversation

## 1. Decide whether it is worth saving

**Save right away, without asking:**
- The user explicitly asks: "save this", "remember", "note that", "this is useful", in any language.
- A **decision**, together with its reason ("we chose X because Y").
- A **preference or fact the user states** about themselves, their work or their life. What the user says directly is not an inference; record it as stated.
- A **standing correction** of how you work: the user says "always" or "never", or agrees to make it a rule (see step 6). A one-time correction is not saved.
- A **non-obvious solution or learning** that would take real effort to rediscover.
- A **workflow that worked**: a multi-step task that succeeded (setting something up, a release, a report, a fix that took several tries). It becomes a how-to (see step 4).
- An **idea for later** ("I'll use this someday", "idea for the website"). Park it (see step 5).
- **People context**: who someone is, their role, and what was agreed with them.
- **Project status** that matters next time: milestone reached, blocker found, direction changed.

**Do not save:**
- Code. It lives in the repo. Save the *decision* or *lesson*, not the code.
- Transient debugging steps, tool output, logs or transcripts.
- Greetings, trivia, or things that are obvious or easy to look up.
- Anything still being explored. If it would change tomorrow, wait until it settles. (An idea the user wants to keep is parked, step 5.)
- Duplicates of what the vault already says.
- Secrets of any kind.

When unsure, ask in one short line: "Worth saving X to your vault?"

## 2. Find the existing page

Run `{{BRAIN}} search <2-4 key terms>`. Use English terms plus any original-language terms the user used.

- If a page on the topic exists, **update it** by adding a dated bullet or a section, and set `updated:` to today.
- **Project knowledge is the exception:** never add it to `overview.md` by default. The overview is the project's entry page, a short map. Route the knowledge first:

  | What it is | Where it goes (under `projects/<project>/`) |
  |---|---|
  | What is true right now: live, blocked, waiting | `overview.md`, `## Status`: replace the matching bullet; about 8 short bullets at most |
  | What happened, with a date; finished checklists | top of `history.md` (`{{BRAIN}} new history "<Project> history" --project <name>`) |
  | A choice and its reason | `decisions/` page, plus one line under the overview's `## Key decisions` if it still matters |
  | System shape, components, folder layout | `architecture.md` |
  | Screens, look and feel | `design/<slug>.md` |
  | Any other subject: research, market, costs, sales channels, constraints, setup, lessons | `topics/<slug>.md` (`{{BRAIN}} new topic "<Subject>" --project <name>`), one subject per page |
  | Useful beyond this project | `concepts/` or `entities/` in the vault root, linked from the project |

  One finding can touch two places, such as a status bullet and a history entry.
- **Keep the map current.** Every new page in `topics/` or `design/`, and `architecture.md` and `history.md`, gets one line under the overview's `## Pages` (add the section if it is missing): `- [[projects/<project>/topics/sales-channels]] - fees per platform; open when pricing or listing`. Say what it holds and when to open it, so the next session can skip the rest.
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
| `project` | A project's `overview.md`, the entry page: goal, current status, the `## Pages` map, stack, key decisions, rules, next steps. Create it the first time a project produces knowledge worth keeping. Keep it under about 80 lines and 6,000 characters. |
| `topic` | One subject inside one project (research, costs, a market, a setup). Use `--project`. If other projects could use it, make it a `concept`. |
| `history` | A project's `history.md`: the dated diary (status entries, finished checklists, full decision text), newest first. Use `--project`. |
| `architecture` | A project's system shape. |
| `design` | UI/UX decisions. |
| `session` | A meaningful work session: outcomes, lessons, next steps. Never a transcript. Use sparingly. |
| `concept` | A reusable idea, pattern or lesson. Also a how-to (step 4): title `How to <task>`, tag `how-to`; and parked ideas (step 5): title `Ideas for <topic>`, tag `ideas`. |
| `entity` | A tool, service, library or organization. |
| `person` | A person. Record stated facts under `## Stated` and your guesses under `## Inferred (unconfirmed)`. |
| `area` | A life area such as `areas/health` or `areas/finance`. Sensitive areas are private by default. |
| `note` | A quick capture to `inbox/` when the right place is unclear. |

## 4. Workflows that worked become how-tos

A "did it once, now it knows" memory. When a multi-step task has **succeeded** (the user confirmed it, or tests and checks passed), save the procedure so the next time takes one sentence.

- **Search first:** `{{BRAIN}} search how to <task terms>`. If a how-to exists, update it: fix the steps that changed, add new pitfalls, and bump `updated:`.
- **Otherwise create:** `{{BRAIN}} new concept "How to <task>" --summary "<when to use it, in one sentence>"`. Add the `how-to` tag. If it belongs to one project, link it from that project's `overview.md` under `## Pages`.
- **Body:** replace the concept template's `## Content` and `## Key points` with these sections:

  ```
  ## When to use
  The trigger: what the user says or what situation calls for this.
  ## Steps
  1. Numbered, concrete steps: commands, paths, settings, in order.
  ## Pitfalls
  - What went wrong this time and how it was fixed.
  ## Last used
  - YYYY-MM-DD: one line on what was done (newest first; keep about 5).
  ```

- **Steps, not code.** Short commands are fine. Never paste scripts or source code, which live in the repo, and never include secrets, tokens or personal IDs. Use placeholders instead.
- **Only proven steps.** Don't save a procedure that failed or is still being explored. Save the lesson instead, if there is one.
- **Reuse:** before starting a task that looks like one done before, search for `how to <task>` and follow the how-to. Afterwards, update its `## Last used` and anything that changed.

## 5. Ideas are parked by topic

For things the user likes but does not need yet. They are found again when the matching work starts.

- **One note per topic:** `{{BRAIN}} search ideas <topic>` first and add to the note that exists. Otherwise `{{BRAIN}} new concept "Ideas for <topic>" --summary "<which work these ideas are for>"` with the `ideas` tag. Topics are kinds of work: menu boards, website, video, gifts.
- **For one project only:** use `{{BRAIN}} new topic "Ideas" --project <name>` instead.
- **Body:** replace the template's sections with `## Ideas` and `## Used`. One bullet per idea, newest first: `- YYYY-MM-DD: <the idea>. Use when: <the work it fits>. From: <link or conversation>`.
- **Words that will match later.** Put the words the user would type when starting that work in the summary and `aliases:`, original-language terms included.
- **Plain bullets, never `- [ ]`.** An idea is not a task and must not show up in `todo`.
- **Reuse:** before design, video, website, writing or gift work, search `ideas <topic>`. Offer at most 3 that fit, in one line. When one is used, move its bullet to `## Used` with the date and where.

## 6. Corrections become rules

A first correction applies only to the task at hand: follow it, save nothing. When the user gives the same correction a second time, offer to make it a rule. Once they agree, or when they state a standing rule themselves ("always", "never", "from now on"), add one bullet to `## Rules` in `me/preferences.md`:

```
- **rule:** <what to do or not do> **why:** <the user's reason, short>
```

- If the rule applies to only one project, put it in that project's `overview.md` under `## Rules`, and add a one-line pointer in `me/preferences.md`.
- Never leave two contradicting rules side by side. Replace the old one and mention the change in your confirmation.

## 7. Write well

- **English**, concise, standalone: it must make sense without this conversation.
- `## Context` says *why* the note exists, and decisions always include *why*.
- Link related pages under `## Related` with vault-relative links and a reason, e.g. `- [[entities/postgres]] - the database chosen here`.
- Set `source:`:
  - `conversation` for something from this chat
  - `user` for something the user stated about themselves
  - `raw/<file>` or a URL for a document
- Keep one idea per page. Split a page when it grows past about 300 lines, and trim a project overview past about 80 lines or 6,000 characters (step 2). The after-write hook warns when a page you just wrote is over its limit, or is missing from the project's `## Pages` map: act on the warning in the same turn.

## 8. Contradictions

If the new information contradicts a note, keep both and add:

```
> [!conflict] <topic>
> - <old claim> (source, date)
> - <new claim> (source, date)
```

Then ask the user which is right. Once they decide, update the note and record the resolution with its date.

## 9. Confirm

Reply with one line per file touched, e.g. `Saved -> concepts/retry-with-backoff.md`. Do not paste the note.
