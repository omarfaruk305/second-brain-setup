#!/usr/bin/env python3
"""vault_lint - health check for a second-brain vault.

Adapted from `scripts/vault-lint.py` in claude-obsidian-kit
(https://github.com/selmakcby/claude-obsidian-kit), MIT License,
Copyright (c) 2026 Selma. See NOTICE in the setup repo.

Changes from the original:
- defaults follow this setup's conventions (type, created, status, summary)
- `--no-audit` globs: files that links resolve against but that are not audited
  (raw/, _templates/, archive/ by default)
- `--relaxed-glob` / `--relaxed-fields`: inbox notes need fewer fields
- links from generated files (index.md, log.md) do not count as inbound links,
  otherwise the generated index would hide every orphan

Read-only unless you pass --write-report.

    python3 vault_lint.py path/to/vault
    python3 vault_lint.py . --json
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import os
import re
import sys
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta

# --- link + frontmatter parsing -------------------------------------------------

FENCE = re.compile(r"^(\s*)(```|~~~)")
INLINE_CODE = re.compile(r"`[^`\n]*`")
WIKILINK = re.compile(r"\[\[([^\[\]]+?)\]\]")
FM_DELIM = "---"

ENTRY_FILES = ("index.md", "readme.md", "log.md", "moc.md", "agents.md", "claude.md")
GENERATED_FILES = ("index.md", "log.md")


def strip_code(text: str) -> str:
    """Remove fenced and inline code. Obsidian ignores links inside code, so do we."""
    out, in_fence, fence_tok = [], False, ""
    for line in text.splitlines():
        m = FENCE.match(line)
        if m:
            tok = m.group(2)
            if not in_fence:
                in_fence, fence_tok = True, tok
            elif tok == fence_tok:
                in_fence = False
            out.append("")
            continue
        out.append("" if in_fence else INLINE_CODE.sub("", line))
    return "\n".join(out)


def parse_frontmatter(text: str) -> dict:
    """Minimal YAML-subset parser: `key: value` and `- item` lists."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != FM_DELIM:
        return {}
    body: list[str] = []
    for line in lines[1:]:
        if line.strip() == FM_DELIM:
            break
        body.append(line)
    fm: dict[str, object] = {}
    key = None
    for line in body:
        if re.match(r"^\s*-\s+", line) and key:
            fm.setdefault(key, [])
            if isinstance(fm[key], list):
                fm[key].append(re.sub(r"^\s*-\s+", "", line).strip())
            continue
        m = re.match(r"^([A-Za-z_][\w-]*)\s*:\s*(.*)$", line)
        if m:
            key, val = m.group(1), m.group(2).strip()
            fm[key] = val if val else []
    return fm


def link_targets(text: str):
    """Yield (target, raw) for each wikilink, normalised the way Obsidian resolves."""
    for m in WIKILINK.finditer(strip_code(text)):
        raw = m.group(1)
        # alias: [[target|Alias]]; inside a table the pipe is escaped as \|
        target = raw.replace("\\|", "|").split("|")[0].strip()
        target = target.split("#")[0].split("^")[0].strip()
        if target:
            yield target, raw


# --- vault model ----------------------------------------------------------------

