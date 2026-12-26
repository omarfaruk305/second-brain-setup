# Second brain vault

This folder is a personal knowledge vault managed with second-brain-setup ({{VERSION}}). Humans read it, the AI writes it. The full operating rules are in the `brain` skill. This block is a summary for sessions opened inside the vault.

## Structure

| Folder | What goes there |
|---|---|
| `inbox/` | Quick captures that are not sorted yet |
| `raw/` | Original documents. **Immutable:** never edit, move, rename or delete |
| `sources/` | One summary page per raw document or URL |
| `concepts/` | Ideas, patterns, how-tos, parked ideas (`Ideas for <topic>`), learnings that are reusable across projects |
| `entities/` | Tools, services, products, libraries, organizations |
| `people/` | One page per person |
| `projects/<project>/` | `overview.md` (entry page: current state + map of the other pages, under ~80 lines), `topics/` (one subject per page), `history.md` (dated diary), `architecture.md`, `decisions/`, `design/`, `sessions/` |
| `areas/` | Ongoing life areas: health, finance, career, home, learning |
| `me/` | `profile.md` (about me) and `preferences.md` (standing rules + preferences) |
| `archive/` | Stale pages. Pages are moved here, never deleted |
| `_templates/` | One template per note type |

`index.md` is generated from frontmatter and `log.md` is append-only. Neither is edited by hand.

## Rules

1. **Update before create.** Search first (`{{BRAIN}} search <terms>`). One canonical page per topic. Variants become sections, not new pages.
2. **Create with the runtime.** `{{BRAIN}} new <type> "<title>" [--project <name>] --summary "<one sentence>"` gives the right path and frontmatter.
3. **Frontmatter** on every note: `type, created, updated, status, summary, tags, aliases, source, visibility`. Update `updated:` when you change a note. `summary:` is one sentence and feeds the index.
4. **Links** use vault-relative paths without `.md`, for example `[[concepts/rate-limiting]]`. Every note links to at least one other note under `## Related`, with a reason.
5. **No claim without a source.** `source:` says where the knowledge came from: `conversation`, `user`, `raw/<file>`, or a URL.
6. **Contradictions** are never silently overwritten. Add a `> [!conflict]` callout that shows both sides and ask the user.
7. **Deprecate, do not delete.** Set `status: deprecated` and `deprecated_by:`, or move the page to `archive/`.
8. **Privacy.** Never store secrets. Health, finances, relationships and beliefs are stored only on explicit request, with `visibility: private`.
9. **English** for notes. Original-language key terms go in `aliases:`.
10. {{AFTER_WRITE}}
