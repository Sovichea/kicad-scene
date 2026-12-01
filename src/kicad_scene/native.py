"""Optional native KiCad ERC/DRC verification.

Core features do not import KiCad.  This module runs `kicad-cli` only when
explicitly requested and keeps native findings separate from the internal
scene findings.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from .scene import Item, Scene

DEFAULT_CLI = Path(r"C:/Program Files/KiCad/10.0/bin/kicad-cli.exe")


class NativeError(RuntimeError):
    pass


@dataclass(slots=True)
class NativeFinding:
    source: str
    severity: str
    type: str
    description: str
    uuid: str
    matched_uid: str | None = None
    item_label: str | None = None

    def to_dict(self) -> dict:
        return {
            "source": self.source,
            "severity": self.severity,
            "type": self.type,
            "description": self.description,
            "uuid": self.uuid,
            "matched_uid": self.matched_uid,
            "item": self.item_label,
        }


@dataclass(slots=True)
class NativeReport:
    cli: str | None = None
    version: str | None = None
    erc: list[NativeFinding] = field(default_factory=list)
    drc: list[NativeFinding] = field(default_factory=list)
    diagnostic: str | None = None

    @property
    def available(self) -> bool:
        return self.diagnostic is None and self.cli is not None

    def counts(self, findings: list[NativeFinding]) -> tuple[int, int]:
        matched = sum(1 for finding in findings if finding.matched_uid)
        return len(findings), matched

    def to_dict(self) -> dict:
        return {
            "cli": self.cli,
            "version": self.version,
            "available": self.available,
            "diagnostic": self.diagnostic,
            "erc": [finding.to_dict() for finding in self.erc],
            "drc": [finding.to_dict() for finding in self.drc],
        }


def discover(explicit: str | Path | None = None) -> Path | None:
    if explicit:
        path = Path(explicit)
        return path if path.is_file() else None
    env = os.environ.get("KICAD_CLI")
    if env:
        path = Path(env)
        if path.is_file():
            return path
    if DEFAULT_CLI.is_file():
        return DEFAULT_CLI
    found = shutil.which("kicad-cli")
    return Path(found) if found else None


def _extract(payload: dict, source: str) -> list[dict]:
    if source == "erc":
        result = []
        for sheet in payload.get("sheets", []):
            result.extend(sheet.get("violations", []))
        return result
    return payload.get("violations", [])


def _finding(source: str, entry: dict) -> NativeFinding:
    items = entry.get("items") or []
    uuid = str(items[0].get("uuid", "")) if items else ""
    return NativeFinding(
        source=source,
        severity=str(entry.get("severity", "")),
        type=str(entry.get("type", "")),
        description=str(entry.get("description", "")),
        uuid=uuid,
    )


def _associate(findings: list[NativeFinding], scene: Scene) -> None:
    items: dict[str, Item] = {item.uid: item for item in scene.items}
    for finding in findings:
        item = items.get(finding.uuid)
        if item is not None:
            finding.matched_uid = item.uid
            finding.item_label = item.label()


def _run(cli: Path, command: list[str], source: str, scene: Scene) -> list[NativeFinding]:
    with tempfile.TemporaryDirectory() as directory:
        output = Path(directory) / f"{source}.json"
        result = subprocess.run(
            [str(cli), *command[:-1], "--format", "json", "-o", str(output), command[-1]],
            capture_output=True,
            text=True,
        )
        if not output.exists():
            raise NativeError(f"{source} did not produce a report: {result.stderr.strip() or result.stdout.strip()}")
        payload = json.loads(output.read_text(encoding="utf-8"))
    findings = [_finding(source, entry) for entry in _extract(payload, source)]
    _associate(findings, scene)
    return findings


def verify(scene: Scene, cli_path: str | Path | None = None) -> NativeReport:
    report = NativeReport()
    cli = discover(cli_path)
    if cli is None:
        report.diagnostic = "kicad-cli not found; set KICAD_CLI or pass --kicad-cli"
        return report
    report.cli = str(cli)
    try:
        report.version = subprocess.check_output([str(cli), "version"], text=True).strip()
    except Exception as exc:
        report.diagnostic = f"could not query kicad-cli: {exc}"
        return report
    resolution = scene.meta.get("resolution", {})
    schematic = Path(resolution["schematic"]) if resolution.get("schematic") else None
    board = Path(resolution["board"]) if resolution.get("board") else None
    if schematic is None and board is None and scene.root:
        root = Path(scene.root)
        if root.suffix == ".kicad_pro":
            resolution = {}
        elif root.suffix == ".kicad_sch":
            schematic = root
        elif root.suffix == ".kicad_pcb":
            board = root
    try:
        if schematic is not None and schematic.is_file():
            report.erc = _run(cli, ["sch", "erc", str(schematic)], "erc", scene)
        if board is not None and board.is_file():
            report.drc = _run(cli, ["pcb", "drc", str(board)], "drc", scene)
    except Exception as exc:
        report.diagnostic = f"native verification failed: {exc}"
    return report


def report_text(report: NativeReport, limit: int = 8) -> str:
    if not report.available:
        return f"native: unavailable  {report.diagnostic}"
    lines = [f"native: kicad-cli {report.version}"]
    for source, findings in (("erc", report.erc), ("drc", report.drc)):
        total, matched = report.counts(findings)
        lines.append(f"{source}: {total} violations, {matched} matched, {total - matched} unmatched")
        unmatched = [finding for finding in findings if not finding.matched_uid]
        visible = unmatched[:limit] + [finding for finding in findings if finding.matched_uid][:limit]
        for finding in visible:
            label = finding.item_label or f"uuid {finding.uuid or '-'}"
            lines.append(f"  {finding.severity:<7} {finding.type:<24} {label}")
    return "\n".join(lines)
