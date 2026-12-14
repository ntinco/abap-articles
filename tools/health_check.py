#!/usr/bin/env python3
"""Publication contracts of `_posts/`: EN/DE/ES sets, front matter, and the visible anonymization note; workflow actions
pinned to a commit SHA."""
from __future__ import annotations

import json
import re
import sys
from collections import defaultdict
from pathlib import Path

import yaml  # PyYAML, pinned in tools/requirements.txt

ROOT = Path(__file__).resolve().parents[1]
LANGS = {"en", "de", "es"}
KEYS = ("layout", "title", "date", "lang", "categories", "description", "translations")
# an action pinned to a full commit SHA (ai/upstreams.json moves pins), or a Docker action pinned to its image digest
PINNED = re.compile(r"[^@\s]+@[0-9a-f]{40}|docker://[^@\s]+@sha256:[0-9a-f]{64}")


def uses_values(node) -> list[str]:
    """Every `uses:` string of a parsed workflow, block or flow style, quoted or not."""
    if isinstance(node, dict):
        return [v for k, v in node.items() if k == "uses" and isinstance(v, str)] + \
            [u for k, v in node.items() if k != "uses" for u in uses_values(v)]
    return [u for v in node for u in uses_values(v)] if isinstance(node, list) else []


def unpinned_actions(root: Path) -> list[str]:
    """Every `uses:` of a workflow not pinned to a full commit SHA or image digest (a local `./` action is exempt)."""
    found: list[str] = []
    for path in sorted((root / ".github" / "workflows").glob("*.y*ml")):
        try:
            refs = uses_values(yaml.safe_load(path.read_text(encoding="utf-8")))
        except yaml.YAMLError as exc:
            found.append(f"{path.relative_to(root)}: workflow is not valid YAML: {str(exc).splitlines()[0]}")
            continue
        found += [f"{path.relative_to(root)}: {ref} is not pinned: use owner/action@<40-hex sha> # vX.Y.Z "
                  f"or docker://image@sha256:<64-hex>" for ref in refs
                  if not ref.startswith("./") and not PINNED.fullmatch(ref.strip())]
    return found


def front_matter(text: str) -> tuple[dict, str]:
    """The Jekyll front matter as PyYAML reads it, and the body; ({}, text) without a closed `---` block."""
    parts = text.split("---\n", 2) if text.startswith("---\n") else []
    if len(parts) < 3:
        return {}, text
    data = yaml.safe_load(parts[1]) or {}
    if not isinstance(data, dict):
        raise yaml.YAMLError("front matter must be a mapping")
    return data, parts[2]


def problems(root: Path = ROOT) -> list[str]:
    found: list[str] = []
    by_date: dict[str, set[str]] = defaultdict(set)
    posts = sorted((root / "_posts").glob("*.md"))
    if not posts:
        found.append("no canonical posts found")
    for path in posts:
        match = re.fullmatch(r"(\d{4}-\d{2}-\d{2})-(en|de|es)-[a-z0-9-]+\.md", path.name)
        if not match:
            found.append(f"{path.name}: filename must be date-lang-lowercase-ascii-slug")
            continue
        day, lang = match.groups()
        by_date[day].add(lang)
        try:
            fm, body = front_matter(path.read_text(encoding="utf-8"))
        except yaml.YAMLError as exc:
            found.append(f"{path.name}: front matter is not valid YAML: {str(exc).splitlines()[0]}")
            continue
        found += [f"{path.name}: missing front matter {key}" for key in KEYS if key not in fm]
        if fm.get("lang") != lang:
            found.append(f"{path.name}: lang {fm.get('lang')!r} does not match filename")
        if fm.get("layout") != "article":
            found.append(f"{path.name}: layout must be article")
        translations = fm.get("translations") or []
        translated = {t.get("lang") for t in (translations if isinstance(translations, list) else [translations])
                      if isinstance(t, dict)}
        found += [f"{path.name}: translations missing {missing}" for missing in sorted(LANGS - translated)]
        if 'class="note"' not in body:
            found.append(f"{path.name}: missing visible production-protection note")
    found += [f"{day}: publication set must contain EN/DE/ES, found {sorted(langs)}"
              for day, langs in by_date.items() if langs != LANGS]
    return found + unpinned_actions(root)


def main(argv: list[str] | None = None) -> int:
    import cli_kit  # noqa: PLC0415  agent-core shared: a wrong call gets its call forms and --contract (E3)
    parser = cli_kit.parser(None, ["python3 ~/gh/abap-articles/tools/health_check.py [--json]"], description=__doc__,
                            allow_abbrev=True, exits={0: "every publication contract holds",
                                                      1: "problems found: one FAIL line each, or `problems` in --json"})
    parser.add_argument("--json", action="store_true", help="print {posts, sets, problems} as JSON")
    args = parser.parse_args(argv)
    found = problems()
    posts = sorted((ROOT / "_posts").glob("*.md"))
    sets = len({p.name[:10] for p in posts})
    if args.json:
        print(json.dumps({"posts": len(posts), "sets": sets, "problems": found}, indent=1))
    else:
        print("\n".join(f"FAIL {p}" for p in found) or f"HEALTH PASS: {len(posts)} posts in {sets} publication sets")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
