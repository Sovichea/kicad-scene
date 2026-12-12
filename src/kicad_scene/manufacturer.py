"""Manufacturer profile catalog and deterministic JLCPCB dataset import.

The full supplied JLCPCB archive is not bundled because its redistribution
terms were not established.  A small conservative built-in profile set is
provided for immediate use, and the complete archive can be imported from a
local directory or zip into a normalized catalog.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
import re
import tempfile
import zipfile

from . import sexpr

SCHEMA = "kicad-scene-manufacturer/1"
DATASET_VERSION = "jlcpcb-2026-12-03"


@dataclass(frozen=True, slots=True)
class Rule:
    name: str
    kind: str
    minimum: float | None = None
    maximum: float | None = None
    layer: str = ""
    condition: str = ""
    assertion: str = ""
    source: str = ""

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "kind": self.kind,
            "min": self.minimum,
            "max": self.maximum,
            "layer": self.layer,
            "condition": self.condition,
            "assertion": self.assertion,
            "source": self.source,
        }


def parse_length(value) -> float | None:
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip().lower()
    match = re.fullmatch(r"([-+]?\d+(?:\.\d+)?)\s*(mm|mil|um|in|nm)?", text)
    if not match:
        return None
    number = float(match.group(1))
    unit = match.group(2) or "mm"
    return number * {"mm": 1.0, "mil": 0.0254, "um": 0.001, "in": 25.4, "nm": 0.000001}[unit]


def _condition_tokens(text: str) -> list[str]:
    return re.findall(r"==|!=|&&|\|\||[()]|'[^']*'|\"[^\"]*\"|[A-Za-z_][A-Za-z0-9_.]*|\d+(?:\.\d+)?|[^\s]", text)


class Condition:
    """Tiny safe expression tree for the KiCad condition subset we understand."""

    def __init__(self, text: str):
        self.text = text
        self.tokens = _condition_tokens(text)
        self.index = 0
        self.tree = self._parse_or() if self.tokens else None
        if self.tree is not None and (self.index != len(self.tokens) or not self._valid(self.tree)):
            self.tree = None

    @staticmethod
    def _valid(node):
        if node is None:
            return False
        if node[0] in ("and", "or"):
            return Condition._valid(node[1]) and Condition._valid(node[2])
        def operand(token):
            return bool(re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.]*|\d+(?:\.\d+)?|'[^']*'|\"[^\"]*\"", token))
        return operand(node[1]) and operand(node[3])

    def fields(self):
        """Return referenced context fields, or None for invalid syntax."""
        if self.tree is None:
            return None
        def walk(node):
            if node[0] in ("and", "or"):
                return walk(node[1]) | walk(node[2])
            return {token for token in (node[1], node[3])
                    if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.]*", token)}
        return walk(self.tree)

    def _peek(self):
        return self.tokens[self.index] if self.index < len(self.tokens) else None

    def _take(self):
        token = self._peek()
        self.index += 1
        return token

    def _parse_or(self):
        node = self._parse_and()
        while self._peek() == "||":
            self._take()
            node = ("or", node, self._parse_and())
        return node

    def _parse_and(self):
        node = self._parse_atom()
        while self._peek() == "&&":
            self._take()
            node = ("and", node, self._parse_atom())
        return node

    def _parse_atom(self):
        token = self._peek()
        if token == "(":
            self._take()
            node = self._parse_or()
            if self._peek() != ")":
                return None
            self._take()
            return node
        left = self._take()
        if left is None:
            return None
        operator = self._take()
        if operator not in ("==", "!="):
            return None
        right = self._take()
        if right is None:
            return None
        return ("cmp", left, operator, right)

    def evaluate(self, context: dict) -> bool | None:
        if self.tree is None:
            return None

        def value(token):
            if token.startswith(("'", '"')):
                return token[1:-1]
            if re.fullmatch(r"\d+(?:\.\d+)?", token):
                return float(token)
            return context.get(token)

        def walk(node):
            if node[0] == "or":
                a, b = walk(node[1]), walk(node[2])
                if a is None or b is None:
                    return None
                return bool(a) or bool(b)
            if node[0] == "and":
                a, b = walk(node[1]), walk(node[2])
                if a is None or b is None:
                    return None
                return bool(a) and bool(b)
            _, left, operator, right = node
            a, b = value(left), value(right)
            if a is None or b is None:
                return None
            if isinstance(a, (int, float)) and isinstance(b, str):
                b = parse_length(b)
            if isinstance(b, (int, float)) and isinstance(a, str):
                a = parse_length(a)
            return (a == b) if operator == "==" else (a != b)

        return walk(self.tree)


def parse_dru(path: Path, source: str = "") -> tuple[list[Rule], list[str]]:
    text = path.read_text(encoding="utf-8-sig")
    text = "\n".join(line.split("#", 1)[0] for line in text.splitlines())
    wrapped = "(dru " + text + ")"
    try:
        tree = sexpr.parse(wrapped)
    except Exception as exc:
        return [], [f"{path.name}: {exc}"]
    rules = []
    unsupported = []
    for node in sexpr.child_all(tree, "rule"):
        name = str(node[1]) if len(node) > 1 else ""
        layer = str(sexpr.value(node, "layer", ""))
        condition = str(sexpr.value(node, "condition", ""))
        for constraint in sexpr.child_all(node, "constraint"):
            if len(constraint) < 2:
                continue
            kind = str(constraint[1])
            minimum = parse_length(sexpr.value(constraint, "min")) if sexpr.child(constraint, "min") else None
            maximum = parse_length(sexpr.value(constraint, "max")) if sexpr.child(constraint, "max") else None
            assertion = ""
            if kind == "assertion" and len(constraint) > 2:
                assertion = str(constraint[2])
            if kind == "disallow" and len(constraint) > 2:
                rules.append(Rule(name, "disallow", layer=layer, condition=condition,
                                  assertion=str(constraint[2]), source=source))
                continue
            if kind not in {
                "clearance", "track_width", "via_diameter", "annular_width", "hole_size",
                "hole_clearance", "hole_to_hole", "edge_clearance", "silk_clearance",
                "line_width", "text_height", "text_thickness",
            }:
                unsupported.append(f"{path.name}: unsupported constraint {kind}")
                continue
            rules.append(Rule(name, kind, minimum, maximum, layer, condition, assertion, source))
    return rules, unsupported


def _builtin_profiles():
    base = {
        "material": "fr4", "mask": "color", "rf": False, "flex": False,
        "metal": False, "no_via": False, "source": "https://jlcpcb.com/capabilities/",
        "provenance": "conservative built-in subset derived from public JLCPCB capability pages",
        "validation_status": "conservative_builtin",
        "dataset_version": "builtin-2026-12-04",
    }
    profiles = {}
    defs = [
        ("fr4-2l-o1-standard-color-routed", 2, 1, None, 0.10, 0.10, 0.20, 0.45, 0.20, 0.075, 0.30, 0.18, 0.45, 0.20, 0.10, 0.15),
        ("fr4-2l-o2-standard-any-routed", 2, 2, None, 0.16, 0.16, 0.20, 0.45, 0.20, 0.075, 0.30, 0.254, 0.45, 0.20, 0.16, 0.16),
        ("fr4-4l-o1-i0.5-standard-color-routed", 4, 1, 0.5, 0.09, 0.09, 0.20, 0.45, 0.20, 0.075, 0.30, 0.15, 0.45, 0.20, 0.10, 0.15),
        ("fr4-6l-o1-i0.5-standard-color-routed", 6, 1, 0.5, 0.09, 0.09, 0.20, 0.45, 0.20, 0.075, 0.30, 0.15, 0.45, 0.20, 0.10, 0.15),
    ]
    for (pid, layers, outer, inner, width, inner_width, edge, via_d, via_drill, via_ring,
         pth_drill, pth_ring, hole_spacing, via_spacing, pad_track, smd_pad) in defs:
        profile = dict(base)
        profile.update({
            "id": pid, "layers": layers, "outer_oz": outer, "inner_oz": inner,
            "mode": "standard", "edge": "routed", "width": width, "inner_width": inner_width,
            "via_diameter": via_d, "via_drill": via_drill, "via_ring": via_ring,
            "pth_drill": pth_drill, "pth_ring": pth_ring, "npth_drill": 0.5,
            "slot": 0.35, "npth_slot": 1.0, "edge_mm": edge,
            "mask_bridge": 0.1, "mask_margin": 0.0, "mask_to_copper": 0.09,
        })
        profile["rules"] = [
            Rule("base clearance", "clearance", width, None).to_dict(),
            Rule("base track width", "track_width", width, None).to_dict(),
            Rule("outer track width", "track_width", width, None, "outer").to_dict(),
            Rule("outer clearance", "clearance", width, None, "outer").to_dict(),
            Rule("inner track width", "track_width", inner_width, None, "inner").to_dict(),
            Rule("inner clearance", "clearance", inner_width, None, "inner").to_dict(),
            Rule("pad to track", "clearance", pad_track, None, "outer",
                 "(A.Type == 'Pad' && B.Type == 'Track') || (B.Type == 'Pad' && A.Type == 'Track')").to_dict(),
            Rule("SMD pad spacing", "clearance", smd_pad, None, "outer",
                 "A.Pad_Type == 'SMD' && B.Pad_Type == 'SMD'").to_dict(),
            Rule("copper to edge", "edge_clearance", edge, None).to_dict(),
            Rule("via diameter", "via_diameter", via_d, None).to_dict(),
            Rule("via drill", "via_drill", via_drill, None).to_dict(),
            Rule("via annular ring", "via_ring", via_ring, None).to_dict(),
            Rule("PTH drill", "pth_drill", pth_drill, None).to_dict(),
            Rule("PTH slot width", "slot", profile["slot"], None).to_dict(),
            Rule("NPTH drill", "npth_drill", profile["npth_drill"], None).to_dict(),
            Rule("NPTH slot width", "npth_slot", profile["npth_slot"], None).to_dict(),
            Rule("PTH annular ring", "pth_ring", pth_ring, None).to_dict(),
            Rule("mechanical hole spacing", "hole_to_hole", hole_spacing, None).to_dict(),
            Rule("via to via spacing", "hole_to_hole", via_spacing, None, "",
                 "A.Type == 'Via' && B.Type == 'Via'").to_dict(),
        ]
        for rule in profile["rules"]:
            rule["source"] = "manufacturer profile"
            rule["dataset_version"] = profile["dataset_version"]
        profiles[pid] = profile
    # Explicit paid option, not a relaxation of the standard-price profile.
    # JLCPCB documents a preferred 0.20 mm drill and a preferred 0.15 mm
    # diameter difference; 0.40/0.20 mm retains a 0.10 mm radial ring.
    import copy
    small = copy.deepcopy(profiles["fr4-4l-o1-i0.5-standard-color-routed"])
    small.update(id="fr4-4l-o1-i0.5-small-via-color-routed", mode="small-via",
                 via_diameter=0.40, via_drill=0.20, via_ring=0.10,
                 source="https://jlcpcb.com/capabilities/Capab",
                 dataset_version="builtin-2026-12-12-small-via",
                 provenance="Conservative opt-in small-via selection derived from published JLCPCB capabilities",
                 notice="Extra-cost small-via option required; confirm selected order process. Not via-in-pad approval.")
    for rule in small["rules"]:
        if rule["kind"] == "via_diameter":
            rule["min"] = small["via_diameter"]
        elif rule["kind"] == "via_ring":
            rule["min"] = small["via_ring"]
        rule["dataset_version"] = small["dataset_version"]
    profiles[small["id"]] = small
    return profiles


def _builtin_stackups():
    """Small public-data subset for the production PCB demos.

    Dielectric dimensions and Dk are from JLCPCB's published stackup
    tables (also recorded in the supplied 2026-12-04 normalized catalog).
    Copper and solder-mask thickness conventions match pcb_export.
    These are nominal engineering selections, not an order confirmation.
    """
    def ply(kind, material, thickness, er):
        return {"kind": kind, "material": material, "thickness": thickness, "er": er}

    stackups = {}
    for sid, outer, core, total in (
        ("JLC04161H-1080", [0.0764], 1.265, 1.57916),
        ("JLC04161H-1080A", [0.084, 0.0764], 1.065, 1.54716),
    ):
        stackups[sid] = {
            "id": sid, "layers": 4, "nominal_mm": 1.6,
            "copper_oz": [1, 0.5, 0.5, 1],
            "copper_mm": [0.035, 0.0152, 0.0152, 0.035],
            "mask_mm": 0.03048,
            "gaps": [
                [ply("prepreg", "FR-4 1080", value, 3.91) for value in outer],
                [ply("core", "NP-155F FR-4 core", core, 4.43)],
                [ply("prepreg", "FR-4 1080", value, 3.91) for value in reversed(outer)],
            ],
            "source": "https://jlcpcb.com/impedance",
            "calculated_total_mm": total,
            "provenance": "published dielectric stackup; copper/mask dimensions follow dataset convention",
        }
    return stackups


def builtin_catalog() -> dict:
    return {
        "schema": SCHEMA,
        "manufacturer": "jlcpcb",
        "name": "JLCPCB",
        "dataset_version": "builtin-2026-12-04",
        "source": "https://jlcpcb.com/capabilities/",
        "validation_status": "conservative_builtin",
        "notice": "Not an official JLCPCB release. Conservative built-in subset with two public four-layer stackups; import the supplied dataset for all 115 profiles and 49 stackups.",
        "profiles": _builtin_profiles(),
        "stackups": _builtin_stackups(),
        "unsupported": [],
    }


def _read_archive(source: Path):
    if source.is_file() and source.suffix.lower() == ".zip":
        temp = tempfile.TemporaryDirectory()
        with zipfile.ZipFile(source) as archive:
            archive.extractall(temp.name)
        root = Path(temp.name) / "jlcpcb-kicad"
        if not root.is_dir():
            children = [path for path in Path(temp.name).iterdir() if path.is_dir()]
            root = children[0] if children else Path(temp.name)
        return root, temp
    return source, None


def import_dataset(source: Path) -> dict:
    source = Path(source)
    root, temporary = _read_archive(source)
    try:
        profiles_raw = json.loads((root / "profiles.json").read_text(encoding="utf-8"))
        stackups_raw = json.loads((root / "stackups.json").read_text(encoding="utf-8"))
        dru_by_id = {}
        for path in (root / "rules").rglob("*.kicad_dru"):
            dru_by_id[path.stem] = path
        unsupported = []
        profiles = {}
        for pid, raw in profiles_raw.items():
            profile = dict(raw)
            profile["id"] = pid
            profile["source"] = "supplied jlcpcb-kicad archive"
            profile["dataset_version"] = DATASET_VERSION
            profile["validation_status"] = "imported_structurally_validated"
            path = dru_by_id.get(pid)
            if path is not None:
                source_name = path.relative_to(root).as_posix()
                rules, issues = parse_dru(path, source_name)
            else:
                rules, issues = [], [f"{pid}: no .kicad_dru file"]
            profile["rules"] = [rule.to_dict() for rule in rules]
            unsupported.extend(issues)
            profiles[pid] = profile
        stackups = {item["id"]: item for item in stackups_raw}
        catalog = {
            "schema": SCHEMA,
            "manufacturer": "jlcpcb",
            "name": "JLCPCB",
            "dataset_version": DATASET_VERSION,
            "source": str(source),
            "validation_status": "imported_structurally_validated",
            "notice": "Not an official JLCPCB release; review order availability and manufacturing assumptions.",
            "profiles": profiles,
            "stackups": stackups,
            "unsupported": unsupported,
        }
        catalog["validation"] = validate_catalog(catalog)
        return catalog
    finally:
        if temporary is not None:
            temporary.cleanup()


SUPPORTED_CONSTRAINTS = {
    "clearance", "track_width", "via_diameter", "annular_width", "hole_size",
    "hole_clearance", "hole_to_hole", "edge_clearance", "silk_clearance",
    "line_width", "text_height", "text_thickness", "disallow",
}
SUPPORTED_ASSERTIONS = {
    "via", "micro_via", "blind_via", "buried_via", "track", "pad",
    "through_hole", "pth", "npth", "np_thru_hole",
}


def coverage_inventory(catalog: dict) -> dict:
    """Inventory imported rule families and their evaluated support."""
    families = {}
    supported_conditions = 0
    unsupported_conditions = 0
    unsupported_assertions = set()
    unsupported_constraints = set()
    profile_ids = set()
    for pid, profile in catalog.get("profiles", {}).items():
        profile_ids.add(pid)
        for rule in profile.get("rules", []):
            kind = str(rule.get("kind", ""))
            assertion = str(rule.get("assertion", ""))
            family = f"disallow:{assertion}" if kind == "disallow" else kind
            row = families.setdefault(family, {
                "family": family,
                "kind": kind,
                "rules": 0,
                "profiles": set(),
                "supported": 0,
                "unsupported": 0,
                "conditions": 0,
                "unsupported_condition_examples": [],
            })
            row["rules"] += 1
            row["profiles"].add(pid)
            condition = str(rule.get("condition", ""))
            if condition:
                row["conditions"] += 1
                if Condition(condition).tree is not None:
                    supported_conditions += 1
                else:
                    unsupported_conditions += 1
                    if len(row["unsupported_condition_examples"]) < 5:
                        row["unsupported_condition_examples"].append(condition)
            if kind == "disallow" and assertion not in SUPPORTED_ASSERTIONS:
                unsupported_assertions.add(assertion)
                row["unsupported"] += 1
            elif kind in SUPPORTED_CONSTRAINTS:
                row["supported"] += 1
            else:
                unsupported_constraints.add(kind)
                row["unsupported"] += 1
    for issue in catalog.get("unsupported", []):
        marker = "unsupported constraint "
        if marker in issue:
            name = issue.split(marker, 1)[1].strip()
            unsupported_constraints.add(name)
    rows = []
    for key in sorted(families):
        row = families[key]
        row["profiles"] = sorted(row["profiles"])
        rows.append(row)
    return {
        "schema": "kicad-scene-manufacturer-coverage/1",
        "manufacturer": catalog.get("manufacturer"),
        "dataset_version": catalog.get("dataset_version"),
        "profiles": len(profile_ids),
        "stackups": len(catalog.get("stackups", {})),
        "families": rows,
        "totals": {
            "rule_records": sum(row["rules"] for row in rows),
            "families": len(rows),
            "supported_records": sum(row["supported"] for row in rows),
            "unsupported_records": sum(row["unsupported"] for row in rows),
            "conditions": supported_conditions + unsupported_conditions,
            "supported_conditions": supported_conditions,
            "unsupported_conditions": unsupported_conditions,
        },
        "unsupported_constraints": sorted(unsupported_constraints),
        "unsupported_assertions": sorted(unsupported_assertions),
    }


def validate_catalog(catalog: dict) -> dict:
    errors = []
    warnings = []
    profiles = catalog.get("profiles", {})
    stackups = catalog.get("stackups", {})
    if not isinstance(profiles, dict):
        errors.append("profiles is not an object")
        profiles = {}
    if not isinstance(stackups, dict):
        errors.append("stackups is not an object")
        stackups = {}
    seen = set()
    for pid, profile in profiles.items():
        if pid in seen:
            errors.append(f"duplicate profile {pid}")
        seen.add(pid)
        if profile.get("id") != pid:
            errors.append(f"profile {pid} id mismatch")
        layers = profile.get("layers")
        if not isinstance(layers, int) or layers < 1:
            errors.append(f"profile {pid} has invalid layer count")
        for key in ("width", "inner_width", "via_diameter", "via_drill", "via_ring", "pth_drill",
                    "pth_ring", "npth_drill", "edge_mm", "mask_bridge", "mask_to_copper"):
            value = profile.get(key)
            if value is not None and (not isinstance(value, (int, float)) or value < 0):
                errors.append(f"profile {pid} has invalid {key}")
        if profile.get("via_diameter") is not None and profile.get("via_drill") is not None:
            if profile["via_diameter"] <= profile["via_drill"]:
                errors.append(f"profile {pid} via diameter does not exceed drill")
        if not profile.get("rules"):
            warnings.append(f"profile {pid} has no parsed conditional rules")
    for sid, stackup in stackups.items():
        if stackup.get("id") != sid:
            errors.append(f"stackup {sid} id mismatch")
        layers = stackup.get("layers")
        gaps = stackup.get("gaps", [])
        copper = stackup.get("copper_oz", [])
        if isinstance(layers, int):
            if len(gaps) != max(0, layers - 1):
                errors.append(f"stackup {sid} gap count does not match {layers} layers")
            if len(copper) != layers:
                errors.append(f"stackup {sid} copper count does not match {layers} layers")
        if isinstance(layers, int) and layers > 1:
            expected = sum((sum(ply.get("thickness", 0.0) for ply in gap) for gap in gaps))
            expected += sum(copper) * 0.035
            expected += 2 * 0.03048
            calculated = stackup.get("calculated_total_mm")
            if isinstance(calculated, (int, float)) and abs(calculated - expected) > 0.02:
                warnings.append(f"stackup {sid} calculated thickness differs from arithmetic by {abs(calculated - expected):.4f} mm")
    return {
        "status": "pass" if not errors else "fail",
        "profiles": len(profiles),
        "stackups": len(stackups),
        "errors": errors,
        "warnings": warnings,
    }


def load_catalog(manufacturer: str = "jlcpcb", dataset: Path | None = None) -> dict:
    if manufacturer != "jlcpcb":
        raise ValueError(f"unknown manufacturer {manufacturer!r}")
    if dataset is not None:
        return import_dataset(Path(dataset))
    return builtin_catalog()


def select_profile(catalog: dict, profile_id: str | None, *, stackup_id: str | None = None) -> tuple[dict, dict | None]:
    profiles = catalog.get("profiles", {})
    if profile_id is None:
        if not profiles:
            raise ValueError("manufacturer catalog has no profiles")
        profile_id = next(iter(profiles))
    profile = profiles.get(profile_id)
    if profile is None:
        raise ValueError(f"unknown profile {profile_id!r}")
    stackup = None
    if stackup_id:
        stackup = catalog.get("stackups", {}).get(stackup_id)
        if stackup is None:
            raise ValueError(f"unknown stackup {stackup_id!r}")
        if stackup.get("layers") != profile.get("layers"):
            raise ValueError("selected stackup layer count does not match profile")
        copper = stackup.get("copper_oz", [])
        if copper and (copper[0] != profile.get("outer_oz") or (len(copper) > 1 and copper[-1] != profile.get("outer_oz"))):
            raise ValueError("selected stackup outer copper weight does not match profile")
    return profile, stackup


def board_compatibility(profile: dict | None, stackup: dict | None,
                        board, board_rules: dict | None = None) -> dict:
    """Compare a selected profile and stackup with actual board properties."""
    if profile is None:
        return {"status": "not_applicable", "checks": [], "errors": [], "warnings": [],
                "unknown": ["no manufacturer profile selected"]}
    board_rules = board_rules or {}
    checks = []
    errors = []
    warnings = []
    unknown = []
    copper_layers = list(getattr(board, "copper_layers", ()))
    if copper_layers:
        check = {
            "name": "copper layer count",
            "expected": profile.get("layers"),
            "actual": len(copper_layers),
        }
        checks.append(check)
        if profile.get("layers") != len(copper_layers):
            errors.append(
                f"profile {profile.get('id')} has {profile.get('layers')} copper layers "
                f"but the board has {len(copper_layers)}"
            )
    else:
        unknown.append("board copper layer count is unavailable")

    stack_layers = list(getattr(board, "stackup", []) or [])
    copper = [item for item in stack_layers if "copper" in str(item.get("type", "")).casefold()]
    if copper:
        weights = [round(float(item.get("thickness_mm", 0.0)) / 0.035, 3) for item in copper]
        if profile.get("outer_oz") is not None:
            for index in (0, -1):
                check = {
                    "name": "outer copper weight",
                    "expected": profile.get("outer_oz"),
                    "actual": weights[index],
                    "layer": copper[index].get("name", ""),
                }
                checks.append(check)
                if abs(weights[index] - float(profile["outer_oz"])) > 0.15:
                    warnings.append(
                        f"board {copper[index].get('name')} copper is {weights[index]} oz "
                        f"but profile expects {profile['outer_oz']} oz"
                    )
        if profile.get("inner_oz") is not None and len(weights) > 2:
            for index, weight in enumerate(weights[1:-1], start=1):
                if abs(weight - float(profile["inner_oz"])) > 0.15:
                    warnings.append(
                        f"board {copper[index].get('name')} copper is {weight} oz "
                        f"but profile expects {profile['inner_oz']} oz"
                    )
    else:
        unknown.append("board copper-weight stackup metadata is absent")

    material = str(getattr(board, "material", "") or "").casefold()
    expected_material = str(profile.get("material", "") or "").casefold()
    if material and expected_material:
        check = {"name": "board material", "expected": expected_material, "actual": material}
        checks.append(check)
        incompatible = ("aluminum", "metal", "rogers", "ptfe", "polyimide", "flex")
        fr4_compatible = expected_material.startswith("fr4") and not any(
            word in material for word in incompatible
        )
        if (expected_material not in material and material not in expected_material
                and not fr4_compatible):
            errors.append(f"board material {material!r} does not match profile {expected_material!r}")
    else:
        unknown.append("board material is absent or not declared by the profile")

    thickness = float(getattr(board, "thickness_mm", 0.0) or 0.0)
    if stackup and thickness and stackup.get("calculated_total_mm"):
        expected = float(stackup["calculated_total_mm"])
        check = {"name": "board thickness", "expected": expected, "actual": thickness}
        checks.append(check)
        if abs(thickness - expected) > 0.1:
            warnings.append(
                f"board thickness {thickness:.3f} mm differs from stackup "
                f"{stackup.get('id')} at {expected:.3f} mm"
            )
    elif not thickness:
        unknown.append("board nominal thickness is absent")

    vias = list(getattr(board, "vias", ()))
    if profile.get("no_via") and vias:
        errors.append(f"profile {profile.get('id')} does not allow vias but the board has {len(vias)}")
    blind = [via for via in vias if len(getattr(via, "layers", ())) < len(copper_layers)]
    if blind and not board_rules.get("allow_blind_buried_vias", False):
        warnings.append(
            f"board has {len(blind)} blind or buried via(s) but the project does not allow them"
        )
    if blind:
        unknown.append("selected profile does not establish blind/buried via approval")
    status = "fail" if errors else ("partial" if unknown else "pass")
    return {
        "status": status,
        "profile": profile.get("id"),
        "stackup": stackup.get("id") if stackup else None,
        "checks": checks,
        "errors": errors,
        "warnings": warnings,
        "unknown": unknown,
    }


def filter_profiles(catalog: dict, **options) -> list[dict]:
    result = []
    for profile in catalog.get("profiles", {}).values():
        if any(value is not None and profile.get(key) != value for key, value in options.items()):
            continue
        result.append(profile)
    return sorted(result, key=lambda item: item.get("id", ""))


def filter_stackups(catalog: dict, **options) -> list[dict]:
    result = []
    for stackup in catalog.get("stackups", {}).values():
        if any(value is not None and stackup.get(key) != value for key, value in options.items()):
            continue
        result.append(stackup)
    return sorted(result, key=lambda item: item.get("id", ""))


def write_catalog(catalog: dict, output: Path) -> None:
    Path(output).parent.mkdir(parents=True, exist_ok=True)
    Path(output).write_text(json.dumps(catalog, indent=1, sort_keys=True) + "\n", encoding="utf-8")
