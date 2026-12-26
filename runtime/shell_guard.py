"""shell_guard.py - spot shell commands that delete work (Python standard library only).

Used by the optional delete gate: `brain.py hook guard`, a pre-tool hook in Claude Code and
GitHub Copilot. When a check returns a reason, the hook answers "ask", so the tool shows the
user a yes/no prompt before the command runs. `check()` reads bash, `check_powershell()`
reads PowerShell (Copilot on Windows).

This catches carelessness, not bad intent. It reads the command line only: a delete inside
a script, `python -c` or an MCP tool is not seen.
"""

from __future__ import annotations

import json
import os
import posixpath
import re

SHELLS = {"bash", "sh", "zsh", "dash", "ksh"}
KEYWORDS = {"then", "do", "else", "elif", "if", "while", "until", "!", "{", "}", "time"}
# Programs that run another program -> their options that take a separate value.
WRAPPERS = {
    "sudo": {"-u", "-g", "-h", "-p", "-C", "-T"},
    "command": set(), "builtin": set(), "exec": {"-a"}, "nohup": set(), "caffeinate": {"-t", "-w"},
    "env": {"-u", "-C", "-S"}, "nice": {"-n"}, "timeout": {"-s", "-k"}, "gtimeout": {"-s", "-k"},
    "xargs": {"-I", "-J", "-L", "-P", "-n", "-s", "-d", "-E", "-R", "-a"},
    "rtk": set(),  # output condenser: `rtk git ...`, `rtk bypass <cmd>`
}
WRAPPER_SUBCOMMANDS = {"rtk": {"bypass", "proxy"}}
SSH_VALUE_OPTIONS = {"-p", "-i", "-l", "-o", "-F", "-J", "-L", "-R", "-D", "-b", "-c", "-E", "-W"}
GIT_VALUE_OPTIONS = {"-C", "-c", "--git-dir", "--work-tree", "--namespace"}
DELETERS = {"rm", "shred", "unlink", "srm"}
PS_DELETERS = {"remove-item", "rm", "ri", "del", "erase", "rd", "rmdir", "clear-content"}
SAFE_NAMES = {"__pycache__", ".DS_Store"}  # always regenerated
MAX_DEPTH = 5
ASSIGNMENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\+?=")


# --- splitting a command line -------------------------------------------------------------

def _closing_paren(text: str, start: int) -> int:
    """Index of the ')' that closes a '$(' whose body starts at `start` (or the text's end)."""
    depth, i, quote = 1, start, ""
    while i < len(text):
        ch = text[i]
        if ch == "\\" and quote != "'":
            i += 2
            continue
        if quote:
            if ch == quote:
                quote = ""
        elif ch in "'\"":
            quote = ch
        elif ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if not depth:
                return i
        i += 1
    return len(text)


