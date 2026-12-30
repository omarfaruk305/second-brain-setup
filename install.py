#!/usr/bin/env python3
"""second-brain-setup installer, updater and uninstaller (Python standard library only).

    python3 install.py                 interactive install
    python3 install.py --dry-run       show every change without making it
    python3 install.py --update        re-apply with the saved settings (after `git pull`)
    python3 install.py --uninstall     remove everything installed (the vault is never touched)

Non-interactive example:
    python3 install.py --yes --vault ~/second-brain --tools claude,copilot --hooks --git

What it writes (see README.md for details):
    ~/.second-brain/              runtime (brain.py, vault_lint.py, shell_guard.py), config.json, manifest.json
    <vault>/                      created from vault-template/ only if missing or empty
    Claude Code:  ~/.claude/{CLAUDE.md block, skills/, agents/, settings.json hooks+permissions}
    Copilot:      ~/.copilot/{copilot-instructions.md block, skills/, agents/, hooks/second-brain.json}
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from datetime import date, datetime
from pathlib import Path

REPO = Path(__file__).resolve().parent
sys.path.insert(0, str(REPO))

from adapters import claude, copilot  # noqa: E402
from adapters.common import Installer, after_write_text, quote_cmd, render, sha256_file  # noqa: E402

ADAPTERS = {claude.NAME: claude, copilot.NAME: copilot}
VERSION = (REPO / "VERSION").read_text(encoding="utf-8").strip()
CORE = REPO / "core"
TEMPLATE = REPO / "vault-template"
RUNTIME_FILES = ["brain.py", "vault_lint.py", "shell_guard.py"]
VAULT_DIRS = ["inbox", "raw", "sources", "concepts", "entities", "people",
              "projects", "areas", "me", "archive", "_templates"]


# --- prompts ------------------------------------------------------------------------------

def ask(question: str, default: str) -> str:
    try:
        answer = input(f"{question} [{default}]: ").strip()
    except EOFError:
        answer = ""
    return answer or default


def ask_yes(question: str, default: bool = True) -> bool:
    hint = "Y/n" if default else "y/N"
    try:
        answer = input(f"{question} [{hint}]: ").strip().lower()
    except EOFError:
        answer = ""
    if not answer:
        return default
    return answer in ("y", "yes")


def ask_tools(home: Path, default: list[str]) -> list[str]:
    options = {"1": ["claude"], "2": ["copilot"], "3": ["claude", "copilot"]}
    default_key = next((k for k, v in options.items() if v == default), "1")
    print("Which AI tools should use this vault?")
    print("  1) Claude Code" + ("   (found ~/.claude)" if claude.detected(home) else ""))
    print("  2) GitHub Copilot (CLI / VS Code)" + ("   (found ~/.copilot)" if copilot.detected(home) else ""))
    print("  3) Both")
    while True:
        choice = ask("Choice", default_key)
        if choice in options:
            return options[choice]
        print("Please enter 1, 2 or 3.")


# --- helpers ------------------------------------------------------------------------------

def load_json(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def pick_python(explicit: str | None) -> str:
    """Prefer a stable launcher path (survives minor upgrades) over the versioned binary."""
    if explicit:
        return explicit
    if sys.platform != "win32":
        stable = shutil.which("python3")
        if stable:
            try:
                out = subprocess.run([stable, "-c", "import sys; print(sys.version_info >= (3, 9))"],
                                     capture_output=True, text=True, timeout=10)
                if out.stdout.strip() == "True":
                    return stable
            except (OSError, subprocess.SubprocessError):
                pass
    return sys.executable


def default_tools(home: Path) -> list[str]:
    found = [name for name, mod in ADAPTERS.items() if mod.detected(home)]
    return found or ["claude"]


def validate_vault(vault: Path, home: Path) -> str | None:
    if vault in (Path(vault.anchor), home):
        return "the vault cannot be your home folder or a drive root"
    try:
        vault.relative_to(REPO)
        return "the vault cannot live inside the setup repo (keep content and setup separate)"
    except ValueError:
        pass
    if vault.exists() and not vault.is_dir():
        return f"{vault} exists and is not a folder"
    return None


def vault_is_fresh(vault: Path) -> bool:
    return not vault.exists() or not any(p for p in vault.iterdir() if p.name != ".DS_Store")


def make_ctx(vault: Path, python: str, brain_py: Path, hooks_on: bool) -> dict:
    parts = [python, str(brain_py)]
    brain = quote_cmd(parts)
    return {
        "VAULT": str(vault),
        "BRAIN": brain,
        "BRAIN_PARTS": parts,
        "PYTHON": quote_cmd([python]),
        "SETUP_REPO": str(REPO),
        "VERSION": VERSION,
        "AFTER_WRITE": after_write_text(brain, hooks_on),
    }


# --- steps --------------------------------------------------------------------------------

def install_runtime(inst: Installer, brain_home: Path) -> Path:
    print("\nRuntime")
    bin_dir = brain_home / "bin"
    for name in RUNTIME_FILES:
        inst.write_managed(bin_dir / name, (REPO / "runtime" / name).read_bytes())
    return bin_dir / "brain.py"


def setup_vault(inst: Installer, vault: Path, ctx: dict, git_init: bool) -> None:
    print(f"\nVault: {vault}")
    today = date.today().isoformat()
    fresh = vault_is_fresh(vault)
    if fresh:
        inst.log("create", f"{vault} (from vault-template)")
        for src in sorted(TEMPLATE.rglob("*")):
            rel = src.relative_to(TEMPLATE)
            dest = vault / rel
            if src.is_dir():
                if not inst.dry_run:
                    dest.mkdir(parents=True, exist_ok=True)
                continue
            data = src.read_bytes()
            if src.suffix == ".md" and rel.parts[0] != "_templates":
                data = data.decode("utf-8").replace("{{date}}", today).encode("utf-8")
            if not inst.dry_run:
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(data)
    else:
        inst.log("keep", f"{vault} exists; only missing standard folders/templates are added")
        for d in VAULT_DIRS:
            if not (vault / d).is_dir():
                inst.mkdir(vault / d)
                if d != "me" and d != "_templates":
                    inst.write_user_file(vault / d / ".gitkeep", "")
        for src in sorted((TEMPLATE / "_templates").glob("*.md")):
            inst.write_user_file(vault / "_templates" / src.name, src.read_bytes())
        for name in ("AGENTS.md", "CLAUDE.md", "index.md", "log.md", ".gitignore"):
            inst.write_user_file(vault / name, (TEMPLATE / name).read_bytes())

    vault_ctx = dict(ctx)
    vault_ctx["AFTER_WRITE"] = (
        "Index and log are refreshed by hooks after each write. Without hooks, run "
        f"`{ctx['BRAIN']} after-write <path>...`.")
    rules = render((CORE / "vault-rules.md").read_text(encoding="utf-8"), vault_ctx)
    if inst.dry_run and fresh:
        inst.log("update", f"{vault / 'AGENTS.md'} (second-brain block)")
    else:
        inst.upsert_block_in(vault / "AGENTS.md", rules, track=False)

    if fresh and git_init:
        if shutil.which("git") is None:
            inst.warn("git not found; the vault was not put under version control")
        elif inst.dry_run:
            inst.log("git", f"git init {vault} + initial commit")
        else:
            subprocess.run(["git", "init", "-q", str(vault)], check=False)
            subprocess.run(["git", "-C", str(vault), "add", "-A"], check=False)
            res = subprocess.run(["git", "-C", str(vault), "commit", "-q", "-m",
                                  "Initialize second-brain vault"],
                                 capture_output=True, text=True, check=False)
            if res.returncode == 0:
                inst.log("git", f"initialized {vault} with a first commit")
            else:
                inst.warn("git repo created, but the first commit failed (is git user.name/"
                          "user.email set?). Commit manually: git -C <vault> commit -m init")


def write_config(inst: Installer, brain_home: Path, data: dict) -> None:
    path = brain_home / "config.json"
    if not inst.dry_run:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    inst.log("write", str(path))


def reindex(python: str, brain_py: Path, vault: Path) -> None:
    try:
        res = subprocess.run([python, str(brain_py), "--vault", str(vault), "reindex"],
                             capture_output=True, text=True, timeout=60)
        msg = (res.stdout or res.stderr).strip()
        print(f"  [index] {msg}" if res.returncode == 0 else f"  [warn] reindex failed: {msg}")
    except (OSError, subprocess.SubprocessError) as exc:
        print(f"  [warn] reindex failed: {exc}")


# --- commands -----------------------------------------------------------------------------

def do_uninstall(args, home: Path, brain_home: Path) -> int:
    manifest = load_json(brain_home / "manifest.json")
    config = load_json(brain_home / "config.json")
    if not manifest and not config:
        print("Nothing to uninstall: no ~/.second-brain/manifest.json found.")
        return 0
    print("This removes the second-brain skills, agents, hooks, instruction blocks and runtime.")
    print(f"Your vault ({config.get('vault', 'unknown')}) is NOT touched.")
    if not args.yes and not args.dry_run and sys.stdin.isatty() and not ask_yes("Continue?", False):
        print("Cancelled.")
        return 1
    inst = Installer(home, args.dry_run, args.force, manifest)
    print()
    for block in manifest.get("blocks", []):
        inst.remove_block_from(Path(block["path"]), bool(block.get("created")))
    for mod in ADAPTERS.values():
        mod.uninstall(inst, manifest)
    for key, sha in manifest.get("files", {}).items():
        path = Path(key)
        if not path.exists():
            continue
        if sha256_file(path) == sha or args.force:
            inst.remove_file(path)
        else:
            inst.warn(f"{key} was edited locally; left in place (use --force to remove)")
    if not args.dry_run:
        shutil.rmtree(brain_home / "bin" / "__pycache__", ignore_errors=True)
        shutil.rmtree(brain_home / "state", ignore_errors=True)  # save-reminder counters
    for name in ("config.json", "manifest.json"):
        inst.remove_file(brain_home / name)
    if not args.dry_run:
        inst.prune(brain_home / "bin")
    print("\nUninstalled." if not args.dry_run else "\nDry run: nothing was changed.")
    if config.get("vault"):
        print(f"Your vault is still at {config['vault']}.")
    return 0


def do_install(args, home: Path, brain_home: Path) -> int:
    old_config = load_json(brain_home / "config.json")
    old_manifest = load_json(brain_home / "manifest.json")
    if args.update and not old_config:
        print("No existing install found (~/.second-brain/config.json). Run without --update.")
        return 1
    interactive = not args.yes and not args.update and sys.stdin.isatty()

    print(f"second-brain-setup {VERSION}\n")

    # vault
    if args.vault:
        vault_raw = args.vault
    elif old_config.get("vault"):
        vault_raw = old_config["vault"]
    elif interactive:
        vault_raw = ask("Vault folder (your notes live here)", str(home / "second-brain"))
    else:
        vault_raw = str(home / "second-brain")
    vault = Path(vault_raw).expanduser().resolve()
    problem = validate_vault(vault, home.resolve())
    if problem:
        print(f"Cannot use {vault}: {problem}.")
        return 1

    # tools
    if args.tools:
        tools = [t.strip() for t in args.tools.split(",") if t.strip()]
        unknown = [t for t in tools if t not in ADAPTERS]
        if unknown:
            print(f"Unknown tool(s): {', '.join(unknown)}. Use: {', '.join(ADAPTERS)}")
            return 1
    elif old_config.get("tools"):
        tools = old_config["tools"]
    elif interactive:
        tools = ask_tools(home, default_tools(home))
    else:
        tools = default_tools(home)

    # hooks
    if args.hooks is not None:
        hooks_on = args.hooks
    elif "hooks" in old_config:
        hooks_on = bool(old_config["hooks"])
    elif interactive:
        print("\nHooks run small scripts (zero AI tokens) that keep index.md/log.md fresh and")
        print("give each session a short pointer to the vault and the current project's page.")
        hooks_on = ask_yes("Enable hooks?", True)
    else:
        hooks_on = True

    # optional save reminder (Claude Code Stop hook; needs hooks)
    if args.nudge is not None:
        nudge_on = args.nudge
    elif "nudge" in old_config:
        nudge_on = bool(old_config["nudge"])
    elif interactive and hooks_on and "claude" in tools:
        print("\nOptional save reminder (Claude Code only): every ~15 prompts, the AI briefly")
        print("checks whether anything from the conversation is worth saving. Costs one short")
        print("extra AI turn each time.")
        nudge_on = ask_yes("Enable the save reminder?", False)
    else:
        nudge_on = False
    if nudge_on and not hooks_on:
        print("Note: the save reminder needs hooks; it stays off.")
        nudge_on = False

    # optional delete gate (pre-tool hook in both tools; needs hooks)
    if args.guard is not None:
        guard_on = args.guard
    elif "guard" in old_config:
        guard_on = bool(old_config["guard"])
    elif hooks_on and not args.yes and sys.stdin.isatty():
        # Also asked on --update: installs from before this feature have no saved answer.
        print("\nOptional delete gate: before a shell command that deletes something outside")
        print("the current project, your AI tool asks you yes or no. Zero tokens.")
        guard_on = ask_yes("Enable the delete gate?", False)
    else:
        guard_on = False
    if guard_on and not hooks_on:
        print("Note: the delete gate needs hooks; it stays off.")
        guard_on = False

    # the delete gate's boundary: one chosen folder, or (empty) the current project
    guard_root = args.guard_root if args.guard_root is not None else old_config.get("guard_root")
    if guard_on and interactive and args.guard_root is None:
        print("It can ask only outside one folder you choose, such as the one with all your projects.")
        guard_root = ask("Folder ('project' = the current project)", guard_root or "project")
    if guard_root in (None, "", "project"):
        guard_root = ""
    else:
        root_path = Path(guard_root).expanduser().resolve()
        home_path = home.resolve()
        if root_path == home_path or root_path in home_path.parents:
            print(f"Cannot use {root_path} for --guard-root: it is your home folder or above it.")
            return 1
        if not root_path.is_dir():
            if args.guard_root is not None:
                print(f"Cannot use {root_path} for --guard-root: no such folder.")
                return 1
            print(f"Note: the delete gate folder {root_path} does not exist right now.")
        guard_root = str(root_path)

    fresh = vault_is_fresh(vault)
    if args.git is not None:
        git_init = args.git
    elif interactive and fresh:
        git_init = ask_yes("Put the new vault under git (local history, no remote)?", True)
    else:
        git_init = fresh and not args.update

    python = pick_python(args.python or (old_config.get("python") if args.update else None))
    if args.update and not Path(python).exists():
        python = pick_python(None)

    labels = ", ".join(ADAPTERS[t].LABEL for t in tools)
    print("\nPlan")
    print(f"  vault:  {vault}" + ("  (new)" if fresh else "  (existing, notes are never overwritten)"))
    print(f"  tools:  {labels}")
    print(f"  hooks:  {'on' if hooks_on else 'off'}")
    print(f"  save reminder: {'on' if nudge_on else 'off'}")
    print(f"  delete gate: {'on' if guard_on else 'off'}"
          + (f"  (asks outside {guard_root or 'the current project'})" if guard_on else ""))
    print(f"  python: {python}")
    print(f"  runtime: {brain_home}")
    if args.dry_run:
        print("  mode:   dry run (nothing will be changed)")
    if interactive and not args.dry_run and not ask_yes("\nProceed?", True):
        print("Cancelled.")
        return 1

    inst = Installer(home, args.dry_run, args.force, old_manifest)
    brain_py = install_runtime(inst, brain_home)
    ctx = make_ctx(vault, python, brain_py, hooks_on)
    ctx["NUDGE"] = nudge_on
    ctx["GUARD"] = guard_on
    ctx["GUARD_ROOT"] = guard_root
    write_config(inst, brain_home, {
        "version": VERSION,
        "vault": str(vault),
        "tools": tools,
        "hooks": hooks_on,
        "nudge": nudge_on,
        "guard": guard_on,
        "guard_root": guard_root,
        "python": python,
        "setup_repo": str(REPO),
        "installed_at": old_config.get("installed_at") or datetime.now().isoformat(timespec="seconds"),
        "updated_at": datetime.now().isoformat(timespec="seconds"),
    })
    setup_vault(inst, vault, ctx, git_init)
    for name in tools:
        ADAPTERS[name].install(inst, CORE, ctx, hooks_on)

    removed_tools = [t for t in old_config.get("tools", []) if t not in tools]
    if removed_tools or old_manifest:
        print("\nCleanup")
        # blocks of tools no longer selected
        new_block_paths = {b["path"] for b in inst.blocks}
        for block in old_manifest.get("blocks", []):
            if block["path"] not in new_block_paths:
                inst.remove_block_from(Path(block["path"]), bool(block.get("created")))
        for name in removed_tools:
            ADAPTERS[name].uninstall(inst, old_manifest)
        inst.remove_stale()

    if not args.dry_run:
        (brain_home / "manifest.json").write_text(
            json.dumps(inst.manifest(VERSION), indent=2) + "\n", encoding="utf-8")
        print("\nIndex")
        reindex(python, brain_py, vault)

    print()
    if inst.warnings:
        print(f"Finished with {len(inst.warnings)} warning(s) - see [warn] lines above.")
    if args.dry_run:
        print("Dry run complete: nothing was changed. Run again without --dry-run to apply.")
        return 0
    print("Done.\n")
    print("Next steps:")
    print(f"  1. Check the install:  {ctx['BRAIN']} doctor")
    print("  2. Start a NEW session of your AI tool (in any project) so it loads the skills.")
    print('  3. Try: "save this: I prefer short answers"  then, in another session,')
    print('     "what are my preferences?"')
    print('  4. Optional: say "set up my profile", or "import what ChatGPT knows about me".')
    return 0


def main(argv: list[str] | None = None) -> int:
    if sys.version_info < (3, 9):
        print("Python 3.9 or newer is required.")
        return 1
    p = argparse.ArgumentParser(description="Install, update or remove second-brain-setup.")
    p.add_argument("--vault", help="vault folder (default: ~/second-brain)")
    p.add_argument("--tools", help="comma-separated: claude, copilot")
    p.add_argument("--hooks", action=argparse.BooleanOptionalAction, default=None,
                   help="install hooks (default: on)")
    p.add_argument("--nudge", action=argparse.BooleanOptionalAction, default=None,
                   help="Claude Code save reminder every ~15 prompts (default: off; needs hooks)")
    p.add_argument("--guard", action=argparse.BooleanOptionalAction, default=None,
                   help="delete gate: ask before deleting outside the current project "
                        "(default: off; needs hooks)")
    p.add_argument("--guard-root", metavar="FOLDER",
                   help="delete gate: ask only outside this folder, for example the one that holds "
                        "all your projects ('project' = back to the current project)")
    p.add_argument("--git", action=argparse.BooleanOptionalAction, default=None,
                   help="git init a NEW vault (default: on)")
    p.add_argument("--python", help="python interpreter to use in commands (default: python3)")
    p.add_argument("--yes", "-y", action="store_true", help="no questions; use defaults/flags")
    p.add_argument("--dry-run", action="store_true", help="print the changes, change nothing")
    p.add_argument("--update", action="store_true", help="re-apply using the saved settings")
    p.add_argument("--uninstall", action="store_true", help="remove the install (not the vault)")
    p.add_argument("--force", action="store_true",
                   help="also replace/remove managed files you edited locally")
    p.add_argument("--home", help=argparse.SUPPRESS)  # used by the test suite only
    args = p.parse_args(argv)
    home = Path(args.home).expanduser().resolve() if args.home else Path.home()
    brain_home = home / ".second-brain"
    if args.uninstall:
        return do_uninstall(args, home, brain_home)
    return do_install(args, home, brain_home)


if __name__ == "__main__":
    sys.exit(main())