class Vault:
    """Two sets:

    - `notes`     - what gets audited
    - `all_files` - what links resolve against (the whole vault)
    """

    def __init__(self, root: str, excludes: list[str], note_globs: list[str] | None = None,
                 no_audit: list[str] | None = None):
        self.root = os.path.abspath(root)
        self.excludes = excludes + [".obsidian/*", ".git/*", "node_modules/*"]
        self.note_globs = note_globs or []
        self.no_audit = no_audit or []
        self.notes: dict[str, str] = {}
        self.all_files: set[str] = set()
        self._load()

    @staticmethod
    def _match(rel: str, globs: list[str]) -> bool:
        r = rel.replace(os.sep, "/")
        return any(fnmatch.fnmatch(r, g) or r.startswith(g.rstrip("*").rstrip("/") + "/")
                   for g in globs)

    def _audited(self, rel: str) -> bool:
        if self.no_audit and self._match(rel, self.no_audit):
            return False
        if not self.note_globs:
            return True
        return self._match(rel, self.note_globs)

    def _excluded(self, rel: str) -> bool:
        r = rel.replace(os.sep, "/")
        return any(fnmatch.fnmatch(r, p) or r.startswith(p.rstrip("*")) for p in self.excludes)

    def _load(self):
        for dirpath, dirnames, filenames in os.walk(self.root):
            dirnames[:] = [d for d in dirnames if d not in (".git", ".obsidian", "node_modules")]
            for fn in filenames:
                full = os.path.join(dirpath, fn)
                rel = os.path.relpath(full, self.root)
                if self._excluded(rel):
                    continue
                self.all_files.add(rel)
                if fn.endswith(".md") and self._audited(rel):
                    try:
                        with open(full, encoding="utf-8", errors="replace") as fh:
                            self.notes[rel] = fh.read()
                    except OSError:
                        pass

    def resolve(self, target: str, from_rel: str = "") -> tuple:
        """Mimic Obsidian's resolution. Returns (path_or_None, ambiguous).

        Order: exact relative path -> same folder as the linking note -> shallowest
        path -> lexicographic. `ambiguous` is True when the basename was not unique.
        """
        norm = target.replace("\\", "/").lower()
        for cand in (norm, norm + ".md"):
            for rel in sorted(self.all_files):
                if rel.replace(os.sep, "/").lower() == cand:
                    return rel, False

        base = os.path.basename(norm)
        matches = []
        for rel in self.all_files:
            name = os.path.basename(rel).lower()
            stem = name[:-3] if name.endswith(".md") else name
            if stem == base or name == base:
                matches.append(rel)
        if not matches:
            return None, False
        if len(matches) == 1:
            return matches[0], False

        here = os.path.dirname(from_rel)
        matches.sort(key=lambda r: (os.path.dirname(r) != here, r.count(os.sep), r.lower()))
        return matches[0], True


# --- checks ---------------------------------------------------------------------

def _fields(csv: str) -> list[str]:
    return [f.strip() for f in csv.split(",") if f.strip()]


def run(v: Vault, args) -> dict:
    required = _fields(args.fields)
    relaxed = _fields(args.relaxed_fields)
    src_fields = _fields(args.source_fields)
    stale_status = _fields(args.stale_status)

    inbound: dict[str, set[str]] = defaultdict(set)
    broken: list[tuple[str, str]] = []
    ambiguous: Counter = Counter()
    unresolved_counts: Counter = Counter()
    total_links = 0

    for rel, text in v.notes.items():
        generated = os.path.basename(rel).lower() in GENERATED_FILES
        for target, _raw in link_targets(text):
            total_links += 1
            hit, amb = v.resolve(target, rel)
            if amb:
                ambiguous[target] += 1
            if hit:
                if hit != rel and not generated:
                    inbound[hit].add(rel)
            else:
                broken.append((rel, target))
                unresolved_counts[target] += 1

    orphans = sorted(r for r in v.notes if not inbound.get(r) and not _is_entry(r))

    fm_violations = []
    stale = []
    bad_sources = []
    cutoff = date.today() - timedelta(days=args.stale_days)
    for rel, text in v.notes.items():
        if _is_entry(rel):
            continue
        fm = parse_frontmatter(text)
        need = relaxed if (args.relaxed_glob and Vault._match(rel, args.relaxed_glob)) else required
        missing = [f for f in need if f not in fm or fm.get(f) in ("", [], "''", '""')]
        if missing:
            fm_violations.append((rel, missing))
        d = _as_date(fm.get(args.date_field))
        status = str(fm.get("status") or "").strip().lower()
        if d and d < cutoff and status in stale_status:
            stale.append((rel, d.isoformat(), status))
        for sf in src_fields:
            val = fm.get(sf)
            for p in (val if isinstance(val, list) else [val] if val else []):
                p = str(p).strip().strip("'\"")
                if not p or p.startswith(("http://", "https://")):
                    continue
                # placeholders such as "conversation|user|raw/..." are not paths
                if "|" in p or p.startswith("<") or " or " in p:
                    continue
                # external references are outside the vault by definition
                if p.startswith(("~", "/")) or ": " in p:
                    continue
                # provenance words ("conversation", "user") are not locations
                if "/" not in p and not re.search(r"\.[A-Za-z0-9]{1,5}$", p):
                    continue
                if not os.path.exists(os.path.join(v.root, p)):
                    bad_sources.append((rel, p))

    missing_concepts = [(t, c) for t, c in unresolved_counts.most_common()
                        if c >= args.concept_threshold]

    conflicts = []
    pat = re.compile(r">\s*\[!" + re.escape(args.conflict_callout) + r"\]", re.I)
    for rel, text in v.notes.items():
        n = len(pat.findall(strip_code(text)))
        if n:
            conflicts.append((rel, n))

    hubs = sorted(((len(s), r) for r, s in inbound.items()), reverse=True)[:10]

    score = max(0, min(100, 100
                       - len(broken) * 10
                       - len(orphans) * 3
                       - len(stale) * 1
                       - len(missing_concepts) * 5
                       - (sum(n for _, n in conflicts) * 20 if args.score_conflicts else 0)
                       - len(fm_violations) * 5))

    return {
        "vault": v.root,
        "generated": date.today().isoformat(),
        "notes": len(v.notes),
        "files": len(v.all_files),
        "links": total_links,
        "links_per_note": round(total_links / len(v.notes), 1) if v.notes else 0,
        "score": score,
        "broken": broken,
        "orphans": orphans,
        "stale": stale,
        "missing_concepts": missing_concepts,
        "frontmatter_violations": fm_violations,
        "conflicts": conflicts,
        "bad_sources": bad_sources,
        "hubs": hubs,
        "ambiguous": ambiguous.most_common(),
    }


