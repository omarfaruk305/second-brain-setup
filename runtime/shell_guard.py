"""shell_guard.py - spot shell commands that delete outside the current project.

Used by the optional delete gate: `brain.py hook guard`, a pre-tool hook in Claude Code and
GitHub Copilot. When a check returns a reason, the hook answers "ask", so the tool shows the
user a yes/no prompt before the command runs. `check()` reads bash, `check_powershell()`
reads PowerShell (Copilot on Windows).

The user can choose a wider folder than the project (`--root`, set by the installer's
--guard-root), for example the folder that holds all projects.

Deletes inside the current project, temp folders and rebuildable caches pass without a
question. So do git commands on a repo inside the project. A path that cannot be worked out
from the command (an unknown variable, for example) counts as outside.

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
VARIABLE = re.compile(r"\$(?:\{([A-Za-z_]\w*)\}|([A-Za-z_]\w*))")
DRIVE = re.compile(r"[A-Za-z]:(?:/|$)")
UNKNOWN = "$()"  # stands for the output of a command substitution
CHANGE_DIR = {"cd", "pushd", "chdir", "sl", "set-location", "push-location"}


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
        """Consume $(...) or `...` at pos, add a stand-in for its output, return the next index."""
        nonlocal word
        if text[pos] == "`":
            end = text.find("`", pos + 1)
            end = n if end == -1 else end
            body = text[pos + 1:end]
        else:
            end = _closing_paren(text, pos + 2)
            body = text[pos + 2:end]
        nested.append(body)
        if body.strip() == "pwd":
            value = "$PWD"
        elif re.match(r"\s*mktemp\b[^/]*$", body):
            value = "/tmp/mktemp-output"
        else:
            value = UNKNOWN
        word = (word or []) + [value]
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
                    i = substitution(i)
                else:
                    word.append(text[i])
                    i += 1
            i += 1
        elif ch == "`" or text.startswith("$(", i):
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

class Scope:
    """Where a command runs: the project, the current folder and the variables known so far."""

    def __init__(self, root: str | None, cwd: str | None, env: dict[str, list[str]] | None = None):
        self.root, self.cwd = root, cwd
        self.env = dict(env or {})

    def copy(self) -> "Scope":
        return Scope(self.root, self.cwd, self.env)

    def expand(self, word: str, depth: int = 0) -> list[str]:
        """The values a word can have. Unknown variables stay in the text as $NAME."""
        for m in VARIABLE.finditer(word):
            name = m.group(1) or m.group(2)
            values = ([self.cwd] if self.cwd else None) if name == "PWD" else self.env.get(name)
            if values and depth < MAX_DEPTH:
                return [out for v in values[:50]
                        for out in self.expand(word[:m.start()] + v + word[m.end():], depth + 1)][:200]
        return [word]

    def resolve(self, target: str) -> str | None:
        """Absolute path with links in its folder followed, or None if it cannot be known."""
        for mark in "${":
            at = target.find(mark)
            if at == 0 or (at > 0 and ".." in target[at:]):
                return None
        if target == "~" or target.startswith("~/"):
            target = _slashes(os.path.expanduser("~")) + target[1:]
        elif target.startswith("~"):
            return None
        if not target.startswith("/") and not DRIVE.match(target):
            if not self.cwd:
                return None
            target = posixpath.join(self.cwd, target)
        folder, name = posixpath.split(target)
        if name in ("", ".", ".."):
            return _real(target)
        return posixpath.join(_real(folder), name)  # deleting a link removes only the link

    def inside(self, path: str | None, strict: bool = True) -> bool:
        """In a temp folder or in the project. `strict` leaves out the project folder itself."""
        if not path:
            return False
        if any(_under(path, root) for root in _temp_roots()):
            return True
        return bool(self.root) and (_under(path, self.root) or (not strict and _same(path, self.root)))


def _slashes(path: str) -> str:
    return path.replace("\\", "/")


def _real(path: str) -> str:
    if DRIVE.match(path) and os.name != "nt":
        return posixpath.normpath(path)
    return _slashes(os.path.realpath(path))


def _key(path: str) -> str:
    return path.lower() if DRIVE.match(path) else path


def _same(a: str, b: str) -> bool:
    return _key(a).rstrip("/") == _key(b).rstrip("/")


def _under(path: str, root: str) -> bool:
    return _key(path).startswith(_key(root).rstrip("/") + "/")


def _temp_roots() -> list[str]:
    roots = ["/tmp", "/private/tmp"]
    tmpdir = os.environ.get("TMPDIR", "").rstrip("/")
    if tmpdir.startswith(("/var/folders/", "/private/var/folders/")):
        roots += [tmpdir, _real(tmpdir)]
    return roots


def _too_wide(path: str) -> bool:
    """The home folder, a folder above it, or a drive root."""
    home = _real(_slashes(os.path.expanduser("~")))
    return _same(path, home) or _under(home, path) or posixpath.dirname(path) == path


def project_root(start: str | None) -> str | None:
    """The git repo around `start`, else `start`. Never the home folder or anything above it."""
    if not start:
        return None
    start = here = _real(_slashes(start))
    while not _too_wide(here):
        if os.path.exists(posixpath.join(here, ".git")):
            return here
        here = posixpath.dirname(here)
    return None if _too_wide(start) else start


def make_scope(cwd: str | None, root: str | None = None) -> Scope:
    env = {name: [os.environ[name]] for name in ("HOME", "TMPDIR") if os.environ.get(name)}
    return Scope(_real(_slashes(root)) if root else None, _real(_slashes(cwd)) if cwd else None, env)


def _allowed(target: str, scope: Scope, strict: bool = True) -> bool:
    """True if deleting this target needs no question."""
    for value in scope.expand(target):
        if posixpath.basename(value.rstrip("/")) in SAFE_NAMES or value.endswith(".pyc"):
            continue
        if not scope.inside(scope.resolve(value), strict):
            return False
    return True


def _pipe_allowed(commands: list[list[str]], scope: Scope) -> bool:
    """For `... | xargs rm`: the folder and every path named in the command are inside."""
    if not scope.inside(scope.cwd, strict=False):
        return False
    for words in commands:
        for word in words[1:]:
            for value in scope.expand(word):
                looks_outside = value.startswith(("/", "~", "$")) or ".." in value or DRIVE.match(value)
                if looks_outside and not value.startswith("$_") and not scope.inside(
                        scope.resolve(value), strict=False):
                    return False
    return True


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


def _folder(target: str, scope: Scope) -> str | None:
    """The folder a `cd` leads to, or None if unknown."""
    values = scope.expand(target)
    path = scope.resolve(values[0]) if len(values) == 1 else None
    return _real(path) if path else None


def _git(args: list[str], scope: Scope) -> str | None:
    """Only for a repo outside the project (`git -C ../other`, or after `cd ../other`)."""
    repo = scope.copy()
    while args and args[0].startswith("-"):
        if args[0] == "-C" and len(args) > 1:
            repo.cwd = _folder(args[1], repo)
        args = args[2:] if args[0] in GIT_VALUE_OPTIONS else args[1:]
    if not args:
        return None
    sub, rest = args[0], args[1:]
    if sub == "worktree" and rest[:1] == ["remove"]:
        if all(_allowed(a, repo) for a in rest[1:] if not a.startswith("-")):
            return None
    elif repo.inside(repo.cwd, strict=False):
        return None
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


def _find(args: list[str], scope: Scope) -> str | None:
    runs = [posixpath.basename(args[i + 1]) for i, a in enumerate(args[:-1])
            if a in ("-exec", "-execdir", "-ok", "-okdir")]
    if "-delete" not in args and not DELETERS & set(runs):
        return None
    names = [args[i + 1] for i, a in enumerate(args[:-1]) if a == "-name"]
    if names and not {"-o", "-or"} & set(args) and all(
            nm in SAFE_NAMES or nm == "*.pyc" for nm in names):
        return None
    roots = []
    for a in args:
        if a.startswith(("-", "(", "!")):
            break
        roots.append(a)
    if all(_allowed(r, scope, strict=False) for r in roots or ["."]):
        return None
    return "find deletes every file it matches"


def _check_words(words: list[str], scope: Scope, depth: int, commands: list[list[str]]) -> str | None:
    piped = any(posixpath.basename(w) == "xargs" for w in words)
    words = unwrap(words)
    if not words:
        return None
    program, args = posixpath.basename(words[0]), words[1:]
    if program in DELETERS:
        if piped:
            return None if _pipe_allowed(commands, scope) else f"{program} deletes every file the pipe hands it"
        end = args.index("--") if "--" in args else len(args)
        targets = [a for a in args[:end] if not a.startswith("-")] + args[end + 1:]
        outside = [a for a in targets if not _allowed(a, scope)]
        return f"{program} deletes outside this project: {', '.join(outside[:3])}" if outside else None
    if program == "git":
        return _git(args, scope)
    if program == "find":
        return _find(args, scope)
    if program == "rsync" and any(a.startswith("--delete") for a in args):
        places = [a for a in args if not a.startswith("-")]
        if places and ":" not in places[-1] and _allowed(places[-1], scope, strict=False):
            return None
        return "rsync --delete removes files at the destination"
    if program in SHELLS:
        for i, a in enumerate(args[:-1]):
            if re.fullmatch(r"-[a-z]*c[a-z]*", a):
                return _check(args[i + 1], scope.copy(), depth + 1)
        return None
    if program in ("pwsh", "powershell") and args:
        return _check(_from_powershell(args[-1]), scope.copy(), depth + 1, powershell=True)
    if program == "eval":
        return _check(" ".join(args), scope.copy(), depth + 1)
    if program == "ssh":
        while args and args[0].startswith("-"):
            args = args[2:] if args[0] in SSH_VALUE_OPTIONS else args[1:]
        return _check(" ".join(args[1:]), Scope(None, None), depth + 1)  # another computer
    return None


def _check_powershell_words(words: list[str], scope: Scope, depth: int,
                            commands: list[list[str]]) -> str | None:
    head = re.sub(r"\.exe$", "", posixpath.basename(words[0]).lower())
    args = words[1:]
    if head == "cmd":
        return _check(" ".join(args[1:]), scope.copy(), depth + 1, powershell=True)
    if head not in PS_DELETERS:
        return _check_words([head, *args], scope, depth, commands)
    if any(a.lower() in ("-whatif", "-wi") for a in args):
        return None
    targets = [a for a in args if not a.startswith("-")]
    if not targets or any(a.startswith("$_") for a in targets):
        return None if _pipe_allowed(commands, scope) else f"{head} deletes every item the pipe hands it"
    outside = [a for a in targets if not _allowed(a, scope)]
    return f"{head} deletes outside this project: {', '.join(outside[:3])}" if outside else None


def _track(words: list[str], scope: Scope) -> None:
    """Follow `cd`, VAR=value and `for x in ...`, so later paths can be worked out."""
    while words and words[0] in KEYWORDS:
        words = words[1:]
    if words[:1] == ["export"]:
        words = words[1:]
    if not words:
        return
    if words[0] == "for" and len(words) > 1:
        values = [v for w in words[3:] for v in scope.expand(w)] if words[2:3] == ["in"] else []
        scope.env[words[1]] = values or [UNKNOWN]
        return
    if all(ASSIGNMENT.match(w) for w in words):
        for w in words:
            name, value = w.split("=", 1)
            scope.env[name.rstrip("+")] = [UNKNOWN] if name.endswith("+") else scope.expand(value)
        return
    words = unwrap(words)
    head = words[0].lower() if words else ""
    if head in CHANGE_DIR:
        targets = [w for w in words[1:] if not w.startswith("-")]
        scope.cwd = None if "-" in words[1:] else _folder(targets[0] if targets else "~", scope)
    elif head in ("popd", "pop-location"):
        scope.cwd = None


def _check(text: str, scope: Scope, depth: int = 0, powershell: bool = False) -> str | None:
    if not text.strip() or depth > MAX_DEPTH:
        return None
    commands, nested = split_commands(text)
    checker = _check_powershell_words if powershell else _check_words
    for words in commands:
        reason = checker(words, scope, depth, commands)
        if reason:
            return reason
        _track(words, scope)
    for body in nested:
        reason = _check(body, scope.copy(), depth + 1, powershell)
        if reason:
            return reason
    return None


def _from_powershell(command: str) -> str:
    """Make PowerShell readable for the bash splitter: / in paths, no backtick escapes, and
    { } as command separators."""
    text = command.replace("\\", "/").replace("`\r\n", " ").replace("`\n", " ").replace("`", "")
    return text.replace("{", ";").replace("}", ";")


def check(command: str, cwd: str | None = None, root: str | None = None) -> str | None:
    """A short reason if a bash command deletes work outside the project `root`, else None."""
    return _check(command, make_scope(cwd, root))


def check_powershell(command: str, cwd: str | None = None, root: str | None = None) -> str | None:
    """The same for PowerShell."""
    return _check(_from_powershell(command), make_scope(cwd, root), powershell=True)


def check_payload(payload: dict, root: str | None = None) -> str | None:
    """The same, for a pre-tool hook payload.

    Claude Code sends tool_name "Bash" and tool_input. Copilot sends toolName "bash" or
    "powershell" and toolArgs, which may be an object or a JSON string.
    `root` is the folder the user chose with --guard-root. It replaces the project as the
    boundary; the home folder or anything above it is refused.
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
    # Claude Code names the project folder; `cwd` can move during a session.
    chosen = _real(_slashes(os.path.expanduser(root))) if root else None
    if chosen and _too_wide(chosen):
        chosen = None
    boundary = chosen or project_root(os.environ.get("CLAUDE_PROJECT_DIR") or cwd)
    reason = None
    if tool in ("Bash", "bash"):
        reason = check(command, cwd, boundary)
    elif tool == "powershell":
        reason = check_powershell(command, cwd, boundary)
    if reason and chosen:
        reason = reason.replace("outside this project:", f"outside {chosen}:", 1)
    return reason
