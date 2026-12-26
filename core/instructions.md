## Second brain

My personal knowledge vault is at `{{VAULT}}`. Knowledge that should outlive this session goes there and nowhere else.

- **Save** with the `brain` skill when I ask ("save this", "remember", "note that", "this is useful", in any language). Also save on your own judgment when something has lasting value: a decision and its reason, a preference or fact I state about myself, a non-obvious solution, a multi-step workflow that worked (as a `How to ...` note), people context, or project status. Confirm each save in one line: `Saved -> <vault-relative path>`.
- **Never** write vault content into the current project or repo. Never save secrets, credentials or code.
- **Consult** the vault with the `brain` skill when I ask about my past decisions, preferences, people, projects or notes ("what do I know about...", "what did we decide...").
- Before a multi-step task that I may have done before, search the vault for `how to <task>` and follow that note if it exists.
- Parked ideas: when I say "I'll use this later" or "idea for...", park it with the `brain` skill (one `Ideas for <topic>` note per topic). Before creative work (design, video, website, writing, a gift), search the vault for `ideas <topic>` and offer the ones that fit in one line.
- When starting substantial work in a project, read `projects/<project>/overview.md` in the vault if it exists. It is the entry page: open only the pages it lists that fit the task. When saving, put details in those pages, not in the overview. The project name is the repo folder name in kebab-case.
- Write notes in English even when we talk in another language. Keep proper names and short quotes in the original, and add original-language key terms to `aliases:`.
- If I say "don't save" (for a message or for the whole session), save nothing.
- Runtime command: `{{BRAIN}}` (see the `brain` skill for subcommands).