def _is_entry(rel: str) -> bool:
    return os.path.basename(rel).lower() in ENTRY_FILES and os.sep not in rel and "/" not in rel


def _as_date(val):
    if not val or isinstance(val, list):
        return None
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})", str(val))
    if not m:
        return None
    try:
        return datetime(int(m.group(1)), int(m.group(2)), int(m.group(3))).date()
    except ValueError:
        return None


# --- report ---------------------------------------------------------------------

BANDS = [(90, "Healthy"), (70, "Minor debt"), (50, "Needs attention"), (0, "Cleanup overdue")]


def band(score: int) -> str:
    return next(label for threshold, label in BANDS if score >= threshold)


def render(r: dict) -> str:
    o = []
    a = o.append
    a(f"# Vault Health Report - {r['generated']}\n")
    a(f"**Vault:** `{r['vault']}`  ")
    a(f"**Notes audited:** {r['notes']}  ")
    a(f"**Links:** {r['links']} ({r['links_per_note']} per note)  ")
    a(f"**Health score:** {r['score']} / 100 - {band(r['score'])}\n")

    if r["conflicts"]:
        total = sum(n for _, n in r["conflicts"])
        a(f"## CRITICAL\n\n### Flagged contradictions ({total} across {len(r['conflicts'])} notes)\n")
        a("These are marked, not silently resolved. They still need a human decision.\n")
        for rel, n in sorted(r["conflicts"], key=lambda x: -x[1])[:15]:
            a(f"- `{rel}` - {n}")
        a("")

    if r["broken"] or r["bad_sources"]:
        a("## HIGH\n")
    if r["broken"]:
        a(f"### Broken links ({len(r['broken'])})\n")
        for rel, t in r["broken"][:25]:
            a(f"- `{rel}` -> `[[{t}]]` - create the page or fix the link")
        if len(r["broken"]) > 25:
            a(f"- ...and {len(r['broken']) - 25} more")
        a("")
    if r["bad_sources"]:
        a(f"### Unverifiable sources ({len(r['bad_sources'])})\n")
        a("A note cites a source path that does not exist. This catches invented citations.\n")
        for rel, p in r["bad_sources"][:25]:
            a(f"- `{rel}` cites `{p}` - not found")
        a("")

    if r["orphans"] or r["missing_concepts"] or r["frontmatter_violations"] or r["ambiguous"]:
        a("## MEDIUM\n")
    if r["orphans"]:
        a(f"### Orphan notes ({len(r['orphans'])})\n")
        for rel in r["orphans"][:25]:
            a(f"- `{rel}` - no incoming links; link it from a related page or archive it")
        a("")
    if r["missing_concepts"]:
        a(f"### Missing pages ({len(r['missing_concepts'])})\n")
        for t, c in r["missing_concepts"][:25]:
            a(f"- `[[{t}]]` - referenced {c}x, no page")
        a("")
    if r["frontmatter_violations"]:
        a(f"### Frontmatter violations ({len(r['frontmatter_violations'])})\n")
        for rel, missing in r["frontmatter_violations"][:25]:
            a(f"- `{rel}` - missing: {', '.join(missing)}")
        a("")
    if r["ambiguous"]:
        a(f"### Ambiguous link targets ({len(r['ambiguous'])})\n")
        a("Several files share this name; use a vault-relative path link instead.\n")
        for t, c in r["ambiguous"][:15]:
            a(f"- `[[{t}]]` - {c}x")
        a("")

    if r["stale"]:
        a(f"## LOW\n\n### Stale drafts ({len(r['stale'])})\n")
        for rel, d, st in r["stale"][:25]:
            a(f"- `{rel}` - {d}, status `{st}`; accept, deprecate or update")
        a("")

    if r["hubs"]:
        a("## Hubs - most linked-to notes\n")
        a("| Note | Inbound |")
        a("|---|---|")
        for n, rel in r["hubs"]:
            a(f"| `{rel}` | {n} |")
        a("")
    return "\n".join(o)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Health check for a second-brain vault.")
    p.add_argument("vault", nargs="?", default=".", help="path to the vault root")
    p.add_argument("--fields", default="type,created,status,summary",
                   help="required frontmatter fields")
    p.add_argument("--relaxed-glob", action="append", default=None, metavar="GLOB",
                   help="paths that only need --relaxed-fields (default: inbox/*)")
    p.add_argument("--relaxed-fields", default="type,created")
    p.add_argument("--date-field", default="created")
    p.add_argument("--source-fields", default="source",
                   help="frontmatter fields holding source paths to verify on disk")
    p.add_argument("--conflict-callout", default="conflict")
    p.add_argument("--score-conflicts", action="store_true",
                   help="penalise flagged contradictions (-20 each)")
    p.add_argument("--concept-threshold", type=int, default=3)
    p.add_argument("--stale-days", type=int, default=90)
    p.add_argument("--stale-status", default="draft")
    p.add_argument("--notes", action="append", default=[], metavar="GLOB",
                   help="restrict the audit to these paths (repeatable)")
    p.add_argument("--no-audit", action="append", default=None, metavar="GLOB",
                   help="resolve links against these but do not audit them "
                        "(default: raw/*, _templates/*, archive/*)")
    p.add_argument("--exclude", action="append", default=[], metavar="GLOB")
    p.add_argument("--json", action="store_true", help="emit raw findings as JSON")
    p.add_argument("--write-report", metavar="FILE")
    p.add_argument("--fail-under", type=int, default=None)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.relaxed_glob is None:
        args.relaxed_glob = ["inbox/*"]
    if args.no_audit is None:
        args.no_audit = ["raw/*", "_templates/*", "archive/*"]

    if not os.path.isdir(args.vault):
        print(f"vault_lint: not a directory: {args.vault}", file=sys.stderr)
        return 2

    v = Vault(args.vault, args.exclude, args.notes, args.no_audit)
    if not v.notes:
        print(f"vault_lint: no markdown notes found under {v.root}", file=sys.stderr)
        return 2

    r = run(v, args)
    print(json.dumps(r, indent=2, ensure_ascii=False, default=list) if args.json else render(r))

    if args.write_report:
        with open(args.write_report, "w", encoding="utf-8") as fh:
            fh.write(render(r) + "\n")
        print(f"\nreport written to {args.write_report}", file=sys.stderr)

    if args.fail_under is not None and r["score"] < args.fail_under:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
