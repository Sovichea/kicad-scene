"""Check the engineering skill suite's local structure without third-party deps."""
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
SKILLS = ROOT / "skills"
EXPECTED = {
    "kicad-scene": 0,
    "kicad-engineering": 0,
    "kicad-optimizer": 6,
    "kicad-schematic": 16,
    "kicad-library": 8,
    "kicad-layout": 36,
    "kicad-si": 27,
    "kicad-pi": 10,
    "kicad-rf": 12,
    "kicad-analog": 12,
    "kicad-emc": 20,
    "kicad-power": 10,
    "kicad-thermal": 6,
    "kicad-manufacturing": 18,
    "kicad-simulation": 10,
    "mechanical-enclosure": 16,
    "mechanical-additive": 14,
    "mechanical-fastening": 12,
    "mechanical-materials": 10,
    "mechanical-dfm": 12,
    "mechanical-simulation": 10,
}

def main():
    errors = []
    count = 0
    indexes = 0
    for name, expected in EXPECTED.items():
        directory = SKILLS / name
        skill = directory / "SKILL.md"
        if not skill.is_file():
            errors.append(f"missing {skill}")
            continue
        content = skill.read_text(encoding="utf-8")
        m = re.match(r"\A---\n(.*?)\n---\n", content, re.S)
        if not m or not re.search(r"^name: " + re.escape(name) + r"$", m.group(1), re.M):
            errors.append(f"invalid skill name/frontmatter: {skill}")
        else:
            desc = re.search(r"^description: (.+)$", m.group(1), re.M)
            if not desc or not 1 <= len(desc.group(1)) <= 1024:
                errors.append(f"invalid description: {skill}")
        if name not in {"kicad-engineering", "kicad-scene"}:
            refs = sorted((directory / "references").glob("*/*.md"))
            topics = [p for p in refs if p.name != "index.md"]
            indexes += len(refs) - len(topics)
            count += len(topics)
            if len(topics) != expected:
                errors.append(f"{name}: expected {expected} topics, got {len(topics)}")
            for p in topics:
                body = p.read_text(encoding="utf-8")
                for section in ("## Engineering practice", "## Inspection and acceptance", "## Limits", "## References"):
                    if section not in body:
                        errors.append(f"{p}: missing {section}")
                if p.relative_to(directory).as_posix() not in content:
                    errors.append(f"{p}: not linked directly from SKILL.md")
    for p in SKILLS.rglob("*.md"):
        body = p.read_text(encoding="utf-8")
        for target in re.findall(r"\[[^\]\n]+\]\(([^)\s]+)\)", body):
            if target.startswith(("https://", "http://", "#", "mailto:")):
                continue
            rel = target.split("#", 1)[0]
            if rel and not (p.parent / rel).exists():
                errors.append(f"{p}: broken relative link {target}")
    if count != 265 or indexes != 26:
        errors.append(f"coverage mismatch: {count} topics, {indexes} indexes")
    for error in errors:
        print(error, file=sys.stderr)
    print(f"skills={len(EXPECTED)} specialist_topics={count} topic_indexes={indexes} errors={len(errors)}")
    return 1 if errors else 0

if __name__ == "__main__":
    raise SystemExit(main())
