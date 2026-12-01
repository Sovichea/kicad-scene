"""Text and Markdown reports."""

from __future__ import annotations

from collections import Counter

from .scene import SEVERITY_ORDER, Finding, Scene


def findings_text(scene: Scene, min_severity: str = "info", limit: int = 200) -> str:
    threshold = SEVERITY_ORDER.get(min_severity, 2)
    lines = []
    for finding in scene.sorted_findings():
        if SEVERITY_ORDER.get(finding.severity, 9) > threshold:
            continue
        lines.append(_finding_line(finding, scene))
        if len(lines) >= limit:
            lines.append(f"... {len(scene.findings) - limit} more findings")
            break
    if not lines:
        return "no findings"
    return "\n".join(lines)


def _finding_line(finding: Finding, scene: Scene) -> str:
    lines = [f"{finding.id} {finding.severity:<5} {finding.rule:<22} {finding.doc}: {finding.message}"]
    for uid in finding.uids:
        item = scene.item(uid)
        if item is None:
            continue
        lines.append(f"    {item.kind:<10} {item.label():<28} box {_box(item.box)}")
    if finding.hint:
        lines.append(f"    hint: {finding.hint}")
    return "\n".join(lines)


def _box(box) -> str:
    return f"{box.x0:.2f},{box.y0:.2f} {box.width:.2f}x{box.height:.2f}"


def report(scene: Scene, title: str = "kicad-scene report") -> str:
    counts = Counter()
    for finding in scene.findings:
        counts[(finding.rule, finding.severity)] += 1
    lines = [f"# {title}", ""]
    lines.append(f"- project: `{scene.project}`")
    lines.append(f"- root: `{scene.root}`")
    lines.append(f"- documents: {len(scene.docs)}")
    lines.append(f"- findings: {len(scene.findings)}")
    analysis = scene.analysis()
    lines.append(f"- analysis: {analysis['status']}")
    if scene.errors:
        lines.append(f"- parse errors: {len(scene.errors)}")
    config = scene.meta.get("rule_config")
    if config:
        lines.append("- rules: " + ", ".join(
            f"{key}={value:g} ({config['sources'].get(key, 'default')})"
            for key, value in config["values"].items()
            if key in config["sources"]
        ))
    lines.append("")
    lines.append("## Documents")
    lines.append("")
    lines.append("| document | kind | items | paper | bbox |")
    lines.append("| --- | --- | ---: | --- | --- |")
    for doc in scene.docs:
        box = doc.bbox()
        paper = f"{doc.paper[0]:.0f}x{doc.paper[1]:.0f}" if doc.paper[0] else ""
        lines.append(f"| {doc.name} | {doc.kind} | {len(doc.items)} | {paper} | {box.width:.1f}x{box.height:.1f} |")
    lines.append("")
    if counts:
        lines.append("## Findings by rule")
        lines.append("")
        lines.append("| rule | severity | count |")
        lines.append("| --- | --- | ---: |")
        for (rule, severity), count in sorted(counts.items(), key=lambda item: (SEVERITY_ORDER.get(item[0][1], 9), item[0][0])):
            lines.append(f"| `{rule}` | {severity} | {count} |")
        lines.append("")
        lines.append("## Findings")
        lines.append("")
        for finding in scene.sorted_findings():
            lines.append(f"### `{finding.id}` {finding.rule} ({finding.severity})")
            lines.append("")
            lines.append(f"{finding.doc}: {finding.message}")
            lines.append("")
            for uid in finding.uids:
                item = scene.item(uid)
                if item is None:
                    continue
                lines.append(f"- `{item.kind}` **{item.label()}** — `{_box(item.box)}`")
            if finding.hint:
                lines.append(f"- hint: {finding.hint}")
            lines.append("")
    else:
        lines.append("No findings.")
        lines.append("")
    if scene.errors:
        lines.append("## Parse errors")
        lines.append("")
        for error in scene.errors:
            lines.append(f"- {error}")
        lines.append("")
    if config:
        lines.append("## Rule configuration")
        lines.append("")
        lines.append("| rule | value | source |")
        lines.append("| --- | ---: | --- |")
        for key, value in config["values"].items():
            lines.append(f"| `{key}` | {value:g} | {config['sources'].get(key, 'default')} |")
        lines.append("")
        if config.get("warnings"):
            lines.append("Warnings:")
            lines.append("")
            for warning in config["warnings"]:
                lines.append(f"- {warning}")
            lines.append("")
        if config.get("unsupported"):
            lines.append("Unsupported project constraints:")
            lines.append("")
            for entry in config["unsupported"]:
                lines.append(f"- {entry}")
            lines.append("")
    return "\n".join(lines)


def index_text(scene: Scene) -> str:
    index = scene.index()
    lines = [f"# {index['project']}"]
    for doc in index["docs"]:
        counts = " ".join(f"{kind}={count}" for kind, count in sorted(doc["counts"].items()))
        lines.append(f"{doc['kind']:<10} {doc['name']:<28} items={sum(doc['counts'].values()):5} {counts}")
    if index["findings"]:
        lines.append("findings: " + " ".join(f"{rule}={count}" for rule, count in index["findings"].items()))
    analysis = index.get("analysis", {})
    if analysis.get("status") not in (None, "complete"):
        lines.append(f"analysis: {analysis.get('status')}  parse_errors={analysis.get('parse_errors', 0)}")
    return "\n".join(lines)


def estimate_tokens(text: str) -> int:
    return max(1, int(len(text) / 4 + 0.5))
