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
from typing import Iterable

from .scene import Item, Scene

DEFAULT_CLI = Path(r"C:/Program Files/KiCad/10.0/bin/kicad-cli.exe")
DEFAULT_TIMEOUT = 120.0


class NativeError(RuntimeError):
    pass


@dataclass(slots=True)
class NativeItem:
    uuid: str
    description: str = ""
    pos: dict | None = None
    matched_uid: str | None = None

    def to_dict(self) -> dict:
        return {
            "uuid": self.uuid,
            "description": self.description,
            "pos": self.pos,
            "matched_uid": self.matched_uid,
        }


@dataclass(slots=True)
class NativeFinding:
    source: str
    severity: str
    type: str
    description: str
    uuid: str
    matched_uid: str | None = None
    item_label: str | None = None
    category: str = "violation"
    items: list[NativeItem] = field(default_factory=list)
    uids: list[str] = field(default_factory=list)
    matched_uids: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "source": self.source,
            "category": self.category,
            "severity": self.severity,
            "type": self.type,
            "description": self.description,
            "uuid": self.uuid,
            "matched_uid": self.matched_uid,
            "item": self.item_label,
            "uids": self.uids,
            "matched_uids": self.matched_uids,
            "items": [item.to_dict() for item in self.items],
        }


@dataclass(slots=True)
class NativeCheck:
    source: str
    status: str
    findings: list[NativeFinding] = field(default_factory=list)
    diagnostic: str | None = None
    returncode: int | None = None
    collections: list[str] = field(default_factory=list)

    @property
    def completed(self) -> bool:
        return self.status in ("clean", "violations")

    def to_dict(self) -> dict:
        return {
            "source": self.source,
            "status": self.status,
            "completed": self.completed,
            "diagnostic": self.diagnostic,
            "returncode": self.returncode,
            "collections": list(self.collections),
            "count": len(self.findings),
            "findings": [finding.to_dict() for finding in self.findings],
        }


