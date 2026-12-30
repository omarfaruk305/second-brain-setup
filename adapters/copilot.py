"""GitHub Copilot adapter (Copilot CLI and VS Code agent mode).

Targets (user level, documented by GitHub/VS Code as of late 2026; verify on first run):
  ~/.copilot/copilot-instructions.md    second-brain block (personal instructions, all sessions)
  ~/.copilot/skills/<name>/             Agent Skills (also read by VS Code)
  ~/.copilot/agents/<name>.agent.md     custom agents
  ~/.copilot/hooks/second-brain.json    hooks (Copilot hook format, version 1)

Nothing here refers to .claude paths. The skill text is the same generic core.
Custom agents are written without a `tools:` list on purpose: tool names differ
between Copilot surfaces, and an empty list means "all tools". The read-only
rule of brain-archivist is enforced by its instructions.
"""

from __future__ import annotations

import json
from pathlib import Path

from .common import Installer, powershell_cmd, quote_cmd, render, split_frontmatter, yaml_str

NAME = "copilot"
LABEL = "GitHub Copilot"


def targets(home: Path) -> dict:
    base = home / ".copilot"
    return {
        "instructions": base / "copilot-instructions.md",
        "skills": base / "skills",
        "agents": base / "agents",
        "hooks": base / "hooks" / "second-brain.json",
    }


def detected(home: Path) -> bool:
    return (home / ".copilot").is_dir()


def render_agent(meta: dict, body: str) -> str:
    lines = [
        "---",
        f"name: {meta['name']}",
        f"description: {yaml_str(meta['description'])}",
        "---",
    ]
    return "\n".join(lines) + "\n" + body


def hooks_json(ctx: dict) -> str:
    parts = ctx["BRAIN_PARTS"]

    def entry(event: str, *extra: str) -> dict:
        args = ["hook", event, "--tool", "copilot", *extra]
        return {
            "type": "command",
            "bash": ctx["BRAIN"] + " " + quote_cmd(args),
            "powershell": powershell_cmd(parts + args),
            "timeoutSec": 10,
        }

    data = {
        "version": 1,
        "hooks": {
            "sessionStart": [entry("session-start")],
            "postToolUse": [entry("after-write")],
        },
    }
    if ctx.get("GUARD"):
        # Copilot denies the tool call when a preToolUse hook fails, so a missing Python would
        # block every command. Always exit 0: a broken gate falls back to normal permissions.
        root = ctx.get("GUARD_ROOT")
        gate = entry("guard", *(["--root", root] if root else []))
        gate["matcher"] = "bash|powershell"
        gate["bash"] += " || exit 0"
        gate["powershell"] += "; exit 0"
        data["hooks"]["preToolUse"] = [gate]
    return json.dumps(data, indent=2) + "\n"


def install(inst: Installer, core_dir: Path, ctx: dict, hooks_on: bool) -> None:
    t = targets(inst.home)
    print(f"\n{LABEL}")
    inst.upsert_block_in(t["instructions"],
                         render((core_dir / "instructions.md").read_text(encoding="utf-8"), ctx))
    inst.install_skills(core_dir, t["skills"], ctx, NAME)
    for src in sorted((core_dir / "agents").glob("*.md")):
        meta, body = split_frontmatter(src.read_text(encoding="utf-8"))
        inst.write_managed(t["agents"] / (src.stem + ".agent.md"),
                           render_agent(meta, render(body, ctx)))
    if hooks_on:
        inst.write_managed(t["hooks"], hooks_json(ctx))
        inst.hook_files.append(str(t["hooks"]))
    if ctx.get("NUDGE"):
        # Copilot hooks cannot make the AI take another turn, so there is no reminder here.
        inst.log("skip", "save reminder: Claude Code only (Copilot hooks cannot prompt the AI)")
    # With hooks off, the hooks file is simply not written this time; the
    # installer's stale-file cleanup removes the previous one if unchanged.


def uninstall(inst: Installer, manifest: dict) -> None:
    # Everything Copilot-side is either a managed file or a marker block, and the
    # installer removes both generically.
    return None
