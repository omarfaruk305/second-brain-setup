"""Claude Code adapter.

Targets (user level, so the vault works from every project):
  ~/.claude/CLAUDE.md            second-brain block (always-on bridge text)
  ~/.claude/skills/<name>/       Agent Skills
  ~/.claude/agents/<name>.md     subagents
  ~/.claude/settings.json        hooks + permissions (merged, backed up first)
"""

from __future__ import annotations

import json
from pathlib import Path

from .common import Installer, quote_cmd, render, split_frontmatter, yaml_str

NAME = "claude"
LABEL = "Claude Code"

TOOL_MAP = {
    "read": ["Read"],
    "search": ["Grep", "Glob"],
    "edit": ["Write", "Edit"],
    "shell": ["Bash"],
}
MODEL_MAP = {"cheap": "haiku", "default": None}
WRITE_MATCHER = "Write|Edit|MultiEdit"


def targets(home: Path) -> dict:
    base = home / ".claude"
    return {
        "instructions": base / "CLAUDE.md",
        "skills": base / "skills",
        "agents": base / "agents",
        "settings": base / "settings.json",
    }


def detected(home: Path) -> bool:
    return (home / ".claude").is_dir()


def render_agent(meta: dict, body: str) -> str:
    tools: list[str] = []
    for cap in meta.get("capabilities", []):
        for t in TOOL_MAP.get(cap, []):
            if t not in tools:
                tools.append(t)
    lines = ["---", f"name: {meta['name']}", f"description: {yaml_str(meta['description'])}"]
    if tools:
        lines.append(f"tools: {', '.join(tools)}")
    model = MODEL_MAP.get(str(meta.get("model", "default")))
    if model:
        lines.append(f"model: {model}")
    lines.append("---")
    return "\n".join(lines) + "\n" + body


def path_rule(path: Path) -> str:
    """Claude Code permission rules use //absolute/path for absolute paths."""
    posix = path.as_posix()
    return "/" + posix if posix.startswith("/") else "//" + posix


def _is_ours(command: str) -> bool:
    return "second-brain" in command and "brain.py" in command


def strip_ours(data: dict, old_entry: dict) -> None:
    """Remove every entry a previous second-brain install added."""
    perms = data.get("permissions")
    if isinstance(perms, dict):
        for key in ("allow", "additionalDirectories"):
            values = perms.get(key)
            if isinstance(values, list):
                ours = set(old_entry.get(key, []))
                perms[key] = [v for v in values if v not in ours]
                if not perms[key]:
                    del perms[key]
        if not perms:
            del data["permissions"]
    hooks = data.get("hooks")
    if isinstance(hooks, dict):
        for event in list(hooks):
            groups = hooks[event]
            if not isinstance(groups, list):
                continue
            kept_groups = []
            for group in groups:
                inner = group.get("hooks", []) if isinstance(group, dict) else []
                kept = [h for h in inner if not _is_ours(str(h.get("command", "")))]
                if inner and not kept:
                    continue  # the whole group was ours
                if isinstance(group, dict) and len(kept) != len(inner):
                    group = {**group, "hooks": kept}
                kept_groups.append(group)
            if kept_groups:
                hooks[event] = kept_groups
            else:
                del hooks[event]
        if not hooks:
            del data["hooks"]


def _load_settings(inst: Installer, path: Path) -> dict | None:
    if not path.exists():
        return {}
    try:
        text = path.read_text(encoding="utf-8")
        data = json.loads(text) if text.strip() else {}
    except ValueError:
        inst.warn(f"{path} is not valid JSON; Claude settings were NOT changed. "
                  "Fix the file and re-run the installer.")
        return None
    if not isinstance(data, dict):
        inst.warn(f"{path} does not contain a JSON object; Claude settings were NOT changed.")
        return None
    return data