@dataclass(slots=True)
class NativeReport:
    cli: str | None = None
    version: str | None = None
    erc: list[NativeFinding] = field(default_factory=list)
    drc: list[NativeFinding] = field(default_factory=list)
    parity: list[NativeFinding] = field(default_factory=list)
    checks: dict[str, NativeCheck] = field(default_factory=dict)
    diagnostic: str | None = None

    @property
    def available(self) -> bool:
        return self.diagnostic is None and self.cli is not None

    @property
    def findings(self) -> list[NativeFinding]:
        return [*self.erc, *self.drc, *self.parity]

    @property
    def clean(self) -> bool:
        return self.available and not self.findings and all(check.status in ("clean", "not_run", "not_applicable") for check in self.checks.values())

    def counts(self, findings: Iterable[NativeFinding]) -> tuple[int, int]:
        entries = list(findings)
        matched = sum(1 for finding in entries if finding.matched_uids or finding.matched_uid)
        return len(entries), matched

    def to_dict(self) -> dict:
        return {
            "cli": self.cli,
            "version": self.version,
            "available": self.available,
            "clean": self.clean,
            "diagnostic": self.diagnostic,
            "erc": [finding.to_dict() for finding in self.erc],
            "drc": [finding.to_dict() for finding in self.drc],
            "parity": [finding.to_dict() for finding in self.parity],
            "checks": {key: check.to_dict() for key, check in self.checks.items()},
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
    """Backward-compatible extraction of ordinary violations only."""
    if source == "erc":
        result = []
        for sheet in payload.get("sheets", []):
            result.extend(sheet.get("violations", []))
        return result
    return payload.get("violations", [])


def _extract_categories(payload: dict, source: str) -> list[tuple[str, dict]]:
    """Every native result collection, with its category preserved."""
    result: list[tuple[str, dict]] = []
    if source == "erc":
        for sheet in payload.get("sheets", []):
            result.extend(("violation", entry) for entry in sheet.get("violations", []))
        return result
    result.extend(("violation", entry) for entry in payload.get("violations", []))
    result.extend(("unconnected", entry) for entry in payload.get("unconnected_items", []))
    result.extend(("parity", entry) for entry in payload.get("schematic_parity", []))
    return result


def _collections(payload: dict, source: str) -> list[str]:
    """Names of the native result collections present in a parsed report."""
    if source == "erc":
        return ["violations"] if any("violations" in sheet for sheet in payload.get("sheets", [])) else []
    return [name for name in ("violations", "unconnected_items", "schematic_parity") if name in payload]


def _finding(source: str, entry: dict, category: str = "violation") -> NativeFinding:
    raw_items = entry.get("items") or []
    items = [
        NativeItem(
            uuid=str(item.get("uuid", "")),
            description=str(item.get("description", "")),
            pos=item.get("pos") if isinstance(item.get("pos"), dict) else None,
        )
        for item in raw_items
    ]
    uids = [item.uuid for item in items if item.uuid]
    first = uids[0] if uids else ""
    return NativeFinding(
        source=source,
        severity=str(entry.get("severity", "")),
        type=str(entry.get("type", "")),
        description=str(entry.get("description", "")),
        uuid=first,
        category=category,
        items=items,
        uids=uids,
    )


def _associate(findings: list[NativeFinding], scene: Scene) -> None:
    items: dict[str, Item] = {item.uid: item for item in scene.items}
    for finding in findings:
        matched: list[str] = []
        for entry in finding.items:
            item = items.get(entry.uuid)
            if item is None:
                continue
            entry.matched_uid = item.uid
            matched.append(item.uid)
        finding.matched_uids = matched
        if matched:
            finding.matched_uid = matched[0]
            finding.item_label = items[matched[0]].label()


def check_status(findings: list[NativeFinding], returncode: int | None = None) -> str:
    """Status for a parsed report.

    KiCad returns 5 when its report contains violations, so only unexpected
    non-zero exit codes count as failures once a report has been parsed.
    """
    if returncode not in (None, 0, 5):
        return "failed"
    if findings:
        return "violations"
    return "clean"


def _unsupported_option(diagnostic: str | None) -> bool:
    text = (diagnostic or "").lower()
    markers = (
        "unrecognized option",
        "unknown option",
        "unknown argument",
        "invalid option",
        "no such option",
        "unknown long option",
    )
    return any(marker in text for marker in markers)


def _parse_report(payload: dict, source: str, scene: Scene) -> tuple[list[NativeFinding], list[NativeFinding], list[NativeFinding]]:
    violations: list[NativeFinding] = []
    unconnected: list[NativeFinding] = []
    parity: list[NativeFinding] = []
    for category, entry in _extract_categories(payload, source):
        finding = _finding(source, entry, category)
        if category == "unconnected":
            unconnected.append(finding)
        elif category == "parity":
            parity.append(finding)
        else:
            violations.append(finding)
    _associate([*violations, *unconnected, *parity], scene)
    return violations, unconnected, parity


def _run(
    cli: Path,
    command: list[str],
    source: str,
    scene: Scene,
    *,
    timeout: float = DEFAULT_TIMEOUT,
) -> tuple[NativeCheck, list[NativeFinding], list[NativeFinding], list[NativeFinding]]:
    with tempfile.TemporaryDirectory() as directory:
        output = Path(directory) / f"{source}.json"
        argv = [str(cli), *command, "--format", "json", "-o", str(output)]
        try:
            result = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            check = NativeCheck(source, "failed", diagnostic=f"{source} timed out after {timeout:g} s")
            return check, [], [], []
        except OSError as exc:
            check = NativeCheck(source, "failed", diagnostic=f"could not run {source}: {exc}")
            return check, [], [], []
        if not output.exists():
            detail = (result.stderr or result.stdout or "").strip()
            check = NativeCheck(
                source,
                "failed",
                diagnostic=f"{source} did not produce a report" + (f": {detail}" if detail else ""),
                returncode=result.returncode,
            )
            return check, [], [], []
        try:
            payload = json.loads(output.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            check = NativeCheck(source, "failed", diagnostic=f"{source} report is not valid JSON: {exc}", returncode=result.returncode)
            return check, [], [], []
    violations, unconnected, parity = _parse_report(payload, source, scene)
    check = NativeCheck(
        source,
        check_status([*violations, *unconnected], result.returncode),
        findings=[*violations, *unconnected],
        diagnostic=None if result.returncode in (0, 5) else (result.stderr.strip() or result.stdout.strip() or None),
        returncode=result.returncode,
        collections=_collections(payload, source),
    )
    if check.status == "failed" and check.diagnostic is None:
        check.diagnostic = f"{source} exited with status {result.returncode}"
    return check, violations, unconnected, parity


def verify(
    scene: Scene,
    cli_path: str | Path | None = None,
    *,
    parity: bool = False,
    timeout: float = DEFAULT_TIMEOUT,
) -> NativeReport:
    report = NativeReport()
    cli = discover(cli_path)
    if cli is None:
        report.diagnostic = "kicad-cli not found; set KICAD_CLI or pass --kicad-cli"
        return report
    report.cli = str(cli)
    try:
        report.version = subprocess.check_output([str(cli), "version"], text=True, timeout=timeout).strip()
    except Exception as exc:
        report.diagnostic = f"could not query kicad-cli: {exc}"
        return report

    resolution = scene.meta.get("resolution", {})
    schematic = Path(resolution["schematic"]) if resolution.get("schematic") else None
    board = Path(resolution["board"]) if resolution.get("board") else None
    if schematic is None and board is None and scene.root:
        root = Path(scene.root)
        if root.suffix == ".kicad_sch":
            schematic = root
        elif root.suffix == ".kicad_pcb":
            board = root

    if schematic is not None and schematic.is_file():
        check, violations, unconnected, _ = _run(cli, ["sch", "erc", str(schematic)], "erc", scene, timeout=timeout)
        report.checks["erc"] = check
        report.erc = [*violations, *unconnected]
    else:
        report.checks["erc"] = NativeCheck("erc", "not_run", diagnostic="no schematic was loaded")

    if board is not None and board.is_file():
        command = ["pcb", "drc", str(board)]
        if parity:
            command.append("--schematic-parity")
        check, violations, unconnected, parity_findings = _run(cli, command, "drc", scene, timeout=timeout)
        if parity and check.status == "failed" and _unsupported_option(check.diagnostic):
            first = check
            check, violations, unconnected, parity_findings = _run(
                cli, ["pcb", "drc", str(board)], "drc", scene, timeout=timeout
            )
            report.checks["drc"] = check
            report.drc = [*violations, *unconnected]
            report.checks["parity"] = NativeCheck(
                "parity",
                "unsupported",
                diagnostic=first.diagnostic or "kicad-cli does not support --schematic-parity",
            )
            report.parity = []
        else:
            report.checks["drc"] = check
            report.drc = [*violations, *unconnected]
            if parity:
                status = "failed" if check.status == "failed" else check_status(parity_findings)
                report.checks["parity"] = NativeCheck(
                    "parity",
                    status,
                    findings=parity_findings,
                    diagnostic=check.diagnostic,
                    returncode=check.returncode,
                    collections=["schematic_parity"],
                )
                report.parity = parity_findings
            else:
                report.checks["parity"] = NativeCheck("parity", "not_applicable", diagnostic="--schematic-parity was not requested")
    else:
        report.checks["drc"] = NativeCheck("drc", "not_run", diagnostic="no board was loaded")
        report.checks["parity"] = NativeCheck("parity", "not_applicable")

    failed = [check for check in report.checks.values() if check.status == "failed"]
    if failed:
        report.diagnostic = "; ".join(f"{check.source}: {check.diagnostic}" for check in failed)
    return report


def report_text(report: NativeReport, limit: int = 8) -> str:
    if report.cli is None:
        return f"native: unavailable  {report.diagnostic}"
    lines = [f"native: kicad-cli {report.version}"]
    checks = dict(report.checks)
    if not checks:
        for name, findings in (("erc", report.erc), ("drc", report.drc), ("parity", report.parity)):
            if findings:
                checks[name] = NativeCheck(name, "violations", findings=findings)
    for name, check in checks.items():
        total, matched = report.counts(check.findings)
        lines.append(f"{name}: {check.status}  {total} findings, {matched} matched, {total - matched} unmatched")
        if check.diagnostic:
            lines.append(f"  diagnostic: {check.diagnostic}")
        visible = [finding for finding in check.findings if not (finding.matched_uids or finding.matched_uid)]
        visible += [finding for finding in check.findings if finding.matched_uids or finding.matched_uid]
        for finding in visible[:limit]:
            label = finding.item_label or f"uuid {finding.uuid or '-'}"
            lines.append(f"  {finding.category:<12} {finding.severity:<7} {finding.type:<24} {label}")
    if report.diagnostic:
        lines.append(f"diagnostic: {report.diagnostic}")
    return "\n".join(lines)
