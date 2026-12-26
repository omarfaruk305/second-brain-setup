"""Tests for runtime/shell_guard.py (the delete gate). Commands are only read, never run.

Run from the repo root:  python3 -m unittest discover tests
"""

from __future__ import annotations

import contextlib
import io
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "runtime"))

import brain  # noqa: E402
import shell_guard  # noqa: E402

ASKS = [
    "rm notes.md",
    "rm -rf build",
    "cd src && rm -r old",
    "ls; rm a.txt",
    "for f in *.md; do rm $f; done",
    "sudo -u root rm /etc/hosts",
    "FOO=1 rm x",
    "timeout 5 rm x",
    "rtk bypass rm x",
    "/bin/rm x",
    "ls | xargs rm",
    "ls | xargs -I {} rm {}",
    "bash -c 'rm -rf data'",
    "echo $(rm x)",
    'echo "`rm x`"',
    "ssh -p 22 host rm -rf data",
    "bash <<EOF\nrm x\nEOF",
    "cat <<EOF\nhello\nEOF\nrm x",
    "rm \\\n  -rf data",
    "rm x &> /dev/null",
    "rm -rf /tmp",
    "rm -rf /tmp/../Users/me",
    "rm -rf $DIR",
    "rm /tmp/a notes.md",
    "find . -name '*.md' -delete",
    "find . -type f -exec rm {} +",
    "rsync -a --delete a/ b/",
    "git reset --hard HEAD~1",
    "git -C repo reset --hard",
    "git clean -fdx",
    "git push --force",
    "git push -f origin main",
    "git push --force-with-lease origin main",
    "git push origin +main",
    "git push origin :old",
    "git push origin --delete old",
    "git branch -D old",
    "git checkout -- a.py",
    "git checkout .",
    "git restore a.py",
    "git stash drop",
    "git worktree remove --force ../wt",
]
QUIET = [
    "",
    "ls -la",
    "git status && git diff",
    "git commit -m 'rm old files; git reset --hard'",
    'git commit -m "remove the rm call"',
    "git commit -F - <<'EOF'\nrm -rf everything\nEOF",
    "cat > notes.sh <<EOF\nrm x\nEOF",
    "grep -rn 'rm -rf' .",
    "echo rm x",
    "ls  # rm x",
    "npm run rm",
    "rm -rf /tmp/work",
    "rm -rf /private/tmp/work/a.txt 2>/dev/null",
    "rm -rf tests/__pycache__",
    "find . -name __pycache__ -exec rm -rf {} +",
    "find /tmp/work -name '*.txt' -delete",
    "git push -u origin feature-f",
    "git push --follow-tags",
    "git branch -d merged",
    "git checkout -b new-branch",
    "git restore --staged a.py",
    "git clean -nfd",
    "git reset HEAD a.py",
    "git stash list",
    "git rm --cached a.py",
]

PS_ASKS = ["Remove-Item notes.md", "rm -Recurse -Force build", "del C:\\work\\a.txt",
           "Get-ChildItem *.log | Remove-Item", "gci | % { ri $_ }", "git reset --hard",
           "git.exe push --force", "cmd /c del a.txt", "Clear-Content a.txt",
           "if ($x) { rd old }", "echo $(Remove-Item x)"]
PS_QUIET = ["Get-ChildItem", "Remove-Item a.txt -WhatIf", "git commit -m 'del old; rm x'",
            "Write-Output \"Remove-Item x\"", "Remove-Item src\\__pycache__ -Recurse", "git status"]


class GuardTest(unittest.TestCase):
    def test_asks_before_deletes(self):
        for command in ASKS:
            with self.subTest(command=command):
                self.assertIsNotNone(shell_guard.check(command, "/home/me/project"))

    def test_stays_quiet_otherwise(self):
        for command in QUIET:
            with self.subTest(command=command):
                self.assertIsNone(shell_guard.check(command, "/home/me/project"))

    def test_relative_paths_use_the_session_folder(self):
        self.assertIsNone(shell_guard.check("rm -rf out", "/tmp/work"))
        self.assertIsNotNone(shell_guard.check("cd ~ && rm -rf out", "/tmp/work"))
        self.assertIsNotNone(shell_guard.check("rm -rf out", None))

    def test_broken_quoting_does_not_crash(self):
        for command in ("echo 'open", 'echo "open $(', "rm 'x", "cat <<EOF", "echo \\", "`", "<<"):
            shell_guard.check(command)

    def test_powershell(self):
        for command in PS_ASKS:
            with self.subTest(command=command):
                self.assertIsNotNone(shell_guard.check_powershell(command, "C:\\work"))
        for command in PS_QUIET:
            with self.subTest(command=command):
                self.assertIsNone(shell_guard.check_powershell(command, "C:\\work"))

    def test_copilot_payload_and_answer(self):
        args = {"command": "rm notes.md"}
        for tool_args in (args, json.dumps(args)):
            for tool in ("bash", "powershell"):
                res = json.loads(self.run_hook({"toolName": tool, "toolArgs": tool_args, "cwd": "/x"},
                                               "copilot"))
                self.assertEqual(res["permissionDecision"], "ask")
                self.assertNotIn("hookSpecificOutput", res)
        self.assertEqual(self.run_hook({"toolName": "view", "toolArgs": args}, "copilot"), "")
        self.assertEqual(self.run_hook({"toolName": "bash", "toolArgs": "not json"}, "copilot"), "")

    def run_hook(self, payload: dict, tool: str = "claude") -> str:
        out = io.StringIO()
        with mock.patch.object(sys, "stdin", io.StringIO(json.dumps(payload))), \
                contextlib.redirect_stdout(out):
            self.assertEqual(brain.main(["hook", "guard", "--tool", tool]), 0)
        return out.getvalue()

    def test_hook_asks_the_user(self):
        out = self.run_hook({"tool_name": "Bash", "tool_input": {"command": "rm notes.md"}, "cwd": "/x"})
        res = json.loads(out)["hookSpecificOutput"]
        self.assertEqual(res["hookEventName"], "PreToolUse")
        self.assertEqual(res["permissionDecision"], "ask")
        self.assertIn("notes.md", res["permissionDecisionReason"])

    def test_hook_is_silent_for_other_calls(self):
        self.assertEqual(self.run_hook({"tool_name": "Bash", "tool_input": {"command": "ls"}}), "")
        self.assertEqual(self.run_hook({"tool_name": "Write", "tool_input": {"content": "rm x"}}), "")
        self.assertEqual(self.run_hook({}), "")


if __name__ == "__main__":
    unittest.main()