def split_commands(text: str) -> tuple[list[list[str]], list[str]]:
    """Return (simple commands as word lists, nested command strings to check as well).

    Nested strings are $(...) and `...` bodies, and here-documents that feed a shell.
    Quoted text, comments, redirect targets and other here-documents are not commands.
    """
    commands: list[list[str]] = []
    nested: list[str] = []
    words: list[str] = []
    word: list[str] | None = None
    heredocs: list[tuple[str, bool, list[str]]] = []  # (delimiter, strip tabs, owner command)
    skip_next = False  # the next word is a redirect target
    i, n = 0, len(text)

    def end_word() -> None:
        nonlocal word, skip_next
        if word is not None:
            if skip_next:
                skip_next = False
            else:
                words.append("".join(word))
            word = None

    def end_command() -> None:
        nonlocal words, skip_next
        end_word()
        skip_next = False
        if words:
            commands.append(words)
        words = []

    def substitution(pos: int) -> int:
        """Consume $(...) or `...` at pos; return the index after it."""
        if text[pos] == "`":
            end = text.find("`", pos + 1)
            end = n if end == -1 else end
            nested.append(text[pos + 1:end])
        else:
            end = _closing_paren(text, pos + 2)
            nested.append(text[pos + 2:end])
        return end + 1

    while i < n:
        ch = text[i]
        if ch == "\\":
            if text[i + 1:i + 2] != "\n":  # backslash-newline just continues the line
                word = (word or []) + [text[i + 1:i + 2]]
            i += 2
        elif ch == "'":
            end = text.find("'", i + 1)
            end = n if end == -1 else end
            word = (word or []) + [text[i + 1:end]]
            i = end + 1
        elif ch == '"':
            word = word or []
            i += 1
            while i < n and text[i] != '"':
                if text[i] == "\\":
                    word.append(text[i + 1:i + 2])
                    i += 2
                elif text[i] == "`" or text.startswith("$(", i):
                    word.append("$()")
                    i = substitution(i)
                else:
                    word.append(text[i])
                    i += 1
            i += 1
        elif ch == "`" or text.startswith("$(", i):
            word = (word or []) + ["$()"]
            i = substitution(i)
        elif ch == "#" and word is None:
            end = text.find("\n", i)
            i = n if end == -1 else end
        elif text.startswith("<<<", i):
            end_word()
            skip_next = True
            i += 3
        elif text.startswith("<<", i):
            end_word()
            m = re.compile(r"<<(-?)[ \t]*(?:'([^'\n]*)'|\"([^\"\n]*)\"|\\?([^\s;&|<>()]+))").match(text, i)
            if m:
                heredocs.append((m.group(2) or m.group(3) or m.group(4) or "", bool(m.group(1)), words))
                i = m.end()
            else:
                i += 2
        elif ch in "<>":
            if word is not None and "".join(word).isdigit():
                word = None  # the 2 in 2>file
            end_word()
            i += 1
            while i < n and text[i] in ">&|":
                i += 1
            skip_next = True
        elif ch == "\n":
            end_command()
            i += 1
            for delimiter, strip_tabs, owner in heredocs:
                body = []
                while i < n:
                    end = text.find("\n", i)
                    end = n if end == -1 else end
                    row = text[i:end]
                    i = end + 1
                    if (row.lstrip("\t") if strip_tabs else row) == delimiter:
                        break
                    body.append(row)
                rest = unwrap(owner)
                if rest and posixpath.basename(rest[0]) in SHELLS | {"ssh"}:
                    nested.append("\n".join(body))
            heredocs = []
        elif ch in ";&|()":
            end_command()
            i += 1
        elif ch.isspace():
            end_word()
            i += 1
        else:
            word = (word or []) + [ch]
            i += 1
    end_command()
    return commands, nested


def unwrap(words: list[str]) -> list[str]:
    """Drop leading VAR=x, shell keywords and wrappers such as sudo, timeout or xargs."""
    words = list(words)
    while words:
        head = posixpath.basename(words[0])
        if ASSIGNMENT.match(words[0]) or head in KEYWORDS:
            words.pop(0)
            continue
        if head not in WRAPPERS:
            break
        words.pop(0)
        if words and words[0] in WRAPPER_SUBCOMMANDS.get(head, ()):
            words.pop(0)
        while words:
            if words[0] in WRAPPERS[head]:
                del words[:2]
            elif words[0].startswith("-") or ASSIGNMENT.match(words[0]):
                words.pop(0)
            elif head in ("timeout", "gtimeout") and re.fullmatch(r"[\d.]+[smhd]?", words[0]):
                words.pop(0)
            else:
                break
    return words


# --- what counts as a delete --------------------------------------------------------------

def _temp_roots() -> list[str]:
    roots = ["/tmp", "/private/tmp"]
    tmpdir = os.environ.get("TMPDIR", "").rstrip("/")
    if tmpdir.startswith(("/var/folders/", "/private/var/folders/")):
        roots.append(tmpdir)
    return roots


