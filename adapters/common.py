"""Shared helpers for the installer and the per-tool adapters.

Ownership model (inspired by Avenox's installer):
- managed files: written by us, tracked by sha256 in ~/.second-brain/manifest.json.
  If you edit one, updates keep your version (unless --force) and say so.
- shared files: only the region between second-brain markers (Markdown) or our
  own entries (JSON) are touched. Everything else is preserved byte-for-byte.
- user files (the vault): created once, never overwritten, never removed.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
from datetime import datetime
from pathlib import Path

MARK_START = "<!-- second-brain:start -->"
MARK_END = "<!-- second-brain:end -->"
PLACEHOLDER = re.compile(r"\{\{([A-Z_]+)\}\}")


# --- text helpers -------------------------------------------------------------------

def render(text: str, ctx: dict) -> str:
    """Replace {{UPPER_CASE}} placeholders. Lower-case ones (vault templates) are left alone."""
    def sub(m: re.Match) -> str:
        key = m.group(1)
        if key not in ctx:
            raise KeyError(f"unknown placeholder {{{{{key}}}}}")
        return str(ctx[key])
    return PLACEHOLDER.sub(sub, text)


def split_frontmatter(text: str) -> tuple[dict, str]:
    """Parse the simple `key: value` frontmatter used in core/agents/*.md."""
    if not text.startswith("---\n"):
        return {}, text
    end = text.find("\n---\n", 4)
    if end == -1:
        return {}, text
    meta: dict[str, object] = {}
    for line in text[4:end].splitlines():
        if ":" not in line:
            continue
        key, val = line.split(":", 1)
        val = val.strip()
        if val.startswith("[") and val.endswith("]"):
            meta[key.strip()] = [v.strip() for v in val[1:-1].split(",") if v.strip()]
        else:
            meta[key.strip()] = val
    return meta, text[end + 5:]


def yaml_str(value: str) -> str:
    """A YAML-safe double-quoted scalar (JSON strings are valid YAML)."""
    return json.dumps(value, ensure_ascii=False)


def upsert_block(text: str, body: str) -> str:
    block = f"{MARK_START}\n{body.strip()}\n{MARK_END}"
    if MARK_START in text and MARK_END in text:
        pre = text.split(MARK_START, 1)[0]
        post = text.split(MARK_END, 1)[1]
        return pre + block + post
    if not text.strip():
        return block + "\n"
    return text.rstrip() + "\n\n" + block + "\n"


def remove_block(text: str) -> str:
    if MARK_START not in text or MARK_END not in text:
        return text
    pre = text.split(MARK_START, 1)[0]
    post = text.split(MARK_END, 1)[1]
    if pre.strip() and post.strip():
        result = pre.rstrip() + "\n\n" + post.lstrip()
    else:
        result = pre.rstrip() + post.lstrip() if pre.strip() else post.lstrip()
    return result.rstrip() + "\n" if result.strip() else ""


def quote_cmd(parts: list[str]) -> str:
    if os.name == "nt":
        return subprocess.list2cmdline(parts)
    return " ".join(shlex.quote(p) for p in parts)


def powershell_cmd(parts: list[str]) -> str:
    quoted = ["'" + p.replace("'", "''") + "'" for p in parts]
    return "& " + " ".join(quoted)


def after_write_text(brain: str, hooks_on: bool) -> str:
    """The sentence skills and agents show about keeping index.md / log.md fresh."""
    if hooks_on:
        return ("Index and log are refreshed automatically after each vault write (hooks). "
                f"If they look stale, run `{brain} reindex`.")
    return (f"After writing or moving vault files, run `{brain} after-write <path>...` "
            "to refresh index.md and log.md.")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def is_within(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except ValueError:
        return False


# --- the installer state machine -----------------------------------------------------

class Installer:
    """Performs (or, in dry-run mode, only prints) every filesystem change."""

    def __init__(self, home: Path, dry_run: bool, force: bool, old_manifest: dict):
        self.home = home
        self.dry_run = dry_run
        self.force = force
        self.old_files: dict[str, str] = old_manifest.get("files", {})
        self.old_blocks: dict[str, dict] = {b["path"]: b for b in old_manifest.get("blocks", [])}
        self.old_settings: dict[str, dict] = old_manifest.get("settings", {})
        self.files: dict[str, str] = {}
        self.blocks: list[dict] = []
        self.settings: dict[str, dict] = {}
        self.hook_files: list[str] = []
        self.warnings: list[str] = []
        self.stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        self.stop_dirs = {
            home, home / ".claude", home / ".copilot",
            home / ".claude" / "skills", home / ".claude" / "agents",
            home / ".copilot" / "skills", home / ".copilot" / "agents", home / ".copilot" / "hooks",
        }

    # -- output

    def log(self, tag: str, msg: str) -> None:
        prefix = "(dry-run) " if self.dry_run and tag not in ("same", "skip") else ""
        print(f"  {prefix}[{tag}] {msg}")

    def warn(self, msg: str) -> None:
        self.warnings.append(msg)
        print(f"  [warn] {msg}")

    # -- primitives

    def backup(self, path: Path) -> None:
        if not path.exists():
            return
        dest = path.with_name(f"{path.name}.bak-second-brain-{self.stamp}")
        if not self.dry_run and not dest.exists():
            shutil.copy2(path, dest)
        self.log("backup", str(dest))

    def _write(self, path: Path, data: bytes) -> None:
        if self.dry_run:
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(f".{path.name}.tmp-second-brain")
        tmp.write_bytes(data)
        os.replace(tmp, path)

    def mkdir(self, path: Path) -> None:
        if path.is_dir():
            return
        self.log("mkdir", str(path))
        if not self.dry_run:
            path.mkdir(parents=True, exist_ok=True)

    def write_managed(self, path: Path, content: str | bytes) -> None:
        data = content.encode("utf-8") if isinstance(content, str) else content
        new_sha = sha256_bytes(data)
        key = str(path)
        old_sha = self.old_files.get(key)
        if path.exists():
            cur = sha256_file(path)
            if cur == new_sha:
                self.files[key] = new_sha
                self.log("same", key)
                return
            if not self.force:
                if old_sha is None:
                    self.warn(f"{key} exists and was not installed by second-brain; "
                              "left as is (re-run with --force to replace it)")
                    return
                if cur != old_sha:
                    self.warn(f"{key} was edited locally; kept your version "
                              "(re-run with --force to take the new one)")
                    self.files[key] = old_sha
                    return
            if old_sha is None or cur != old_sha:
                self.backup(path)
            tag = "update"
        else:
            tag = "create"
        self._write(path, data)
        self.files[key] = new_sha
        self.log(tag, key)

    def write_user_file(self, path: Path, content: str | bytes) -> None:
        """Create a user-owned file once. Never overwrites, never tracked."""
        if path.exists():
            return
        data = content.encode("utf-8") if isinstance(content, str) else content
        self._write(path, data)
        self.log("create", str(path))

    def upsert_block_in(self, path: Path, body: str, track: bool = True) -> None:
        current = path.read_text(encoding="utf-8") if path.exists() else ""
        updated = upsert_block(current, body)
        if track:
            old = self.old_blocks.get(str(path))
            created = old["created"] if old else not path.exists()
            self.blocks.append({"path": str(path), "created": created})
        if updated == current:
            self.log("same", f"{path} (second-brain block)")
            return
        self.backup(path)
        self._write(path, updated.encode("utf-8"))
        self.log("update" if current else "create", f"{path} (second-brain block)")

    def remove_block_from(self, path: Path, created: bool) -> None:
        if not path.exists():
            return
        current = path.read_text(encoding="utf-8")
        updated = remove_block(current)
        if updated == current:
            return
        self.backup(path)
        if created and not updated.strip():
            if not self.dry_run:
                path.unlink()
            self.log("remove", str(path))
        else:
            self._write(path, updated.encode("utf-8"))
            self.log("update", f"{path} (block removed)")

    def write_json(self, path: Path, data: dict) -> None:
        self.backup(path)
        self._write(path, (json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))
        self.log("update", str(path))

    def remove_file(self, path: Path) -> None:
        if not path.exists():
            return
        self.log("remove", str(path))
        if not self.dry_run:
            path.unlink()
            self.prune(path.parent)

    def prune(self, directory: Path) -> None:
        """Remove now-empty directories upward, stopping at well-known roots."""
        for d in [directory, *directory.parents]:
            if d in self.stop_dirs or not is_within(d, self.home) or d == self.home:
                return
            try:
                d.rmdir()
            except OSError:
                return

    def remove_stale(self) -> None:
        """Managed files from a previous install that this install no longer writes."""
        for key, sha in self.old_files.items():
            if key in self.files:
                continue
            path = Path(key)
            if not path.exists():
                continue
            if sha256_file(path) == sha or self.force:
                self.remove_file(path)
            else:
                self.warn(f"{key} is no longer managed but was edited locally; left in place")

    # -- shared install steps

    def install_skills(self, core_dir: Path, dest: Path, ctx: dict, tool: str = "") -> None:
        """Install every core skill. A SKILL.md with `adapters: [a, b]` in its frontmatter
        is installed only for those tools (the line itself is removed from the output)."""
        for skill_dir in sorted(p for p in (core_dir / "skills").iterdir() if p.is_dir()):
            skill_md = skill_dir / "SKILL.md"
            if skill_md.is_file():
                meta, _ = split_frontmatter(skill_md.read_text(encoding="utf-8"))
                only = meta.get("adapters")
                if isinstance(only, str):
                    only = [only]
                if only and tool not in only:
                    self.log("skip", f"skill {skill_dir.name}: {', '.join(only)} only")
                    continue
            for src in sorted(skill_dir.rglob("*")):
                if src.is_file():
                    target = dest / skill_dir.name / src.relative_to(skill_dir)
                    text = render(src.read_text(encoding="utf-8"), ctx)
                    if src == skill_md:
                        text = re.sub(r"(?m)^adapters:.*\n", "", text, count=1)
                    self.write_managed(target, text)

    def manifest(self, version: str) -> dict:
        return {
            "version": version,
            "files": dict(sorted(self.files.items())),
            "blocks": self.blocks,
            "settings": self.settings,
            "hook_files": self.hook_files,
        }
