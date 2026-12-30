"""End-to-end tests for install.py against a fake HOME in a temporary folder.

These tests never touch your real home folder. A guard checks that your real
~/.claude/settings.json, ~/.claude/CLAUDE.md, ~/.copilot and ~/.second-brain look
exactly the same before and after the run.

Run from the repo root:  python3 -m unittest discover tests
"""

from __future__ import annotations

import contextlib
import hashlib
import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

import install  # noqa: E402
from adapters.common import MARK_START  # noqa: E402

REAL_HOME = Path.home()
# Only what the installer writes. (Copilot keeps logs/session state in ~/.copilot,
# so guarding the whole folder would report false alarms while Copilot is running.)
GUARDED = [
    REAL_HOME / ".claude" / "settings.json",
    REAL_HOME / ".claude" / "CLAUDE.md",
    REAL_HOME / ".claude" / "skills",
    REAL_HOME / ".claude" / "agents",
    REAL_HOME / ".copilot" / "copilot-instructions.md",
    REAL_HOME / ".copilot" / "skills",
    REAL_HOME / ".copilot" / "agents",
    REAL_HOME / ".copilot" / "hooks",
    REAL_HOME / ".second-brain",
]
_SNAPSHOT: dict = {}


def _snapshot() -> dict:
    snap = {}
    for p in GUARDED:
        if p.is_file():
            snap[str(p)] = hashlib.sha256(p.read_bytes()).hexdigest()
        elif p.is_dir():
            snap[str(p)] = sorted(str(c.relative_to(p)) for c in p.rglob("*"))
        else:
            snap[str(p)] = None
    return snap


def setUpModule():
    _SNAPSHOT.update(_snapshot())


def tearDownModule():
    after = _snapshot()
    if after != _SNAPSHOT:
        raise AssertionError("The real home folder changed during the tests! "
                             f"before={_SNAPSHOT} after={after}")


SEED_SETTINGS = {
    "model": "opus",
    "permissions": {"allow": ["Bash(ls:*)"]},
    "hooks": {"Stop": [{"hooks": [{"type": "command", "command": "echo done"}]}]},
}
SEED_CLAUDE_MD = "# My global rules\n\nBe concise.\n"


def tree(root: Path) -> dict:
    return {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(root.rglob("*")) if p.is_file()}


class InstallTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()).resolve()
        self.home = self.tmp / "home"
        (self.home / ".claude").mkdir(parents=True)
        self.settings = self.home / ".claude" / "settings.json"
        self.settings.write_text(json.dumps(SEED_SETTINGS, indent=2), encoding="utf-8")
        self.claude_md = self.home / ".claude" / "CLAUDE.md"
        self.claude_md.write_text(SEED_CLAUDE_MD, encoding="utf-8")
        self.vault = self.tmp / "vault"

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_install(self, *extra: str, vault: bool = True) -> int:
        argv = ["--home", str(self.home), "--yes"]
        if vault:
            argv += ["--vault", str(self.vault), "--tools", "claude,copilot", "--no-git"]
        argv += list(extra)
        with contextlib.redirect_stdout(io.StringIO()):
            return install.main(argv)

    def settings_data(self) -> dict:
        return json.loads(self.settings.read_text(encoding="utf-8"))

    @staticmethod
    def our_hooks(data: dict, event: str) -> list:
        return [h for g in data.get("hooks", {}).get(event, []) for h in g.get("hooks", [])
                if "brain.py" in h.get("command", "")]

    # --- install

    def test_install_writes_everything(self):
        self.assertEqual(self.run_install(), 0)
        bh = self.home / ".second-brain"
        for p in ("bin/brain.py", "bin/vault_lint.py", "bin/shell_guard.py", "config.json", "manifest.json"):
            self.assertTrue((bh / p).is_file(), p)
        cfg = json.loads((bh / "config.json").read_text(encoding="utf-8"))
        self.assertEqual(cfg["vault"], str(self.vault))
        self.assertEqual(cfg["tools"], ["claude", "copilot"])

        # Claude side
        skill = self.home / ".claude" / "skills" / "brain" / "SKILL.md"
        text = skill.read_text(encoding="utf-8")
        self.assertIn(str(self.vault), text)
        self.assertNotRegex(text, r"\{\{[A-Z_]+\}\}")
        scribe = (self.home / ".claude" / "agents" / "brain-scribe.md").read_text(encoding="utf-8")
        self.assertIn("model: haiku", scribe)
        self.assertIn("tools: Read, Grep, Glob, Write, Edit, Bash", scribe)
        claude_md = self.claude_md.read_text(encoding="utf-8")
        self.assertTrue(claude_md.startswith(SEED_CLAUDE_MD.rstrip()))
        self.assertEqual(claude_md.count(MARK_START), 1)
        data = self.settings_data()
        self.assertEqual(data["model"], "opus")
        self.assertIn("Bash(ls:*)", data["permissions"]["allow"])
        self.assertEqual(data["hooks"]["Stop"], SEED_SETTINGS["hooks"]["Stop"])
        self.assertEqual(len(self.our_hooks(data, "SessionStart")), 1)
        self.assertEqual(len(self.our_hooks(data, "PostToolUse")), 1)
        self.assertIn(str(self.vault), data["permissions"]["additionalDirectories"])

        # Copilot side: generic, no Claude paths
        cop = self.home / ".copilot"
        self.assertIn(MARK_START, (cop / "copilot-instructions.md").read_text(encoding="utf-8"))
        self.assertTrue((cop / "skills" / "brain" / "SKILL.md").is_file())
        self.assertTrue((cop / "agents" / "brain-archivist.agent.md").is_file())
        hooks = json.loads((cop / "hooks" / "second-brain.json").read_text(encoding="utf-8"))
        self.assertEqual(hooks["version"], 1)
        self.assertIn("sessionStart", hooks["hooks"])
        for p in cop.rglob("*"):
            if p.is_file():
                self.assertNotIn(".claude", p.read_text(encoding="utf-8"), str(p))

        # Vault
        self.assertTrue((self.vault / "index.md").is_file())
        self.assertIn("[[me/profile]]", (self.vault / "index.md").read_text(encoding="utf-8"))
        self.assertNotIn("{{date}}", (self.vault / "me" / "profile.md").read_text(encoding="utf-8"))
        self.assertIn("{{date}}", (self.vault / "_templates" / "concept.md").read_text(encoding="utf-8"))
        self.assertIn(MARK_START, (self.vault / "AGENTS.md").read_text(encoding="utf-8"))

    def test_rendered_frontmatter_descriptions_are_safe_yaml(self):
        self.run_install()
        for skill in (self.home / ".claude" / "skills").glob("*/SKILL.md"):
            desc = [ln for ln in skill.read_text(encoding="utf-8").splitlines()
                    if ln.startswith("description:")][0]
            self.assertNotIn(": ", desc[len("description: "):], f"{skill}: ': ' breaks plain YAML")
            self.assertLessEqual(len(desc) - len("description: "), 1024, f"{skill}: description too long")

    def test_import_skill_installed_for_both_tools(self):
        self.run_install()
        for base in (self.home / ".claude", self.home / ".copilot"):
            text = (base / "skills" / "brain-import" / "SKILL.md").read_text(encoding="utf-8")
            self.assertIn(str(self.vault), text)
            self.assertIn("## Prompt templates", text)
            self.assertNotRegex(text, r"\{\{[A-Z_]+\}\}")
        onboard = (self.home / ".claude" / "skills" / "brain-onboard" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("brain-import", onboard)

    def test_todo_is_allowed_and_howto_rule_is_always_on(self):
        self.run_install()
        allow = self.settings_data()["permissions"]["allow"]
        self.assertTrue(any(r.endswith(" todo:*)") for r in allow), allow)
        for path in (self.claude_md, self.home / ".copilot" / "copilot-instructions.md"):
            self.assertIn("how to <task>", path.read_text(encoding="utf-8"))

    def test_youtube_skill_is_claude_only(self):
        self.run_install()
        skill = self.home / ".claude" / "skills" / "brain-youtube" / "SKILL.md"
        text = skill.read_text(encoding="utf-8")
        self.assertIn("transcript", text)
        self.assertNotIn("adapters:", text)
        self.assertNotRegex(text, r"\{\{[A-Z_]+\}\}")
        self.assertFalse((self.home / ".copilot" / "skills" / "brain-youtube").exists())
        self.assertTrue((self.home / ".copilot" / "skills" / "brain" / "SKILL.md").is_file())

    def test_video_skill_is_claude_only(self):
        self.run_install()
        text = (self.home / ".claude" / "skills" / "brain-video" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("video-style.md", text)
        self.assertIn("The client wins", text)
        self.assertNotIn("adapters:", text)
        self.assertNotRegex(text, r"\{\{[A-Z_]+\}\}")
        self.assertFalse((self.home / ".copilot" / "skills" / "brain-video").exists())

    def test_install_is_idempotent(self):
        self.run_install()
        first = tree(self.home / ".claude") | tree(self.home / ".copilot")
        self.run_install()
        data = self.settings_data()
        self.assertEqual(len(self.our_hooks(data, "SessionStart")), 1)
        self.assertEqual(len(self.our_hooks(data, "PostToolUse")), 1)
        allow = data["permissions"]["allow"]
        self.assertEqual(len(allow), len(set(allow)))
        self.assertEqual(self.claude_md.read_text(encoding="utf-8").count(MARK_START), 1)
        second = tree(self.home / ".claude") | tree(self.home / ".copilot")
        self.assertEqual({k: v for k, v in first.items() if ".bak-second-brain-" not in k},
                         {k: v for k, v in second.items() if ".bak-second-brain-" not in k})

    def test_dry_run_changes_nothing(self):
        before = tree(self.home)
        self.assertEqual(self.run_install("--dry-run"), 0)
        self.assertEqual(tree(self.home), before)
        self.assertFalse(self.vault.exists())

    def test_existing_vault_notes_are_never_overwritten(self):
        (self.vault / "me").mkdir(parents=True)
        mine = self.vault / "me" / "profile.md"
        mine.write_text("# my own profile\n", encoding="utf-8")
        self.run_install()
        self.assertEqual(mine.read_text(encoding="utf-8"), "# my own profile\n")
        self.assertTrue((self.vault / "concepts").is_dir())
        self.assertTrue((self.vault / "_templates" / "decision.md").is_file())

    # --- update

    def test_update_keeps_local_edits(self):
        self.run_install()
        skill = self.home / ".claude" / "skills" / "brain" / "SKILL.md"
        skill.write_text(skill.read_text(encoding="utf-8") + "\nmy edit\n", encoding="utf-8")
        self.assertEqual(self.run_install("--update", vault=False), 0)
        self.assertIn("my edit", skill.read_text(encoding="utf-8"))

    def test_unmanaged_existing_file_is_not_replaced(self):
        skill = self.home / ".claude" / "skills" / "brain" / "SKILL.md"
        skill.parent.mkdir(parents=True)
        skill.write_text("mine\n", encoding="utf-8")
        self.run_install()
        self.assertEqual(skill.read_text(encoding="utf-8"), "mine\n")

    def test_update_hooks_off_removes_hooks(self):
        self.run_install()
        self.assertEqual(self.run_install("--update", "--no-hooks", vault=False), 0)
        data = self.settings_data()
        self.assertEqual(self.our_hooks(data, "SessionStart"), [])
        self.assertEqual(self.our_hooks(data, "PostToolUse"), [])
        self.assertEqual(data["hooks"]["Stop"], SEED_SETTINGS["hooks"]["Stop"])
        self.assertFalse((self.home / ".copilot" / "hooks" / "second-brain.json").exists())
        skill = (self.home / ".claude" / "skills" / "brain" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("after-write <path>", skill)

    def test_update_dropping_a_tool_removes_its_files(self):
        self.run_install()
        self.assertEqual(self.run_install("--update", "--tools", "claude", vault=False), 0)
        self.assertFalse((self.home / ".copilot" / "skills" / "brain").exists())
        self.assertFalse((self.home / ".copilot" / "copilot-instructions.md").exists())
        self.assertTrue((self.home / ".claude" / "skills" / "brain" / "SKILL.md").is_file())

    def test_save_reminder_is_opt_in(self):
        self.run_install()
        self.assertEqual(self.our_hooks(self.settings_data(), "Stop"), [])  # off by default
        self.assertEqual(self.run_install("--update", "--nudge", vault=False), 0)
        data = self.settings_data()
        stop = self.our_hooks(data, "Stop")
        self.assertEqual(len(stop), 1)
        self.assertIn("hook stop", stop[0]["command"])
        self.assertIn(SEED_SETTINGS["hooks"]["Stop"][0], data["hooks"]["Stop"])  # user's hook kept
        cfg = json.loads((self.home / ".second-brain" / "config.json").read_text(encoding="utf-8"))
        self.assertTrue(cfg["nudge"])
        self.assertEqual(self.run_install("--update", vault=False), 0)  # remembered
        self.assertEqual(len(self.our_hooks(self.settings_data(), "Stop")), 1)
        self.assertEqual(self.run_install("--update", "--no-nudge", vault=False), 0)
        data = self.settings_data()
        self.assertEqual(self.our_hooks(data, "Stop"), [])
        self.assertEqual(data["hooks"]["Stop"], SEED_SETTINGS["hooks"]["Stop"])

    def test_save_reminder_needs_hooks(self):
        self.run_install("--nudge", "--no-hooks")
        self.assertEqual(self.our_hooks(self.settings_data(), "Stop"), [])

    def test_delete_gate_is_opt_in(self):
        self.run_install()
        self.assertEqual(self.our_hooks(self.settings_data(), "PreToolUse"), [])  # off by default
        self.assertEqual(self.run_install("--update", "--guard", vault=False), 0)
        gate = self.our_hooks(self.settings_data(), "PreToolUse")
        self.assertEqual(len(gate), 1)
        self.assertIn("hook guard", gate[0]["command"])
        copilot = self.home / ".copilot" / "hooks" / "second-brain.json"
        entry = json.loads(copilot.read_text(encoding="utf-8"))["hooks"]["preToolUse"][0]
        self.assertEqual(entry["matcher"], "bash|powershell")
        self.assertTrue(entry["bash"].endswith("|| exit 0"))  # a broken gate must not block work
        self.assertTrue(entry["powershell"].endswith("; exit 0"))
        self.assertEqual(self.run_install("--update", vault=False), 0)  # remembered
        self.assertEqual(len(self.our_hooks(self.settings_data(), "PreToolUse")), 1)
        self.assertEqual(self.run_install("--update", "--no-guard", vault=False), 0)
        self.assertNotIn("PreToolUse", self.settings_data()["hooks"])
        self.assertNotIn("preToolUse", copilot.read_text(encoding="utf-8"))

    def test_update_asks_about_the_delete_gate_once(self):
        self.run_install()
        config = self.home / ".second-brain" / "config.json"
        cfg = json.loads(config.read_text(encoding="utf-8"))
        del cfg["guard"]  # an install from before the delete gate existed
        config.write_text(json.dumps(cfg), encoding="utf-8")
        with mock.patch.object(sys, "stdin", mock.Mock(isatty=lambda: True)), \
                mock.patch("builtins.input", return_value="y") as asked, \
                contextlib.redirect_stdout(io.StringIO()):
            for _ in range(2):
                self.assertEqual(install.main(["--home", str(self.home), "--update"]), 0)
        self.assertEqual(asked.call_count, 1)
        self.assertEqual(len(self.our_hooks(self.settings_data(), "PreToolUse")), 1)

    def test_delete_gate_folder_is_remembered(self):
        work = self.tmp / "my work"  # the space checks the quoting
        work.mkdir()
        self.assertEqual(self.run_install("--guard", "--guard-root", str(work)), 0)
        copilot = self.home / ".copilot" / "hooks" / "second-brain.json"

        def commands() -> list:
            entry = json.loads(copilot.read_text(encoding="utf-8"))["hooks"]["preToolUse"][0]
            gate = self.our_hooks(self.settings_data(), "PreToolUse")
            self.assertEqual(len(gate), 1)
            return [gate[0]["command"], entry["bash"], entry["powershell"]]

        for _ in range(2):
            for command in commands():
                self.assertIn("--root", command)
                self.assertIn(f"'{work}'", command)
            self.assertEqual(self.run_install("--update", vault=False), 0)  # remembered
        self.assertEqual(self.run_install("--update", "--guard-root", "project", vault=False), 0)
        for command in commands():
            self.assertNotIn("--root", command)

    def test_delete_gate_folder_cannot_be_home_or_missing(self):
        for bad in (self.home, self.tmp, self.tmp / "nope"):
            self.assertEqual(self.run_install("--guard", "--guard-root", str(bad)), 1)
        self.assertEqual(self.settings_data(), SEED_SETTINGS)

    def test_delete_gate_needs_hooks(self):
        self.run_install("--guard", "--no-hooks")
        self.assertEqual(self.our_hooks(self.settings_data(), "PreToolUse"), [])

    # --- uninstall

    def test_uninstall_restores_shared_files(self):
        self.run_install()
        self.assertEqual(self.run_install("--uninstall", vault=False), 0)
        self.assertEqual(self.settings_data(), SEED_SETTINGS)
        self.assertEqual(self.claude_md.read_text(encoding="utf-8"), SEED_CLAUDE_MD)
        self.assertFalse((self.home / ".second-brain").exists())
        self.assertFalse((self.home / ".claude" / "skills" / "brain").exists())
        self.assertFalse((self.home / ".claude" / "agents" / "brain-scribe.md").exists())
        self.assertFalse((self.home / ".copilot" / "skills" / "brain").exists())
        self.assertFalse((self.home / ".copilot" / "copilot-instructions.md").exists())
        # the vault is never touched
        self.assertTrue((self.vault / "me" / "profile.md").is_file())
        self.assertIn(MARK_START, (self.vault / "AGENTS.md").read_text(encoding="utf-8"))

    # --- safety

    def test_vault_inside_setup_repo_is_rejected(self):
        with contextlib.redirect_stdout(io.StringIO()):
            rc = install.main(["--home", str(self.home), "--yes", "--vault", str(REPO / "my-vault"),
                               "--tools", "claude", "--no-git"])
        self.assertEqual(rc, 1)
        self.assertFalse((REPO / "my-vault").exists())

    def test_invalid_settings_json_is_left_alone(self):
        self.settings.write_text("{not json", encoding="utf-8")
        self.assertEqual(self.run_install(), 0)
        self.assertEqual(self.settings.read_text(encoding="utf-8"), "{not json")


if __name__ == "__main__":
    unittest.main()
