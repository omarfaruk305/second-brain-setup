# SEARCH: answer from the vault

Goal: answer with the fewest notes read. The index plus a targeted search beats reading folders.

## Steps

1. **Search.** Run `{{BRAIN}} search <terms...>`.
   - Use 2-5 key terms: the English terms, plus the user's original-language terms if they asked in another language.
   - Narrow with `--folder projects/<name>` when the question is about one project. If that is thin, open the project's `overview.md` and follow its `## Pages` map to the page that fits.
   - Use `--all` to include `raw/` and `archive/` only when the wiki has no answer.
2. **Use the index if the search is thin.** Read `{{VAULT}}/index.md` (one line per note) to spot pages whose names or summaries fit.
3. **Read at most 5 notes**, the best matches first. If you think you need more, the question is too broad: answer what you can and offer to dig deeper.
4. **Answer** in your own words and cite every claim with its note, e.g. `(from [[projects/my-app/decisions/2026-01-15-db-choice]])`.
   - Mention when a note is `draft` or `deprecated`, or carries a `> [!conflict]`.
   - If notes disagree, say so and show both sides.
5. **No answer?** Say so plainly: "Your vault has nothing on X." Never fill the gap with guesses presented as the user's knowledge.
6. **Refile valuable syntheses.** If your answer combined several notes into something new and reusable, offer to save it as a `concept` page that links back to the notes it was built from.

## Private notes

Notes with `visibility: private` show as `(private)` in the index and in search results. Open one only when the user's question clearly needs it, and do not quote it beyond what the question requires.

## Delegation

If the question spans several notes and your tool supports subagents, delegate to `brain-archivist`. It reads in its own context and returns a short cited answer, which keeps the main conversation small.
