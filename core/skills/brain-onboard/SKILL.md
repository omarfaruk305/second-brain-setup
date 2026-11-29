---
name: brain-onboard
description: First-run setup of the second-brain vault's "me" pages (profile, preferences, projects, life areas) through a short interview. At the end it offers to import what other AI apps know (brain-import). Use only when the user asks, e.g. "set up my profile", "onboard me", "interview me for my vault". Never start it on your own.
---

# Brain onboard

- **Vault:** `{{VAULT}}`
- **Runtime:** `{{BRAIN}}`

Follow the `brain` skill's rules for every write: English notes, frontmatter, links, and privacy.

## Part 1: Interview (5-10 minutes)

1. Read `me/profile.md` and `me/preferences.md`. Do not ask about what is already there.
2. Ask a few questions at a time, never all at once. Skipping a question is always fine.
   - **About you:** name, location or time zone, languages.
   - **Work:** role, company or field, main responsibilities, current projects.
   - **Personal:** interests, ongoing goals, life areas you want to track (health, finance, learning...).
   - **Working style:** how you like answers (short or detailed, language), tools you use, things the AI should always or never do.
3. Write the answers to the right places:
   - Facts go to `me/profile.md`, with `source: user`.
   - Working-style items go to `me/preferences.md`. Hard rules go under `## Rules` as `- **rule:** ... **why:** ...`; softer items go under `## Preferences`.
   - Projects get `{{BRAIN}} new project "<name>" --summary "..."`.
   - Life areas get `{{BRAIN}} new area "<area>" --summary "..."`.
4. Show the list of files written, one line each.

## Part 2: Offer an import (optional)

Other AI apps may already know a lot about the user. At the end of the interview, ask once:

> Other AI apps you use (ChatGPT, Gemini, Claude.ai...) may already know a lot about you. Want to pull that in, so you don't have to repeat yourself?

If yes, follow the `brain-import` skill. If no, stop here.