def merge_settings(inst: Installer, path: Path, ctx: dict, hooks_on: bool) -> None:
    data = _load_settings(inst, path)
    if data is None:
        return
    before = json.dumps(data, sort_keys=True)
    strip_ours(data, inst.old_settings.get(str(path), {}))

    vault = Path(ctx["VAULT"])
    brain = ctx["BRAIN"]
    # Narrow, per-subcommand rules. A blanket "brain:*" prefix would also allow
    # `--vault <anywhere>`, `lint --write-report <any file>` and `upstream` (network)
    # without a prompt. Those still ask.
    wanted_allow = [
        f"Read({path_rule(vault)}/**)",
        f"Edit({path_rule(vault)}/**)",
        f"Bash({brain} search:*)",
        f"Bash({brain} new:*)",
        f"Bash({brain} after-write:*)",
        f"Bash({brain} context:*)",
        f"Bash({brain} reindex)",
        f"Bash({brain} lint)",
        f"Bash({brain} doctor)",
        f"Bash({brain} todo:*)",
    ]
    wanted_dirs = [str(vault)]

    perms = data.setdefault("permissions", {})
    allow = perms.setdefault("allow", [])
    added_allow = [r for r in wanted_allow if r not in allow]
    allow.extend(added_allow)
    dirs = perms.setdefault("additionalDirectories", [])
    added_dirs = [d for d in wanted_dirs if d not in dirs]
    dirs.extend(added_dirs)

    if hooks_on:
        hooks = data.setdefault("hooks", {})
        hooks.setdefault("SessionStart", []).append({
            "hooks": [{"type": "command", "command": f"{brain} hook session-start --tool claude",
                       "timeout": 10}],
        })
        hooks.setdefault("PostToolUse", []).append({
            "matcher": WRITE_MATCHER,
            "hooks": [{"type": "command", "command": f"{brain} hook after-write --tool claude",
                       "timeout": 10}],
        })
        if ctx.get("NUDGE"):
            # Runs after every reply; brain.py throttles it to one reminder per ~15 prompts.
            hooks.setdefault("Stop", []).append({
                "hooks": [{"type": "command", "command": f"{brain} hook stop --tool claude",
                           "timeout": 10}],
            })
        if ctx.get("GUARD"):
            # Answers "ask" for commands that delete work, so the user gets a yes/no prompt.
            root = " " + quote_cmd(["--root", ctx["GUARD_ROOT"]]) if ctx.get("GUARD_ROOT") else ""
            hooks.setdefault("PreToolUse", []).append({
                "matcher": "Bash",
                "hooks": [{"type": "command", "command": f"{brain} hook guard --tool claude{root}",
                           "timeout": 10}],
            })
        inst.hook_files.append(str(path))

    inst.settings[str(path)] = {"allow": added_allow, "additionalDirectories": added_dirs}
    if json.dumps(data, sort_keys=True) == before:
        inst.log("same", f"{path} (hooks + permissions)")
        return
    inst.write_json(path, data)


def install(inst: Installer, core_dir: Path, ctx: dict, hooks_on: bool) -> None:
    t = targets(inst.home)
    print(f"\n{LABEL}")
    inst.upsert_block_in(t["instructions"],
                         render((core_dir / "instructions.md").read_text(encoding="utf-8"), ctx))
    inst.install_skills(core_dir, t["skills"], ctx, NAME)
    for src in sorted((core_dir / "agents").glob("*.md")):
        meta, body = split_frontmatter(src.read_text(encoding="utf-8"))
        inst.write_managed(t["agents"] / src.name, render_agent(meta, render(body, ctx)))
    merge_settings(inst, t["settings"], ctx, hooks_on)


def uninstall(inst: Installer, manifest: dict) -> None:
    path = targets(inst.home)["settings"]
    entry = manifest.get("settings", {}).get(str(path))
    if entry is None:
        return
    data = _load_settings(inst, path)
    if not data:
        return
    before = json.dumps(data, sort_keys=True)
    strip_ours(data, entry)
    if json.dumps(data, sort_keys=True) != before:
        inst.write_json(path, data)

