# Using your second brain

A short guide for every day. For installing, see [README.md](README.md). For a visual walkthrough, open [docs/tutorial.html](docs/tutorial.html) in your browser.

## Your features

| Feature | Default | How you use it |
|---|---|---|
| **Save on request** | always on | Say "save this", "remember that...", "note this", in any language. You get one line back: `Saved -> <path>`. |
| **Save on the AI's own judgment** | always on | Nothing to do. Decisions with their reason, preferences you state, non-obvious lessons, people context and project status get saved automatically. |
| **Rules from corrections** | always on | Say "always X" or "never Y" and it becomes a rule in `me/preferences.md`, given to every future session. A one-time correction counts for that task only; when you repeat it, the AI offers to make it a rule. |
| **Ask your notes** | always on | Ask "what did we decide about...", "what do I know about...". You get a short answer with the note it came from. |
| **Ingest documents** | always on | Say "ingest this PDF: <path>" or "file this article: <url>". The original goes to `raw/`, a summary to `sources/`, and the lessons to the right pages. |
| **YouTube to vault** | on request | Claude Code only; needs `brew install yt-dlp`. Paste a link: "summarize this video: <link>". You get a summary, timestamped takeaways and action points tied to your projects. Say "save it" to file it (transcript in `raw/`, summary in `sources/`). Videos without captions are not supported yet. |
| **Video notebook** | on request | Claude Code only. Ask for a video as usual. The AI first reads the project's notebook (`topics/video-style.md`, `video-scenes.md`, `video-references.md`), works in the engine your project already uses, shows a preview, and writes your feedback back as lessons. Say "learn from this video" to add one you like. |
| **Parked ideas** | always on | Say "I'll use this later" or "idea for the website: ...". It goes into one note per topic (`concepts/ideas-for-<topic>.md`) and comes back when you start that kind of work. |
| **How-tos from what worked** | always on | After a multi-step task succeeds, the AI saves the steps as `concepts/how-to-<task>.md` (steps, pitfalls, last used). Next time, it searches for that note first, so "do the release again" is enough. Say "save this as a how-to" to force it. |
| **Open items** | always on | Ask "what should I do today?" or "what's open in my-app?". The AI runs `brain.py todo` (every `- [ ]` in the vault except in `history.md`, by project and area) and ranks them. Also: `python3 ~/.second-brain/bin/brain.py todo`. |
| **Project pages** | always on | Each repo gets `projects/<repo>/` in the vault. `overview.md` is a short entry page that lists the others (topics, history, architecture, decisions, design, sessions), so the AI opens only what the task needs. Has an old overview grown too big? Say "split the overview of my-app into topic pages". Your project folders are never written to. |
| **Private notes** | always on | Health, finance and relationships are saved only when you ask, as `visibility: private`: hidden from the index and from search snippets. |
| **Pause saving** | always on | Say "don't save anything this session". |
| **Automatic upkeep** | on | Free scripts keep `index.md` and `log.md` current and give each session a short pointer to the vault and the current project's page. |
| **Save reminder** | off | Claude Code only. After 8 prompts, then at most every 15, the AI checks if anything is worth saving. |
| **Delete gate** | off | Claude Code and Copilot. Before a command that deletes something outside the current project, you get a yes/no question. Deletes inside the project run without one. The installer asks once, also on an update. Change it later with `python3 install.py --update --guard` (or `--no-guard`). To ask only outside a wider folder, such as the one with all your projects, add `--guard-root <folder>`. |
| **Vault history (git)** | on | Local history of your notes. Commit when you like: `git -C ~/second-brain commit -am "notes"`. |
| **Vault review** | on request | Say "review my vault". You get a report of broken links, missing summaries, outdated project statuses and conflicting notes; it fixes only what you approve. |
| **Health check** | on request | Say "is my brain working?" or run `python3 ~/.second-brain/bin/brain.py doctor`. |
| **Profile setup** | on request | Say "set up my profile". A short interview fills in `me/profile.md` and `me/preferences.md`. |
| **Import from other AIs** | on request | Say "import what ChatGPT knows about me", or paste it directly: "here is my ChatGPT memory: ...". Works with any chat app (ChatGPT, Gemini, Claude.ai, Copilot). You choose what comes over; each fact keeps a note of where it came from. |
| **Updates** | on request | Run `./setup.sh` and pick **Update**. Say "check for second-brain updates" to see new ideas in the reference repos. |

To turn a feature on or off: run `./setup.sh`, pick **Install**, and answer again. Your notes are not touched.

## A normal day

1. **Work as usual.** Open Claude Code or Copilot in your project folder. The AI already knows where your vault is.
2. **When something matters, say so.** "save this: the client wants weekly reports on Fridays".
3. **When you decide something, say why.** "Let's use Postgres because we need joins". The reason is what gets saved.
4. **When the AI does something you don't like, correct it.** For a lasting rule, say "always" or "never": "never add comments to every line".
5. **When you forget, ask.** "What did we decide about the database in my-app?"
6. **Once in a while, look at the vault** in Obsidian or any editor. `index.md` lists everything, and `log.md` shows what was saved recently.
7. **Once a month, say "review my vault"**.

## Tips

- **Talk in any language.** Notes are written in English (fewer tokens), and your original words go into `aliases:`, so a search in your language still finds them.
- **Long session?** Before you close it, ask "anything worth saving from this session?". If you use Claude Code, the save reminder can do this for you.
- **Something wrong in a note?** Say "that note is wrong, it should be...". The AI keeps both versions in a `> [!conflict]` box until you confirm which is right.
- **Don't paste secrets.** They are never saved, but it is better not to put them in chats at all.

## When something seems off

| Symptom | Fix |
|---|---|
| The AI doesn't save or doesn't know the vault | Open a **new** session. Say "use the brain skill to save this". Run `brain.py doctor`. |
| `index.md` looks outdated | `python3 ~/.second-brain/bin/brain.py reindex` (always safe) |
| You moved the vault | `python3 install.py --update --vault <new path>` |
| Copilot on the work laptop doesn't pick it up | Work through README, "GitHub Copilot: verify on first run". |
