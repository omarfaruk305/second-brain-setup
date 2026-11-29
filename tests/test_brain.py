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


if __name__ == "__main__":
    unittest.main()
