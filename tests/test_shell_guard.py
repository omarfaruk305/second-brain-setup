"""Tests for runtime/shell_guard.py (the delete gate). Commands are only read, never run.

Run from the repo root:  python3 -m unittest discover tests
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "runtime"))

import brain  # noqa: E402
import shell_guard  # noqa: E402

ROOT = "/work/project"
# Outside the project, or impossible to tell.
ASKS = [
    "rm ../notes.md",
    "rm -rf /work/other",
    "rm -rf ~/Documents/x",
    "rm -rf $HOME/x",
    'rm -rf "${HOME}/x"',
    "rm -rf .",
    "rm -rf /work/project",
    "rm -rf src/../../other",
    "cd .. && rm -r old",
    "cd /work/other; rm a.txt",
    "cd ~ && rm -rf out",
    "cd - && rm x",
    "D=/work/other; rm -rf $D/x",
    "for f in ../a b; do rm $f; done",
    "sudo -u root rm /etc/hosts",
    "FOO=1 timeout 5 /bin/rm /etc/x",
    "rtk bypass rm ../x",
    "find /work/other -type f | xargs rm",
    "ls .. | xargs -I {} rm {}",
    "bash -c 'rm -rf ../data'",
    "echo $(rm ../x)",
    'echo "`rm ../x`"',
    "ssh -p 22 host rm -rf data",
    "bash <<EOF\nrm ../x\nEOF",
    "cat <<EOF\nhello\nEOF\nrm ../x",
    "rm \\\n  -rf ../data",
    "rm ../x &> /dev/null",
    "rm -rf /tmp",
    "rm -rf /tmp/../Users/me",
    "rm -rf $DIR",
    "rm -rf $(cat list.txt)",
    "rm a.txt ../b.txt",
    "find .. -name '*.md' -delete",
    "find ~ -type f -exec rm {} +",
    "rsync -a --delete a/ ../b/",
    "rsync -a --delete a/ host:b/",
    "git -C ../other reset --hard",
    "cd ../other && git clean -fdx",
    "cd ../other && git push --force",
    "git worktree remove --force ../wt",
]
QUIET = [
    "",
    "ls -la",
    "rm notes.md",
    "rm -rf build src/old",
    "rm -rf /work/project/build",
    "cd src && rm -r old",
    "cd /work/project && rm a.txt",
    "cd src && rm ../a.txt",
    "D=build; rm -rf $D/x",
    "for f in *.md; do rm $f; done",
    "rm -rf src/$NAME",
    'rm -rf "$(pwd)/build"',
    "T=$(mktemp -d); rm -rf $T",
    "ls | xargs rm",
    "find . -name '*.md' -delete",
    "find src -type f -exec rm {} +",
    "bash -c 'rm -rf data'",
    "rsync -a --delete ../a/ b/",
    "git reset --hard HEAD~1",
    "git clean -fdx",
    "git push --force",
    "git branch -D old",
    "git checkout -- a.py",
    "git stash drop",
    "git -C ../other status",
    "git commit -m 'rm ../old; git reset --hard'",
    "git commit -F - <<'EOF'\nrm -rf /everything\nEOF",
    "cat > notes.sh <<EOF\nrm ../x\nEOF",
    "grep -rn 'rm -rf /' .",
    "echo rm ../x",
    "ls  # rm ../x",
    "rm -rf /tmp/work",
    "rm -rf /private/tmp/work/a.txt 2>/dev/null",
    "rm -rf ../other/__pycache__",
    "find .. -name __pycache__ -exec rm -rf {} +",
]

PS_ASKS = ["Remove-Item ..\\notes.md", "del C:\\other\\a.txt", "rm -Recurse -Force $env:TEMP",
           "Get-ChildItem .. | Remove-Item", "gci C:\\other | % { ri $_ }",
           "cd ..; git.exe push --force", "cmd /c del ..\\a.txt", "if ($x) { rd ..\\old }",
           "echo $(Remove-Item ..\\x)", "Set-Location C:\\other; rd old"]
PS_QUIET = ["Get-ChildItem", "Remove-Item notes.md", "del C:\\work\\a.txt", "del c:\\Work\\a.txt",
            "Get-ChildItem *.log | Remove-Item", "gci | % { ri $_ }", "git reset --hard",
            "Remove-Item ..\\a.txt -WhatIf", "git commit -m 'del ..\\old; rm x'",
            "Write-Output \"Remove-Item ..\\x\"", "Remove-Item ..\\src\\__pycache__ -Recurse"]


class GuardTest(unittest.TestCase):
    def test_asks_before_deletes_outside_the_project(self):
        for command in ASKS:
            with self.subTest(command=command):
                self.assertIsNotNone(shell_guard.check(command, ROOT, ROOT))

    def test_stays_quiet_otherwise(self):
        for command in QUIET:
            with self.subTest(command=command):
                self.assertIsNone(shell_guard.check(command, ROOT, ROOT))

    def test_session_folder_outside_the_project(self):
        self.assertIsNotNone(shell_guard.check("rm x", "/work/other", ROOT))
        self.assertIsNone(shell_guard.check("cd /work/project && rm x", "/work/other", ROOT))
        self.assertIsNotNone(shell_guard.check("rm x", ROOT, None))  # no project known
        self.assertIsNotNone(shell_guard.check("rm x", None, ROOT))

    def test_project_root_and_links(self):
        tmp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        project, other = tmp / "project", tmp / "other"
        (project / ".git").mkdir(parents=True)
        (project / "src").mkdir()
        other.mkdir()
        (project / "output").symlink_to(other)
        root = shell_guard.project_root(str(project / "src"))
        self.assertEqual(root, project.as_posix())
        self.assertIsNone(shell_guard.project_root(str(Path.home())))
        self.assertIsNone(shell_guard.project_root("/"))
        with mock.patch.object(shell_guard, "_temp_roots", return_value=[]):
            # a link that leads out of the project: its content is outside, the link itself is not
            self.assertIsNotNone(shell_guard.check("rm -rf output/video.mp4", root, root))
            self.assertIsNone(shell_guard.check("rm output", root, root))
            self.assertIsNone(shell_guard.check("rm -rf src/old", root, root))

    def test_broken_quoting_does_not_crash(self):
        for command in ("echo 'open", 'echo "open $(', "rm 'x", "cat <<EOF", "echo \\", "`", "<<"):
            shell_guard.check(command)

    def test_powershell(self):
        for command in PS_ASKS:
            with self.subTest(command=command):
                self.assertIsNotNone(shell_guard.check_powershell(command, "C:\\work", "C:\\work"))
        for command in PS_QUIET:
            with self.subTest(command=command):
                self.assertIsNone(shell_guard.check_powershell(command, "C:\\work", "C:\\work"))

    def test_copilot_payload_and_answer(self):
        args = {"command": "rm ../notes.md"}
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
        with mock.patch.dict(os.environ), \
                mock.patch.object(sys, "stdin", io.StringIO(json.dumps(payload))), \
                contextlib.redirect_stdout(out):
            os.environ.pop("CLAUDE_PROJECT_DIR", None)
            self.assertEqual(brain.main(["hook", "guard", "--tool", tool]), 0)
        return out.getvalue()

    def test_hook_asks_the_user(self):
        out = self.run_hook({"tool_name": "Bash", "tool_input": {"command": "rm ../notes.md"}, "cwd": "/x"})
        res = json.loads(out)["hookSpecificOutput"]
        self.assertEqual(res["hookEventName"], "PreToolUse")
        self.assertEqual(res["permissionDecision"], "ask")
        self.assertIn("notes.md", res["permissionDecisionReason"])

    def test_chosen_folder_replaces_the_project(self):
        def ask(command: str, root: str | None = "/work"):
            return shell_guard.check_payload(
                {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": ROOT}, root)

        with mock.patch.dict(os.environ, {"CLAUDE_PROJECT_DIR": ROOT}):
            for command in ("rm ../other/x", "rm -rf /work/other", "git -C /work/other reset --hard"):
                self.assertIsNone(ask(command), command)
                self.assertIsNotNone(ask(command, None), command)
            for command in ("rm -rf /work", "rm /elsewhere/x", "rm ~/x", "rm $T/x"):
                self.assertIsNotNone(ask(command), command)
            self.assertIn("outside /work:", ask("rm /elsewhere/x"))
            for wide in ("~", "/"):  # too wide: back to the project
                self.assertIsNotNone(ask("rm ~/x", wide))

    def test_hook_is_silent_for_other_calls(self):
        self.assertEqual(self.run_hook({"tool_name": "Bash", "tool_input": {"command": "ls"}}), "")
        self.assertEqual(self.run_hook({"tool_name": "Bash", "tool_input": {"command": "rm a"}, "cwd": "/x"}), "")
        self.assertEqual(self.run_hook({"tool_name": "Write", "tool_input": {"content": "rm x"}}), "")
        self.assertEqual(self.run_hook({}), "")


if __name__ == "__main__":
    unittest.main()
