"""Effective PCB constraint resolution.

The resolver combines project and manufacturer rules without allowing a lower
manufacturer floor to be weakened by project or CLI values.  Every effective
value keeps the rule, source and condition that produced it.
"""
from __future__ import annotations

from dataclasses import dataclass
import copy
import fnmatch
import json
import math
from pathlib import Path

from . import manufacturer

SCHEMA = "kicad-scene-constraints/1"
PROJECT_CONTEXT_SCHEMA = "kicad-scene-project-rule-context/1"


def validate_project_context(context):
    """Reject malformed portable project snapshots; never fall back silently."""
    if (not isinstance(context, dict) or context.get("schema") != PROJECT_CONTEXT_SCHEMA
            or not isinstance(context.get("project"), dict)
            or not isinstance(context.get("board_rules"), dict)
            or not isinstance(context.get("manufacturer"), dict)
            or not isinstance(context.get("custom_rules"), list)
            or not all(isinstance(rule, dict) and rule.get("origin") == "project"
                       for rule in context["custom_rules"])
            or not all(isinstance(context.get(key), list) and all(isinstance(item, str) for item in context[key])
                       for key in ("warnings", "unsupported"))):
        raise ValueError("invalid portable project rule context")


@dataclass(frozen=True, slots=True)
class Effective:
    kind: str
    value: float
    source: str
    rule: str = ""
    layer: str = ""
    condition: str = ""
    dataset_version: str = ""
    mode: str = "min"
    provenance: tuple[dict, ...] = ()

    def to_dict(self) -> dict:
        return {
            "kind": self.kind,
            "value": self.value,
            "source": self.source,
            "rule": self.rule,
            "layer": self.layer,
            "condition": self.condition,
            "dataset_version": self.dataset_version,
            "mode": self.mode,
            "provenance": list(self.provenance),
        }


