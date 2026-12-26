"""Tests for runtime/brain.py and runtime/vault_lint.py.

Everything runs in a temporary folder; nothing outside it is touched.
Run from the repo root:  python3 -m unittest discover tests
"""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "runtime"))

import brain  # noqa: E402
import vault_lint  # noqa: E402

TODAY = date.today().isoformat()


def make_vault(tmp: Path) -> Path:
    vault = tmp / "vault"
    shutil.copytree(REPO / "vault-template", vault)
    for p in vault.rglob("*.md"):
        if "_templates" not in p.parts:
            p.write_text(p.read_text(encoding="utf-8").replace("{{date}}", TODAY), encoding="utf-8")
    return vault.resolve()


def lint(vault: Path) -> dict:
    args = vault_lint.build_parser().parse_args([str(vault)])
    args.relaxed_glob = ["inbox/*"]
    args.no_audit = ["raw/*", "_templates/*", "archive/*"]
    v = vault_lint.Vault(str(vault), args.exclude, args.notes, args.no_audit)
    return vault_lint.run(v, args)


def hook_after_write(vault: Path, payload: dict) -> dict:
    strings: list[str] = []
    brain._collect_strings(payload, strings)
    paths = brain.vault_paths(strings, vault, payload.get("cwd"))
    return brain.after_write(vault, paths)


class BrainTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()).resolve()
        self.vault = make_vault(self.tmp)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    # --- new + index

    def test_new_note_and_index(self):
        path = brain.new_note(self.vault, "concept", "Retry with backoff", None,
                              "Retry failed calls with growing delays.", None)
        self.assertEqual(path, self.vault / "concepts" / "retry-with-backoff.md")
        text = path.read_text(encoding="utf-8")
        self.assertIn("summary: Retry failed calls with growing delays.", text)
        self.assertIn(f"created: {TODAY}", text)
        self.assertNotIn("{{", text.split("---", 2)[1])  # frontmatter fully rendered
        self.assertTrue(brain.ensure_index(self.vault))
        index = (self.vault / "index.md").read_text(encoding="utf-8")
        self.assertIn("[[concepts/retry-with-backoff]] - Retry failed calls with growing delays.", index)
        self.assertFalse(brain.ensure_index(self.vault), "second reindex must be a no-op")

    def test_new_refuses_duplicates(self):
        brain.new_note(self.vault, "concept", "Same", None, "x", None)
        with self.assertRaises(SystemExit) as cm:
            brain.new_note(self.vault, "concept", "Same", None, "x", None)
        self.assertEqual(cm.exception.code, 3)

    def test_project_types_need_project(self):
        with self.assertRaises(SystemExit):
            brain.new_note(self.vault, "decision", "Pick a database", None, "x", None)
        path = brain.new_note(self.vault, "decision", "Pick a database", "My App", "Postgres.", None)
        self.assertEqual(path.relative_to(self.vault).as_posix(),
                         f"projects/my-app/decisions/{TODAY}-pick-a-database.md")

    def test_project_overview_path(self):
        path = brain.new_note(self.vault, "project", "My App", None, "A demo app.", None)
        self.assertEqual(path.relative_to(self.vault).as_posix(), "projects/my-app/overview.md")
        brain.ensure_index(self.vault)
        index = (self.vault / "index.md").read_text(encoding="utf-8")
        self.assertIn("### my-app", index)

    def test_private_summary_hidden_in_index(self):
        path = brain.new_note(self.vault, "area", "Health", None, "Blood test results 2026.", None)
        path.write_text(path.read_text(encoding="utf-8").replace(
            "visibility: normal", "visibility: private"), encoding="utf-8")
        brain.ensure_index(self.vault)
        index = (self.vault / "index.md").read_text(encoding="utf-8")
        self.assertIn("[[areas/health]] - (private)", index)
        self.assertNotIn("Blood test", index)

    def test_index_skips_raw_templates_archive(self):
        (self.vault / "raw" / "doc.md").write_text("# raw doc\n", encoding="utf-8")
        (self.vault / "archive" / "old.md").write_text("---\nsummary: old\n---\n", encoding="utf-8")
        brain.ensure_index(self.vault)
        index = (self.vault / "index.md").read_text(encoding="utf-8")
        self.assertNotIn("raw/doc", index)
        self.assertNotIn("archive/old", index)
        self.assertNotIn("_templates", index)

    # --- after-write hook

    def test_after_write_claude_payload_does_not_touch_note(self):
        path = brain.new_note(self.vault, "concept", "Hooks", None, "Hooks run scripts.", None)
        before = path.read_bytes()
        payload = {"hook_event_name": "PostToolUse", "tool_name": "Write",
                   "tool_input": {"file_path": str(path), "content": "irrelevant\ntext"},
                   "cwd": str(self.tmp)}
        res = hook_after_write(self.vault, payload)
        self.assertEqual(path.read_bytes(), before, "the hook must never modify the written note")
        self.assertEqual(res["logged"], ["concepts/hooks.md"])
        self.assertIn("[[concepts/hooks]]", (self.vault / "index.md").read_text(encoding="utf-8"))
        log = (self.vault / "log.md").read_text(encoding="utf-8")
        self.assertIn("| write | `concepts/hooks.md`", log)
        # same note again today: no duplicate log line
        res2 = hook_after_write(self.vault, payload)
        self.assertEqual(res2["logged"], [])
        self.assertEqual((self.vault / "log.md").read_text(encoding="utf-8"), log)

    def test_after_write_warns_on_long_overview(self):
        path = brain.new_note(self.vault, "project", "my-app", None, "An app.", None)
        payload = {"tool_input": {"file_path": str(path)}}
        self.assertEqual(hook_after_write(self.vault, payload)["too_long"], [])
        before = path.read_text(encoding="utf-8") + "".join(
            f"- 2026-01-{i % 28 + 1:02d}: entry {i}\n" for i in range(brain.OVERVIEW_MAX_LINES))
        path.write_text(before, encoding="utf-8")
        res = hook_after_write(self.vault, payload)
        self.assertEqual(len(res["too_long"]), 1)
        self.assertIn("projects/my-app/overview.md", res["too_long"][0])
        self.assertIn("projects/my-app/history.md", res["too_long"][0])
        self.assertEqual(path.read_text(encoding="utf-8"), before, "the hook only warns")

    def test_after_write_warns_on_few_but_huge_overview_lines(self):
        path = brain.new_note(self.vault, "project", "my-app", None, "An app.", None)
        path.write_text(path.read_text(encoding="utf-8") + "- " + "x" * brain.OVERVIEW_MAX_CHARS + "\n",
                        encoding="utf-8")
        self.assertLess(len(path.read_text(encoding="utf-8").splitlines()), brain.OVERVIEW_MAX_LINES)
        res = brain.after_write(self.vault, [path])
        self.assertEqual(len(res["too_long"]), 1)
        self.assertIn("projects/my-app/topics/", res["too_long"][0])

    def test_after_write_warns_until_topic_is_linked(self):
        overview = brain.new_note(self.vault, "project", "my-app", None, "An app.", None)
        topic = brain.new_note(self.vault, "topic", "Sales channels", "my-app", "Fees.", None)
        self.assertEqual(topic, self.vault / "projects" / "my-app" / "topics" / "sales-channels.md")
        res = brain.after_write(self.vault, [topic])
        self.assertEqual(len(res["unlinked"]), 1)
        self.assertIn("projects/my-app/overview.md", res["unlinked"][0])
        base = overview.read_text(encoding="utf-8")
        # a longer name must not count as a link to this page
        overview.write_text(base + "- [[projects/my-app/topics/sales-channels-old]] - x\n", encoding="utf-8")
        self.assertEqual(len(brain.after_write(self.vault, [topic])["unlinked"]), 1)
        for link in ("[[projects/my-app/topics/sales-channels]]",
                     "[[projects/my-app/topics/sales-channels|Channels]]"):
            overview.write_text(base + f"- {link} - fees\n", encoding="utf-8")
            self.assertEqual(brain.after_write(self.vault, [topic])["unlinked"], [], link)

    def test_after_write_unlinked_exemptions(self):
        overview = brain.new_note(self.vault, "project", "my-app", None, "An app.", None)
        notes = [overview,
                 brain.new_note(self.vault, "decision", "Pick a db", "my-app", "Postgres.", None),
                 brain.new_note(self.vault, "session", "Export", "my-app", "Done.", None),
                 brain.new_note(self.vault, "concept", "Backoff", None, "Retry.", None)]
        self.assertEqual(brain.after_write(self.vault, notes)["unlinked"], [])

    def test_after_write_long_history_and_notes(self):
        hist = brain.new_note(self.vault, "history", "my-app history", "my-app", "Diary.", None)
        self.assertEqual(hist, self.vault / "projects" / "my-app" / "history.md")
        note = brain.new_note(self.vault, "concept", "Long idea", None, "Long.", None)
        filler = "".join(f"- line {i}\n" for i in range(brain.NOTE_MAX_LINES))
        for p in (hist, note):
            p.write_text(p.read_text(encoding="utf-8") + filler, encoding="utf-8")
        res = brain.after_write(self.vault, [hist, note])
        self.assertEqual(len(res["too_long"]), 1, "history.md is exempt")
        self.assertIn("concepts/long-idea.md", res["too_long"][0])

    def test_hook_after_write_prints_additional_context_for_claude(self):
        import contextlib, io
        from unittest import mock
        path = brain.new_note(self.vault, "project", "my-app", None, "An app.", None)
        path.write_text(path.read_text(encoding="utf-8") + "- x\n" * 200, encoding="utf-8")
        payload = json.dumps({"tool_input": {"file_path": str(path)}})
        for tool, expect in (("claude", True), ("copilot", False)):
            out = io.StringIO()
            argv = ["--vault", str(self.vault), "hook", "after-write", "--tool", tool]
            with mock.patch("sys.stdin", io.StringIO(payload)), contextlib.redirect_stdout(out):
                self.assertEqual(brain.main(argv), 0)
            if expect:
                ctx = json.loads(out.getvalue())["hookSpecificOutput"]
                self.assertEqual(ctx["hookEventName"], "PostToolUse")
                self.assertIn("overview.md", ctx["additionalContext"])
            else:
                self.assertEqual(out.getvalue(), "")

    def test_after_write_json_string_arguments(self):
        path = brain.new_note(self.vault, "entity", "Postgres", None, "A database.", None)
        payload = {"toolName": "edit", "toolArgs": json.dumps({"path": str(path)})}
        res = hook_after_write(self.vault, payload)
        self.assertEqual(res["logged"], ["entities/postgres.md"])

    def test_after_write_relative_path_uses_cwd(self):
        path = brain.new_note(self.vault, "entity", "Redis", None, "A cache.", None)
        payload = {"tool_input": {"file_path": "entities/redis.md"}, "cwd": str(self.vault)}
        res = hook_after_write(self.vault, payload)
        self.assertEqual(res["logged"], ["entities/redis.md"])
        self.assertTrue(path.exists())

    def test_paths_outside_vault_ignored(self):
        outside = self.tmp / "project" / "README.md"
        outside.parent.mkdir()
        outside.write_text("# project\n", encoding="utf-8")
        payload = {"tool_input": {"file_path": str(outside)}, "cwd": str(outside.parent)}
        strings: list[str] = []
        brain._collect_strings(payload, strings)
        self.assertEqual(brain.vault_paths(strings, self.vault, payload["cwd"]), [])

    def test_index_and_log_writes_are_not_logged(self):
        payload = {"tool_input": {"file_path": str(self.vault / "index.md")}}
        res = hook_after_write(self.vault, payload)
        self.assertEqual(res["logged"], [])

    # --- search

    def test_search_frontmatter_weight_and_accent_folding(self):
        a = brain.new_note(self.vault, "concept", "Coffee shops", None, "Places to work from.", None)
        a.write_text(a.read_text(encoding="utf-8").replace("aliases: []", "aliases: [caf\u00e9]"),
                     encoding="utf-8")
        brain.new_note(self.vault, "concept", "Unrelated", None, "Nothing here.", None)
        results = brain.search(self.vault, ["cafe"])
        self.assertEqual([r["path"] for r in results], ["concepts/coffee-shops.md"])

    def test_fold_handles_dotless_i(self):
        self.assertEqual(brain.fold("\u0131\u0130"), "ii")
        self.assertEqual(brain.fold("Caf\u00e9"), "cafe")

    def test_search_hides_private_snippets(self):
        p = brain.new_note(self.vault, "area", "Finance", None, "Budget notes.", None)
        p.write_text(p.read_text(encoding="utf-8").replace("visibility: normal", "visibility: private")
                     + "\nbudget secret line\n", encoding="utf-8")
        results = brain.search(self.vault, ["budget"])
        self.assertEqual(results[0]["summary"], "(private)")
        self.assertEqual(results[0]["snippets"], [])

    def test_search_excludes_raw_unless_all(self):
        (self.vault / "raw" / "spec.md").write_text("zebra protocol\n", encoding="utf-8")
        self.assertEqual(brain.search(self.vault, ["zebra"]), [])
        self.assertEqual(len(brain.search(self.vault, ["zebra"], include_all=True)), 1)

    # --- session context

    def test_session_context_includes_project_and_rules(self):
        brain.new_note(self.vault, "project", "My App", None, "A demo app.", None)
        prefs = self.vault / "me" / "preferences.md"
        prefs.write_text(prefs.read_text(encoding="utf-8").replace(
            "## Rules\n", "## Rules\n- **rule:** answer briefly **why:** saves time\n"), encoding="utf-8")
        cwd = self.tmp / "my-app"
        cwd.mkdir()
        text = brain.session_context(self.vault, str(cwd))
        self.assertIn("projects/my-app/overview.md - A demo app.", text)
        self.assertIn("answer briefly", text)
        self.assertLessEqual(len(text), brain.CONTEXT_BUDGET)

    def test_session_context_unknown_project(self):
        cwd = self.tmp / "other-repo"
        cwd.mkdir()
        text = brain.session_context(self.vault, str(cwd))
        self.assertIn("No vault page yet for project 'other-repo'", text)

    def test_rules_section_ignores_template_comments(self):
        self.assertEqual(brain.rules_section(self.vault / "me" / "preferences.md"), "")

    # --- save reminder (Stop hook)

    def write_transcript(self, prompts: int) -> Path:
        path = self.tmp / "transcript.jsonl"
        lines = []
        for i in range(prompts):
            lines.append(json.dumps({"type": "user", "message": {"content": f"prompt {i}"}}))
            lines.append(json.dumps({"type": "user", "message": {"content": [
                {"type": "tool_result", "content": "ok"}]}}))  # not a real prompt
            lines.append(json.dumps({"type": "assistant", "message": {"content": "answer"}}))
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return path

    def test_count_user_prompts_skips_tool_results(self):
        self.assertEqual(brain.count_user_prompts(self.write_transcript(5)), 5)
        self.assertEqual(brain.count_user_prompts(self.tmp / "missing.jsonl"), 0)

    def test_stop_nudge_is_throttled(self):
        state = self.tmp / "state" / "nudge.json"
        payload = {"session_id": "s1", "transcript_path": str(self.write_transcript(brain.NUDGE_FIRST - 1))}
        self.assertIsNone(brain.stop_nudge(payload, state), "too early")
        self.write_transcript(brain.NUDGE_FIRST)
        self.assertIn("brain skill", brain.stop_nudge(payload, state))
        self.assertIsNone(brain.stop_nudge(payload, state), "only once at this count")
        self.write_transcript(brain.NUDGE_FIRST + brain.NUDGE_EVERY - 1)
        self.assertIsNone(brain.stop_nudge(payload, state))
        self.write_transcript(brain.NUDGE_FIRST + brain.NUDGE_EVERY)
        self.assertIsNotNone(brain.stop_nudge(payload, state))

    def test_stop_nudge_never_loops_or_guesses(self):
        state = self.tmp / "state" / "nudge.json"
        transcript = str(self.write_transcript(50))
        self.assertIsNone(brain.stop_nudge(
            {"session_id": "s1", "transcript_path": transcript, "stop_hook_active": True}, state))
        self.assertIsNone(brain.stop_nudge({"session_id": "s1"}, state))
        self.assertIsNone(brain.stop_nudge({"transcript_path": transcript}, state))
        self.assertFalse(state.exists())

    # --- lint

    def test_fresh_vault_lints_clean(self):
        r = lint(self.vault)
        self.assertEqual(r["broken"], [])
        self.assertEqual(r["frontmatter_violations"], [])
        self.assertEqual(r["orphans"], [])
        self.assertEqual(r["bad_sources"], [])

    def test_lint_requires_summary(self):
        brain.new_note(self.vault, "concept", "No summary", None, "", None)
        r = lint(self.vault)
        self.assertIn(("concepts/no-summary.md", ["summary"]), r["frontmatter_violations"])

    def test_lint_flags_invented_source(self):
        brain.new_note(self.vault, "source", "Some paper", None, "A paper.", "raw/missing.pdf")
        r = lint(self.vault)
        self.assertIn(("sources/some-paper.md", "raw/missing.pdf"), r["bad_sources"])

    def test_index_links_do_not_hide_orphans(self):
        brain.new_note(self.vault, "concept", "Lonely", None, "No links.", None)
        brain.ensure_index(self.vault)
        r = lint(self.vault)
        self.assertIn("concepts/lonely.md", r["orphans"])

    # --- todo

    def test_todo_lists_open_items_grouped(self):
        (self.vault / "projects" / "my-app").mkdir(parents=True, exist_ok=True)
        (self.vault / "projects" / "my-app" / "overview.md").write_text(
            "---\ntype: project\nstatus: active\nsummary: x\n---\n# My app\n"
            "- [ ] ship v2\n- [x] done thing\n  * [ ] nested item\n1. [ ] numbered\n"
            "```\n- [ ] in a code fence\n```\n<!--\n- [ ] in a comment\n-->\n", encoding="utf-8")
        (self.vault / "inbox" / "idea.md").write_text("# Idea\n- [ ] look at this\n", encoding="utf-8")
        (self.vault / "concepts" / "old.md").write_text(
            "---\nstatus: deprecated\n---\n- [ ] stale\n", encoding="utf-8")
        (self.vault / "raw" / "dump.md").write_text("- [ ] raw is ignored\n", encoding="utf-8")
        (self.vault / "areas" / "health.md").write_text(
            "---\nvisibility: private\n---\n- [ ] see doctor\n", encoding="utf-8")
        res = brain.open_items(self.vault)
        got = [(it["group"], it["text"]) for it in res["items"]]
        self.assertEqual(got, [("inbox", "look at this"), ("projects/my-app", "ship v2"),
                               ("projects/my-app", "nested item"), ("projects/my-app", "numbered")])
        self.assertEqual(res["private_hidden"], 1)
        self.assertEqual(res["items"][1]["line"], 7)
        res = brain.open_items(self.vault, include_private=True)
        self.assertIn(("areas/health", "see doctor"), [(it["group"], it["text"]) for it in res["items"]])
        only = brain.open_items(self.vault, folder="projects/my-app")
        self.assertEqual(len(only["items"]), 3)
        text = brain.format_todo(res)
        self.assertEqual(text.splitlines()[0], "5 open item(s) in 3 note(s)")
        self.assertIn("  [ ] ship v2   (projects/my-app/overview.md:7)", text)

    def test_todo_skips_project_history(self):
        project = self.vault / "projects" / "my-app"
        project.mkdir(parents=True, exist_ok=True)
        (project / "history.md").write_text("# History\n- [ ] old copy\n", encoding="utf-8")
        (project / "overview.md").write_text("# My app\n- [ ] live item\n", encoding="utf-8")
        self.assertEqual([it["text"] for it in brain.open_items(self.vault)["items"]], ["live item"])

    def test_todo_empty_vault(self):
        self.assertEqual(brain.format_todo(brain.open_items(self.vault)), "No open items.")

    # --- youtube transcript helpers (no network; yt-dlp is never called)

    def test_youtube_id_accepts_only_youtube_hosts(self):
        ok = ["https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=10s", "https://youtu.be/dQw4w9WgXcQ?si=x",
              "youtu.be/dQw4w9WgXcQ", "https://m.youtube.com/shorts/dQw4w9WgXcQ",
              "https://www.youtube.com/live/dQw4w9WgXcQ", "https://music.youtube.com/watch?v=dQw4w9WgXcQ"]
        for url in ok:
            self.assertEqual(brain.youtube_id(url), "dQw4w9WgXcQ", url)
        bad = ["https://notyoutube.com/watch?v=dQw4w9WgXcQ", "https://evil.com/youtu.be/dQw4w9WgXcQ",
               "file:///etc/passwd", "https://www.youtube.com/watch?v=short", "--exec=rm",
               "https://www.youtube.com/playlist?list=PL123"]
        for url in bad:
            self.assertIsNone(brain.youtube_id(url), url)

    def test_caption_track_prefers_spoken_language(self):
        auto = {"en": [1], "nl": [1], "tr-orig": [1], "tr": [1]}
        self.assertEqual(brain.pick_caption_track({"automatic_captions": auto}), ("tr-orig", "auto"))
        info = {"language": "tr", "subtitles": {"en": [1], "tr": [1]}, "automatic_captions": auto}
        self.assertEqual(brain.pick_caption_track(info), ("tr", "manual"))
        info = {"language": "nl", "subtitles": {"en": [1]}, "automatic_captions": {"nl": [1], "en": [1]}}
        self.assertEqual(brain.pick_caption_track(info), ("nl", "auto"))
        self.assertEqual(brain.pick_caption_track({"subtitles": {"live_chat": [1]}}), None)

    def test_caption_track_ignores_auto_dub_language(self):
        # Auto-dubbed video: metadata says "en" (the dub) and en-orig transcribes the dub.
        info = {"language": "en", "subtitles": {"tr": [1]},
                "automatic_captions": {"en-orig": [1], "tr-orig": [1], "en": [1]},
                "formats": [{"acodec": "opus", "language": "en-US", "format_note": "American English - dubbed-auto (default)"},
                            {"acodec": "opus", "language": "tr", "format_note": "Turkish original (default), medium"},
                            {"acodec": "none", "language": "en", "format_note": "1080p"}]}
        self.assertEqual(brain.spoken_language(info), "tr")
        self.assertEqual(brain.pick_caption_track(info), ("tr", "manual"))
        del info["subtitles"]
        self.assertEqual(brain.pick_caption_track(info), ("tr-orig", "auto"))

    def test_json3_to_timestamped_paragraphs(self):
        data = {"events": [
            {"tStartMs": 0, "dDurationMs": 9000},
            {"tStartMs": 500, "segs": [{"utf8": "Hello"}, {"utf8": " world"}]},
            {"tStartMs": 900, "aAppend": 1, "segs": [{"utf8": "\n"}]},
            {"tStartMs": 1000, "segs": [{"utf8": "Hello world"}]},
            {"tStartMs": 30000, "segs": [{"utf8": "line\ntwo"}]},
            {"tStartMs": 3725000, "segs": [{"utf8": "late"}]},
        ]}
        segs = brain.json3_segments(data)
        self.assertEqual(segs, [(500, "Hello world"), (30000, "line two"), (3725000, "late")])
        self.assertEqual(brain.transcript_paragraphs(segs, 60),
                         ["[0:00] Hello world line two", "[1:02:05] late"])

    def test_transcript_without_ytdlp_fails_cleanly(self):
        orig = brain.find_ytdlp
        brain.find_ytdlp = lambda: None
        try:
            with self.assertRaises(brain.TranscriptError) as cm:
                brain.fetch_transcript("https://youtu.be/dQw4w9WgXcQ")
            self.assertEqual(cm.exception.code, 3)
            with self.assertRaises(brain.TranscriptError) as cm:
                brain.fetch_transcript("https://example.com/video")
            self.assertEqual(cm.exception.code, 2)
        finally:
            brain.find_ytdlp = orig


if __name__ == "__main__":
    unittest.main()
