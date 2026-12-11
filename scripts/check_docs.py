"""Check public Markdown fences, local links, and heading anchors offline."""
from __future__ import annotations

import json
from pathlib import Path
import re
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]


def anchors(text: str) -> set[str]:
    found: set[str] = set()
    counts: dict[str, int] = {}
    for title in re.findall(r"(?m)^#{1,6}\s+(.+?)\s*#*\s*$", text):
        title = re.sub(r"\[([^]]+)\]\([^)]*\)", r"\1", title)
        slug = re.sub(r"[^\w\- ]", "", title.lower()).replace(" ", "-")
        count = counts.get(slug, 0)
        counts[slug] = count + 1
        found.add(f"{slug}-{count}" if count else slug)
    return found


def check() -> dict:
    files = sorted([*ROOT.glob("*.md"), *(ROOT / "docs").rglob("*.md")])
    errors: list[str] = []
    links = fences = 0
    for path in files:
        text = path.read_text(encoding="utf-8")
        opened = None
        visible = []
        for number, line in enumerate(text.splitlines(), 1):
            match = re.match(r"^\s*(`{3,}|~{3,})(.*)$", line)
            if match:
                marker, suffix = match.groups()
                if opened is None:
                    opened = (marker[0], len(marker), number)
                    fences += 1
                elif marker[0] == opened[0] and len(marker) >= opened[1] and not suffix.strip():
                    opened = None
                continue
            if opened is None:
                visible.append(line)
        if opened is not None:
            errors.append(f"{path.relative_to(ROOT)}:{opened[2]}: unclosed code fence")
        for destination in re.findall(r"!?\[[^\]]*\]\(([^\s)]+)(?:\s+\"[^\"]*\")?\)", "\n".join(visible)):
            links += 1
            parsed = urlsplit(destination)
            if parsed.scheme or parsed.netloc:
                continue
            target = (path.parent / unquote(parsed.path)).resolve() if parsed.path else path
            if not target.is_relative_to(ROOT) or not target.exists():
                errors.append(f"{path.relative_to(ROOT)}: missing/unsafe link {destination}")
            elif parsed.fragment and target.is_file() and target.suffix == ".md":
                if unquote(parsed.fragment) not in anchors(target.read_text(encoding="utf-8")):
                    errors.append(f"{path.relative_to(ROOT)}: missing anchor {destination}")
    return {"files": len(files), "links": links, "code_fences": fences, "errors": errors}


if __name__ == "__main__":
    report = check()
    print(json.dumps(report, indent=2))
    raise SystemExit(bool(report["errors"]))