class ConstraintResolver:
    def __init__(self, input_path=None, *, catalog: dict | None = None, profile: dict | None = None,
                 stackup: dict | None = None, overrides: dict | None = None,
                 board_rules: dict | None = None, project_context: dict | None = None,
                 board=None, board_path=None):
        self.input_path = Path(input_path) if input_path is not None else None
        self.catalog = catalog
        self.profile = profile
        self.stackup = stackup
        self.overrides = dict(overrides or {})
        self.extra_rules = dict(board_rules or {})
        self.unsupported: list[str] = []
        self.warnings: list[str] = []
        self.project_context = project_context
        if project_context is not None:
            validate_project_context(project_context)
            if self.extra_rules != project_context["board_rules"]:
                raise ValueError("portable project context does not match board setup")
            # The immutable snapshot must be used even in a temporary directory
            # where the original .kicad_pro and .kicad_dru are unavailable.
            self.project_path = None
            self.project = copy.deepcopy(project_context["project"])
            self.warnings.extend(project_context["warnings"])
            self.unsupported.extend(project_context["unsupported"])
        else:
            self.project_path = self._project_path()
            self.project = self._load_project()
            if board is not None:
                self._bind_schematic_classes(board, board_path=board_path)
        self.classes, self.default_class = self._netclasses()
        self.board_rules = self._board_rules()
        self._condition_cache = {}
        self.rules = self._collect_rules()

    def snapshot(self, manufacturer_selection: dict) -> dict:
        """Capture the rule inputs, not flattened effective minima or live paths."""
        board = self.project.get("board", {})
        design = board.get("design_settings", {}) if isinstance(board, dict) else {}
        return copy.deepcopy({
            "schema": PROJECT_CONTEXT_SCHEMA,
            "board_rules": self.extra_rules,
            "project": {"board": {"design_settings": design},
                        "net_settings": self.project.get("net_settings", {})},
            "custom_rules": [rule for rule in self.rules if rule.get("origin") == "project"],
            "warnings": self.warnings,
            "unsupported": self.unsupported,
            "manufacturer": manufacturer_selection,
        })

    def _project_path(self):
        if self.input_path is None:
            return None
        path = self.input_path
        for candidate in (path, path.with_suffix(".kicad_pro"), path.parent / f"{path.stem}.kicad_pro"):
            if candidate.suffix.lower() == ".kicad_pro" and candidate.is_file():
                return candidate
        return None

    def _load_project(self) -> dict:
        if self.project_path is None:
            return {}
        try:
            data = json.loads(self.project_path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except Exception as exc:
            self.unsupported.append(f"project rules could not be read: {exc}")
            return {}

    def _bind_schematic_classes(self, board, *, board_path=None):
        from . import connectivity, project
        from collections import defaultdict

        try:
            schematic = (project.resolve(self.project_path, board_path=board_path).schematic
                         if self.project_path else None)
            if schematic is None and self.input_path and self.input_path.suffix == ".kicad_sch":
                schematic = self.input_path
            if schematic is None:
                return
            conn = connectivity.resolve(schematic, self.project_path.stem if self.project_path else schematic.stem,
                                        self.project.get("text_variables", {}))
        except (OSError, ValueError) as exc:
            self.unsupported.append(f"schematic net classes could not be resolved: {exc}")
            return
        class_nets = [net for net in conn.nets if net.netclasses]
        class_issues = [issue for issue in conn.unsupported
                        if "net class" in issue or "rule area" in issue]
        self.unsupported.extend(class_issues)
        if not class_nets:
            return
        if conn.unsupported:
            self.unsupported.append("schematic class binding has unresolved connectivity")
            return
        refs = {part["id"]: part.get("reference", part["id"]) for part in board.parts}
        partitions = defaultdict(set)
        for pad in board.pads:
            if pad.net is not None and pad.terminal:
                partitions[pad.net].add((refs.get(pad.part, pad.part), pad.number))
        settings = self.project.setdefault("net_settings", {})
        assignments = settings.get("netclass_assignments", {})
        if not isinstance(assignments, dict):
            assignments = {}
        assignments = copy.deepcopy(assignments)
        # Recompute graphical assignments from the live source instead of
        # relying on a GUI-generated cache or ambiguous net-name guesses.
        for net in conn.nets:
            expected = {(pin.reference, pin.number) for pin in net.pins
                        if pin.on_board and not pin.reference.startswith("#")
                        and pin.type != "no_connect"}
            if not expected:
                continue
            matches = [name for name, pins in partitions.items() if pins == expected]
            if len(matches) != 1:
                if net.netclasses:
                    self.unsupported.append(f"cannot bind schematic net classes for {net.name!r}: PCB pin partition differs")
                continue
            if net.netclasses:
                assignments[matches[0]] = list(net.netclasses)
            else:
                assignments.pop(matches[0], None)
        settings["netclass_assignments"] = assignments

    def _netclasses(self):
        net_settings = self.project.get("net_settings", {})
        classes = net_settings.get("classes", []) if isinstance(net_settings, dict) else []
        if not isinstance(classes, list):
            return {}, {}
        by_name = {str(item.get("name", "")): item for item in classes if isinstance(item, dict)}
        default = by_name.get("Default")
        if default is None and classes:
            default = classes[0] if isinstance(classes[0], dict) else {}
        return by_name, default or {}

    def _board_rules(self):
        board = self.project.get("board", {})
        settings = board.get("design_settings", {}) if isinstance(board, dict) else {}
        rules = settings.get("rules", {}) if isinstance(settings, dict) else {}
        merged = dict(self.extra_rules)
        if isinstance(rules, dict):
            merged.update(rules)
        return merged

    def _profile_rules(self) -> list[dict]:
        if not self.profile:
            return []
        rules = []
        mapping = (
            ("track_width", "width", "outer"),
            ("track_width", "inner_width", "inner"),
            ("via_diameter", "via_diameter", ""),
            ("via_drill", "via_drill", ""),
            ("via_ring", "via_ring", ""),
            ("pth_drill", "pth_drill", ""),
            ("pth_ring", "pth_ring", ""),
            ("npth_drill", "npth_drill", ""),
            ("slot", "slot", ""),
            ("npth_slot", "npth_slot", ""),
            ("edge_clearance", "edge_mm", ""),
            ("mask_bridge", "mask_bridge", ""),
            ("mask_to_copper", "mask_to_copper", ""),
        )
        for kind, key, layer in mapping:
            value = self.profile.get(key)
            if isinstance(value, (int, float)):
                rules.append({
                    "name": f"{self.profile.get('id', 'profile')} {key}",
                    "kind": kind, "min": float(value), "max": None, "layer": layer,
                    "condition": "", "source": "manufacturer profile",
                    "dataset_version": self.profile.get("dataset_version", ""),
                    "origin": "manufacturer",
                })
        if not any(rule.get("kind") == "clearance" for rule in self.profile.get("rules", [])):
            value = self.profile.get("width")
            if isinstance(value, (int, float)):
                rules.append({
                    "name": f"{self.profile.get('id', 'profile')} clearance",
                    "kind": "clearance", "min": float(value), "max": None, "layer": "",
                    "condition": "", "source": "manufacturer profile",
                    "dataset_version": self.profile.get("dataset_version", ""),
                    "origin": "manufacturer",
                })
        for rule in self.profile.get("rules", []):
            record = dict(rule)
            if not record.get("source"):
                record["source"] = "manufacturer profile"
            if not record.get("dataset_version"):
                record["dataset_version"] = self.profile.get("dataset_version", "")
            record["origin"] = "manufacturer"
            rules.append(record)
        return rules

    def _collect_rules(self):
        rules = []
        rules.extend(self._profile_rules())
        if self.project_context is not None:
            rules.extend(copy.deepcopy(self.project_context["custom_rules"]))
        elif self.project_path is not None:
            dru = self.project_path.with_suffix(".kicad_dru")
            if dru.is_file():
                parsed, issues = manufacturer.parse_dru(dru, f"project:{dru.name}")
                for rule in parsed:
                    record = rule.to_dict()
                    record["origin"] = "project"
                    rules.append(record)
                self.warnings.extend(issues)
        for kind, value in self.overrides.items():
            if isinstance(value, (int, float)):
                rules.append({
                    "name": f"cli {kind}", "kind": kind, "min": float(value), "max": None,
                    "layer": "", "condition": "", "source": "cli", "origin": "cli",
                })
        return rules

    def netclass_members(self, net: str) -> tuple[str, ...]:
        """KiCad 10 assignments are additive; smaller priority wins.

        Accept legacy scalar assignments as well as native v4/v5 arrays.
        Implicit classes can be members without defining any properties.
        """
        settings = self.project.get("net_settings", {})
        if not isinstance(settings, dict):
            return ()
        members = set()
        assignments = settings.get("netclass_assignments", {})
        if isinstance(assignments, dict):
            names = assignments.get(net, [])
            if isinstance(names, str):
                names = [names]
            if isinstance(names, list):
                members.update(name for name in names if isinstance(name, str) and name)
        patterns = settings.get("netclass_patterns", [])
        if isinstance(patterns, list):
            for entry in patterns:
                if not isinstance(entry, dict):
                    continue
                pattern, name = entry.get("pattern"), entry.get("netclass")
                if isinstance(pattern, str) and pattern and isinstance(name, str) and name:
                    # KiCad's glob-style patterns. Other pattern forms are
                    # not claimed to be fully equivalent to the native matcher.
                    if fnmatch.fnmatchcase(net, pattern):
                        members.add(name)
        members.discard("Default")
        order = {name: i for i, name in enumerate(self.classes)}
        def priority(name):
            value = self.classes.get(name, {}).get("priority", order.get(name, 2147483647))
            if not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value):
                value = 2147483647
            return value, name
        return tuple(sorted(members, key=priority))

    def netclass_for(self, net: str) -> tuple[str, dict]:
        members = self.netclass_members(net)
        if not members:
            return "Default", dict(self.default_class)
        result = dict(self.default_class)
        for name in reversed(members):
            for key, value in self.classes.get(name, {}).items():
                if key not in ("name", "priority") and value is not None:
                    result[key] = value
        # Maintain the legacy single-class name for callers while exposing
        # every constituent separately via netclass_members().
        result["name"] = members[0]
        return members[0], result

    def nominal_routing(self, net: str) -> dict:
        """Preferred routing geometry, NOT hard DRC minima."""
        _, values = self.netclass_for(net)
        keys = ("track_width", "clearance", "via_diameter", "via_drill",
                "diff_pair_width", "diff_pair_gap", "diff_pair_via_gap")
        return {key: values[key] for key in keys
                if isinstance(values.get(key), (int, float))
                and not isinstance(values[key], bool)
                and math.isfinite(values[key]) and values[key] >= 0}

    def _rule_value(self, *keys):
        for key in keys:
            value = self.board_rules.get(key)
            if isinstance(value, (int, float)):
                return float(value)
        return None

    def _project_candidates(self, kind: str, net: str | None, other: str | None,
                            project_clearance: float | None = None):
        candidates = []
        if kind == "clearance" and project_clearance is not None:
            candidates.append({
                "name": "zone connect clearance", "kind": kind,
                "min": float(project_clearance), "max": None, "source": "zone",
            })
        elif kind == "clearance":
            names = []
            for value in (net, other):
                if value:
                    cls_name, cls = self.netclass_for(value)
                    names.append(cls_name)
                    if isinstance(cls.get("clearance"), (int, float)):
                        candidates.append({
                            "name": f"netclass {cls_name} clearance", "kind": kind,
                            "min": float(cls["clearance"]), "max": None, "source": "project netclass",
                        })
            net_clearance = self.board_rules.get("net_clearance_mm", {})
            if isinstance(net_clearance, dict):
                for value in (net, other):
                    if value and isinstance(net_clearance.get(value), (int, float)):
                        candidates.append({
                            "name": f"net clearance {value}", "kind": kind,
                            "min": float(net_clearance[value]), "max": None,
                            "source": "board geometry rules",
                        })
            value = self._rule_value("min_clearance", "clearance_mm")
            if value is not None:
                candidates.append({
                    "name": "project min_clearance", "kind": kind,
                    "min": value, "max": None, "source": "project board rules",
                })
        elif kind == "track_width":
            # Netclass track width is a routing default in KiCad, not a DRC
            # constraint. Only board minimums and explicit custom rules bind.
            value = self._rule_value("min_track_width", "track_width_mm")
            if value is not None:
                candidates.append({
                    "name": "project min_track_width", "kind": kind,
                    "min": value, "max": None, "source": "project board rules",
                })
        elif kind == "via_diameter":
            if isinstance(self.board_rules.get("min_via_diameter"), (int, float)):
                candidates.append({"name": "project min_via_diameter", "kind": kind, "min": float(self.board_rules["min_via_diameter"]), "max": None, "source": "project board rules"})
        elif kind in ("hole_size", "via_drill", "pth_drill", "npth_drill", "slot", "npth_slot"):
            keys = {
                "via_drill": ("min_via_drill", "min_through_hole_diameter"),
                "pth_drill": ("min_through_hole_diameter",),
                "npth_drill": ("min_through_hole_diameter",),
                "hole_size": ("min_through_hole_diameter",),
                "slot": ("min_through_hole_diameter",),
                "npth_slot": ("min_through_hole_diameter",),
            }[kind]
            for key in keys:
                if isinstance(self.board_rules.get(key), (int, float)):
                    candidates.append({"name": f"project {key}", "kind": kind, "min": float(self.board_rules[key]), "max": None, "source": "project board rules"})
                    break
        elif kind in ("annular_width", "via_ring", "pth_ring"):
            keys = (("min_via_annular_width", "min_through_hole_annular_width")
                    if kind in ("via_ring", "pth_ring") else ("min_via_annular_width",))
            for key in keys:
                if isinstance(self.board_rules.get(key), (int, float)):
                    candidates.append({"name": f"project {key}", "kind": kind, "min": float(self.board_rules[key]), "max": None, "source": "project board rules"})
                    break
        elif kind == "hole_clearance":
            value = self._rule_value("min_hole_clearance", "hole_clearance_mm")
            if value is not None:
                candidates.append({"name": "project min_hole_clearance", "kind": kind, "min": value, "max": None, "source": "project board rules"})
        elif kind == "hole_to_hole":
            key = "min_hole_to_hole"
            if isinstance(self.board_rules.get(key), (int, float)):
                candidates.append({"name": f"project {key}", "kind": kind, "min": float(self.board_rules[key]), "max": None, "source": "project board rules"})
        elif kind == "edge_clearance":
            value = self._rule_value("min_copper_edge_clearance", "edge_clearance_mm")
            if value is not None:
                candidates.append({"name": "project min_copper_edge_clearance", "kind": kind, "min": value, "max": None, "source": "project board rules"})
        elif kind == "silk_clearance":
            key = "min_silk_clearance"
            if isinstance(self.board_rules.get(key), (int, float)):
                candidates.append({"name": f"project {key}", "kind": kind, "min": float(self.board_rules[key]), "max": None, "source": "project board rules"})
        elif kind == "text_height":
            key = "min_text_height"
            if isinstance(self.board_rules.get(key), (int, float)):
                candidates.append({"name": f"project {key}", "kind": kind, "min": float(self.board_rules[key]), "max": None, "source": "project board rules"})
        elif kind == "text_thickness":
            key = "min_text_thickness"
            if isinstance(self.board_rules.get(key), (int, float)):
                candidates.append({"name": f"project {key}", "kind": kind, "min": float(self.board_rules[key]), "max": None, "source": "project board rules"})
        elif kind == "mask_to_copper":
            key = "solder_mask_to_copper_clearance"
            if isinstance(self.board_rules.get(key), (int, float)):
                candidates.append({"name": f"project {key}", "kind": kind, "min": float(self.board_rules[key]), "max": None, "source": "project board rules"})
        for candidate in candidates:
            candidate.setdefault("origin", "zone" if candidate.get("source") == "zone" else "project")
        return candidates

    def applies(self, rule: dict, layer: str | None = None, context: dict | None = None) -> bool:
        return self._rule_applicable(rule, layer, context or {})

    def _rule_applicable(self, rule: dict, layer: str | None, context: dict) -> bool:
        rule_layer = str(rule.get("layer", ""))
        if rule_layer and layer:
            if rule_layer == "outer" and layer not in ("F.Cu", "B.Cu"):
                return False
            if rule_layer == "inner" and layer in ("F.Cu", "B.Cu"):
                return False
            if rule_layer not in ("outer", "inner") and rule_layer != layer:
                return False
        condition = str(rule.get("condition", ""))
        if condition:
            parsed = self._condition_cache.get(condition)
            if parsed is None:
                parsed = manufacturer.Condition(condition)
                self._condition_cache[condition] = parsed
            result = parsed.evaluate(context)
            if result is None:
                self.unsupported.append(f"unsupported manufacturer condition {condition!r}")
                return False
            if not result:
                return False
        return True

    def effective(self, kind: str, *, layer: str | None = None, net: str | None = None,
                  other_net: str | None = None, context: dict | None = None,
                  mode: str = "min", project_clearance: float | None = None,
                  conservative: bool = False) -> Effective | None:
        context = dict(context or {})
        project = self._project_candidates(kind, net, other_net, project_clearance)
        manufacturer_rules = []
        for rule in self.rules:
            if str(rule.get("kind")) != kind:
                continue
            if conservative and rule.get("condition"):
                # A context-free search projection must not assume a supported
                # predicate is false. Include its strongest bound instead.
                condition = str(rule["condition"])
                fields = manufacturer.Condition(condition).fields()
                known = {f"{prefix}.{field}" for prefix in ("A", "B")
                         for field in ("Type", "Layer", "Net", "NetClass", "Pad_Type",
                                       "Hole_Size_X", "Hole_Size_Y")}
                if fields is None or not fields <= known:
                    self.unsupported.append(f"unsupported manufacturer condition {condition!r}")
                    continue
                rule_layer = str(rule.get("layer", ""))
                if layer and rule_layer and rule_layer not in (layer, "outer", "inner"):
                    continue
                if layer and ((rule_layer == "outer" and layer not in ("F.Cu", "B.Cu")) or
                              (rule_layer == "inner" and layer in ("F.Cu", "B.Cu"))):
                    continue
                if rule.get("max") is not None:
                    self.unsupported.append(f"conditional maximum requires object verification: {condition!r}")
            elif not self._rule_applicable(rule, layer, context):
                continue
            value = rule.get("max") if mode == "max" else rule.get("min")
            if not isinstance(value, (int, float)):
                continue
            record = {
                "name": str(rule.get("name", "")),
                "kind": kind,
                "min": rule.get("min"),
                "max": rule.get("max"),
                "value": float(value),
                "source": str(rule.get("source", "manufacturer profile")),
                "layer": str(rule.get("layer", "")),
                "condition": str(rule.get("condition", "")),
                "dataset_version": str(rule.get("dataset_version", self.profile.get("dataset_version", "") if self.profile else "")),
                "origin": str(rule.get("origin", "manufacturer")),
            }
            if record["origin"] == "manufacturer":
                manufacturer_rules.append(record)
            else:
                project.append(record)
        value_key = "max" if mode == "max" else "min"
        candidates = [*project, *manufacturer_rules]

        def strongest(items):
            if not items:
                return None
            return max(items, key=lambda item: item[value_key]) if mode == "min" else min(
                items, key=lambda item: item[value_key]
            )

        def specificity(item):
            return (2 if item.get("condition") else 0) + (1 if item.get("layer") else 0)

        manufacturer_best = None
        if manufacturer_rules:
            if conservative:
                manufacturer_best = strongest(manufacturer_rules)
            else:
                top = max(specificity(item) for item in manufacturer_rules)
                manufacturer_best = strongest([item for item in manufacturer_rules
                                          if specificity(item) == top])
        project_best = strongest(project)
        if manufacturer_best is None and project_best is None:
            return None
        if manufacturer_best is None:
            chosen = project_best
        elif project_best is None:
            chosen = manufacturer_best
        else:
            chosen = strongest([manufacturer_best, project_best])
        value = chosen[value_key]
        return Effective(
            kind=kind,
            value=float(value),
            source=chosen.get("source", "unknown"),
            rule=chosen.get("name", ""),
            layer=chosen.get("layer", ""),
            condition=chosen.get("condition", ""),
            dataset_version=chosen.get("dataset_version", ""),
            mode=mode,
            provenance=tuple(candidates),
        )

    def minimum(self, kind: str, **kwargs) -> Effective | None:
        return self.effective(kind, mode="min", **kwargs)

    def clearance(self, net_a: str | None, net_b: str | None, layer: str, context: dict | None = None,
                  project_clearance: float | None = None) -> Effective | None:
        return self.minimum("clearance", layer=layer, net=net_a, other_net=net_b, context=context,
                            project_clearance=project_clearance)

    def maximum_known(self, kind: str) -> float:
        values = []
        for rule in self.rules:
            if str(rule.get("kind")) == kind and isinstance(rule.get("min"), (int, float)):
                values.append(float(rule["min"]))
        for key in ("min_clearance", "min_track_width", "min_via_diameter", "min_via_drill",
                    "min_hole_clearance", "min_hole_to_hole", "min_copper_edge_clearance",
                    "clearance_mm", "track_width_mm", "hole_clearance_mm", "edge_clearance_mm"):
            value = self.board_rules.get(key)
            if isinstance(value, (int, float)):
                values.append(float(value))
        if kind == "clearance":
            for _name, cls in self.classes.items():
                if isinstance(cls.get("clearance"), (int, float)):
                    values.append(float(cls["clearance"]))
            net_clearance = self.board_rules.get("net_clearance_mm", {})
            if isinstance(net_clearance, dict):
                values.extend(float(value) for value in net_clearance.values()
                              if isinstance(value, (int, float)))
        return max(values, default=0.0)

    def has_kind(self, kind: str) -> bool:
        if any(str(rule.get("kind")) == kind for rule in self.rules):
            return True
        return bool(self._project_candidates(kind, None, None))

    def severity(self, kind: str, default: str = "error") -> str:
        settings = self.project.get("board", {}).get("design_settings", {}) if isinstance(self.project, dict) else {}
        severities = settings.get("rule_severities", {}) if isinstance(settings, dict) else {}
        value = severities.get(kind) if isinstance(severities, dict) else None
        return value if value in ("error", "warning", "ignore") else default

    def describe(self) -> dict:
        return {
            "schema": SCHEMA,
            "manufacturer": self.catalog.get("manufacturer") if self.catalog else None,
            "profile": self.profile.get("id") if self.profile else None,
            "dataset_version": self.profile.get("dataset_version") if self.profile else None,
            "stackup": self.stackup.get("id") if self.stackup else None,
            "rules": len(self.rules),
            "unsupported": list(dict.fromkeys(self.unsupported)),
            "warnings": list(dict.fromkeys(self.warnings)),
        }