def _disposable(target: str, cwd: str | None) -> bool:
    """True for paths strictly inside a temp folder, and for caches that rebuild themselves."""
    if "$" in target or "{" in target or target.startswith("~"):
        return False
    if posixpath.basename(target.rstrip("/")) in SAFE_NAMES or target.endswith(".pyc"):
        return True
    if not target.startswith("/"):
        if not cwd:
            return False
        target = posixpath.join(cwd, target)
    full = posixpath.normpath(target)
    return any(full.startswith(root + "/") for root in _temp_roots())


def _has_flag(args: list[str], letters: str, *names: str) -> bool:
    """A short flag, alone or in a cluster like -fdx, or one of the long names."""
    for arg in args:
        if arg == "--":
            return False
        if arg.startswith("--"):
            if arg.split("=", 1)[0] in names:
                return True
        elif arg.startswith("-") and any(c in arg[1:] for c in letters):
            return True
    return False


def _git(args: list[str]) -> str | None:
    while args and args[0].startswith("-"):
        args = args[2:] if args[0] in GIT_VALUE_OPTIONS else args[1:]
    if not args:
        return None
    sub, rest = args[0], args[1:]
    if sub == "reset" and "--hard" in rest:
        return "git reset --hard throws away uncommitted changes"
    if sub == "clean" and _has_flag(rest, "f", "--force") and not _has_flag(rest, "n", "--dry-run"):
        return "git clean deletes files that git does not track"
    if sub == "push":
        if (_has_flag(rest, "f", "--force", "--force-with-lease", "--mirror")
                or any(a.startswith("+") for a in rest)):
            return "a forced git push can overwrite commits on the remote"
        if _has_flag(rest, "d", "--delete", "--prune") or any(a.startswith(":") for a in rest):
            return "this git push deletes a branch on the remote"
    if sub == "branch" and (_has_flag(rest, "D") or (
            _has_flag(rest, "d", "--delete") and _has_flag(rest, "f", "--force"))):
        return "git branch -D deletes a branch even if it is not merged"
    if sub == "checkout" and ("--" in rest or "." in rest or _has_flag(rest, "f", "--force")):
        return "this git checkout overwrites uncommitted changes"
    if sub == "switch" and _has_flag(rest, "f", "--force", "--discard-changes"):
        return "this git switch throws away uncommitted changes"
    if sub == "restore" and (not _has_flag(rest, "S", "--staged") or _has_flag(rest, "W", "--worktree")):
        return "git restore overwrites uncommitted changes"
    if sub == "stash" and rest[:1] in (["drop"], ["clear"]):
        return "this deletes stashed changes"
    if sub == "worktree" and rest[:1] == ["remove"] and _has_flag(rest[1:], "f", "--force"):
        return "this deletes a worktree with its uncommitted changes"
    if sub == "rm" and _has_flag(rest, "f", "--force") and "--cached" not in rest:
        return "git rm -f deletes files with uncommitted changes"
    return None


def _check_words(words: list[str], cwd: str | None, depth: int) -> str | None:
    piped = any(posixpath.basename(w) == "xargs" for w in words)
    words = unwrap(words)
    if not words:
        return None
    program, args = posixpath.basename(words[0]), words[1:]
    if program in DELETERS:
        end = args.index("--") if "--" in args else len(args)
        targets = [a for a in args[:end] if not a.startswith("-")] + args[end + 1:]
        if piped:
            return f"{program} deletes every file the pipe hands it"
        if targets and not all(_disposable(t, cwd) for t in targets):
            shown = ", ".join([t for t in targets if not _disposable(t, cwd)][:3])
            return f"{program} deletes for good: {shown}"
        return None
    if program == "git":
        return _git(args)
    if program == "find":
        runs = [posixpath.basename(args[i + 1]) for i, a in enumerate(args[:-1])
                if a in ("-exec", "-execdir", "-ok", "-okdir")]
        if "-delete" in args or DELETERS & set(runs):
            names = [args[i + 1] for i, a in enumerate(args[:-1]) if a == "-name"]
            if names and not {"-o", "-or"} & set(args) and all(
                    nm in SAFE_NAMES or nm == "*.pyc" for nm in names):
                return None
            roots = []
            for a in args:
                if a.startswith(("-", "(", "!")):
                    break
                roots.append(a)
            if not roots or not all(_disposable(r, cwd) for r in roots):
                return "find deletes every file it matches"
        return None
    if program == "rsync" and any(a.startswith("--delete") for a in args):
        return "rsync --delete removes files at the destination"
    if program in SHELLS:
        for i, a in enumerate(args[:-1]):
            if re.fullmatch(r"-[a-z]*c[a-z]*", a):
                return check(args[i + 1], None, depth + 1)
        return None
    if program in ("pwsh", "powershell") and args:
        return check_powershell(args[-1], None, depth + 1)
    if program == "eval":
        return check(" ".join(args), None, depth + 1)
    if program == "ssh":
        while args and args[0].startswith("-"):
            args = args[2:] if args[0] in SSH_VALUE_OPTIONS else args[1:]
        return check(" ".join(args[1:]), None, depth + 1)
    return None


def check(command: str, cwd: str | None = None, depth: int = 0) -> str | None:
    """A short reason if the command deletes work, else None."""
    if not command.strip() or depth > MAX_DEPTH:
        return None
    commands, nested = split_commands(command)
    if any(unwrap(w)[:1] in (["cd"], ["pushd"], ["popd"]) for w in commands):
        cwd = None  # relative paths no longer resolve against the session's folder
    for words in commands:
        reason = _check_words(words, cwd, depth)
        if reason:
            return reason
    for text in nested:
        reason = check(text, cwd, depth + 1)
        if reason:
            return reason
    return None


def check_powershell(command: str, cwd: str | None = None, depth: int = 0) -> str | None:
    """The same for PowerShell. Paths are compared with forward slashes."""
    if not command.strip() or depth > MAX_DEPTH:
        return None
    # Reuse the bash splitter: no backslash escapes, backtick is the escape, { } hold commands.
    text = command.replace("\\", "/").replace("`\r\n", " ").replace("`\n", " ").replace("`", "")
    commands, nested = split_commands(text.replace("{", ";").replace("}", ";"))
    for words in commands:
        head = re.sub(r"\.exe$", "", posixpath.basename(words[0]).lower())
        args = words[1:]
        if head in PS_DELETERS:
            if any(a.lower() in ("-whatif", "-wi") for a in args):
                continue
            targets = [a for a in args if not a.startswith("-")]
            if not targets:
                return f"{head} deletes every item the pipe hands it"
            if not all(_disposable(t, cwd) for t in targets):
                return f"{head} deletes for good: {', '.join(targets[:3])}"
            continue
        if head == "cmd":
            reason = check_powershell(" ".join(args[1:]), None, depth + 1)
        else:
            reason = _check_words([head, *args], cwd, depth)
        if reason:
            return reason
    for body in nested:
        reason = check_powershell(body, cwd, depth + 1)
        if reason:
            return reason
    return None


def check_payload(payload: dict) -> str | None:
    """The same, for a pre-tool hook payload.

    Claude Code sends tool_name "Bash" and tool_input. Copilot sends toolName "bash" or
    "powershell" and toolArgs, which may be an object or a JSON string.
    """
    if not isinstance(payload, dict):
        return None
    tool = payload.get("tool_name") or payload.get("toolName")
    tool_input = payload.get("tool_input", payload.get("toolArgs"))
    if isinstance(tool_input, str):
        try:
            tool_input = json.loads(tool_input)
        except ValueError:
            return None
    command = tool_input.get("command") if isinstance(tool_input, dict) else None
    if not isinstance(command, str):
        return None
    cwd = payload.get("cwd")
    cwd = cwd if isinstance(cwd, str) else None
    if tool in ("Bash", "bash"):
        return check(command, cwd)
    if tool == "powershell":
        return check_powershell(command, cwd)
    return None
