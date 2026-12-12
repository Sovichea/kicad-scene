"""Manufacturer catalog import and conditional-rule regressions."""
import json
import zipfile

from kicad_scene import manufacturer


def dataset_files():
    profiles = {
        "test-2l": {
            "layers": 2,
            "outer_oz": 1,
            "inner_oz": None,
            "mode": "standard",
            "edge": "routed",
            "width": 0.15,
            "inner_width": 0.15,
            "via_diameter": 0.6,
            "via_drill": 0.3,
            "via_ring": 0.15,
            "pth_drill": 0.3,
            "pth_ring": 0.15,
            "npth_drill": 0.5,
            "slot": 0.4,
            "npth_slot": 1.0,
            "edge_mm": 0.3,
            "mask_bridge": 0.1,
            "mask_to_copper": 0.1,
        }
    }
    stackups = [{
        "id": "test-2l-1.6",
        "layers": 2,
        "gaps": [[{"kind": "core", "thickness": 1.53}]],
        "copper_oz": [1, 1],
        "calculated_total_mm": 1.6,
    }]
    dru = """
(rule "outer track" (layer "F.Cu") (constraint track_width (min 0.15))
  (condition "A.Type == 'Track'"))
(rule "pad clearance" (constraint clearance (min 0.2))
  (condition "A.Type == 'Pad' && B.Type == 'Pad'"))
(rule "unsupported expression" (constraint clearance (min 0.3))
  (condition "A.Type ~= 'Via'"))
"""
    return profiles, stackups, dru


def write_dataset(directory):
    profiles, stackups, dru = dataset_files()
    (directory / "profiles.json").write_text(json.dumps(profiles), encoding="utf-8")
    (directory / "stackups.json").write_text(json.dumps(stackups), encoding="utf-8")
    (directory / "rules").mkdir()
    (directory / "rules" / "test-2l.kicad_dru").write_text(dru, encoding="utf-8")


def test_import_is_deterministic_and_validates(tmp_path):
    directory = tmp_path / "dataset"
    directory.mkdir()
    write_dataset(directory)
    first = manufacturer.import_dataset(directory)
    second = manufacturer.import_dataset(directory)
    assert first == second
    assert first["dataset_version"] == manufacturer.DATASET_VERSION
    assert first["validation"]["status"] == "pass"
    profile = first["profiles"]["test-2l"]
    assert len(profile["rules"]) == 3
    assert {rule["kind"] for rule in profile["rules"]} == {"track_width", "clearance"}
    assert profile["rules"][0]["source"].endswith("test-2l.kicad_dru")
    stackup, = first["stackups"].values()
    assert stackup["layers"] == 2


def test_import_from_zip_and_select_stackup(tmp_path):
    source = tmp_path / "dataset"
    source.mkdir()
    write_dataset(source)
    archive = tmp_path / "dataset.zip"
    with zipfile.ZipFile(archive, "w") as handle:
        for path in source.rglob("*"):
            if path.is_file():
                handle.write(path, "jlcpcb-kicad/" + path.relative_to(source).as_posix())
    catalog = manufacturer.load_catalog("jlcpcb", archive)
    directory_catalog = manufacturer.load_catalog("jlcpcb", source)
    assert catalog["profiles"] == directory_catalog["profiles"]
    assert catalog["stackups"] == directory_catalog["stackups"]
    profile, stackup = manufacturer.select_profile(catalog, "test-2l", stackup_id="test-2l-1.6")
    assert profile["id"] == "test-2l"
    assert stackup["id"] == "test-2l-1.6"
    try:
        manufacturer.select_profile(catalog, "test-2l", stackup_id="missing")
    except ValueError:
        pass
    else:
        raise AssertionError("unknown stackup must fail")


def test_condition_parser_is_safe_and_explicit():
    condition = manufacturer.Condition("A.Type == 'Pad' && B.Type == 'Track'")
    assert condition.evaluate({"A.Type": "Pad", "B.Type": "Track"}) is True
    assert condition.evaluate({"A.Type": "Pad", "B.Type": "Via"}) is False
    assert manufacturer.Condition("A.Type ~= 'Via'").evaluate({"A.Type": "Via"}) is None
    assert manufacturer.Condition("").evaluate({}) is None


def test_manufacturer_cli_lists_and_writes_catalog(tmp_path, capsys):
    from kicad_scene.cli import main

    output = tmp_path / "catalog.json"
    assert main(["manufacturer", "--format", "json", "-o", str(output)]) == 0
    catalog = json.loads(output.read_text(encoding="utf-8"))
    assert len(catalog["profiles"]) == 5
    capsys.readouterr()
    assert main(["manufacturer", "--profile", "fr4-4l-o1-i0.5-standard-color-routed"]) == 0
    assert "4 layers" in capsys.readouterr().out


def test_manufacturer_coverage_inventory_counts_families():
    catalog = manufacturer.builtin_catalog()
    coverage = manufacturer.coverage_inventory(catalog)
    assert coverage["schema"] == "kicad-scene-manufacturer-coverage/1"
    assert coverage["profiles"] == 5
    assert coverage["totals"]["rule_records"] > 0
    families = {row["family"] for row in coverage["families"]}
    assert "clearance" in families and "hole_to_hole" in families
    assert coverage["totals"]["unsupported_conditions"] == 0


def test_manufacturer_coverage_cli(tmp_path, capsys):
    from kicad_scene.cli import main

    output = tmp_path / "coverage.json"
    assert main(["manufacturer", "--coverage", "--coverage-only",
                 "--format", "json", "-o", str(output)]) == 0
    coverage = json.loads(output.read_text(encoding="utf-8"))
    assert coverage["totals"]["families"] > 0
    capsys.readouterr()


def test_builtin_profiles_have_provenance_and_supported_rules():
    catalog = manufacturer.builtin_catalog()
    for profile in catalog["profiles"].values():
        assert profile["dataset_version"]
        assert profile["source"].startswith("https://")
        assert profile["validation_status"] == "conservative_builtin"
        assert profile["rules"]
        assert all(rule["source"] == "manufacturer profile" for rule in profile["rules"])
        assert all(rule["dataset_version"] == profile["dataset_version"]
                   for rule in profile["rules"])
    result = manufacturer.filter_profiles(catalog, layers=4)
    assert len(result) == 2


def test_demo_stackups_are_physical_and_compatible():
    from kicad_scene.pcb_export import stackup_setup

    catalog = manufacturer.builtin_catalog()
    assert manufacturer.validate_catalog(catalog)["status"] == "pass"
    for sid, expected in (("JLC04161H-1080", 1.57916), ("JLC04161H-1080A", 1.54716)):
        profile, stackup = manufacturer.select_profile(
            catalog, "fr4-4l-o1-i0.5-standard-color-routed", stackup_id=sid)
        assert profile["layers"] == stackup["layers"] == 4
        assert stackup["copper_oz"] == [1, .5, .5, 1]
        assert stackup["source"] == "https://jlcpcb.com/impedance"
        native, thickness = stackup_setup(stackup, ["F.Cu", "In1.Cu", "In2.Cu", "B.Cu"])
        assert abs(thickness - expected) < 1e-6
        assert "NP-155F FR-4 core" in native


def test_small_via_profile_is_explicit_and_does_not_relax_project_rules():
    from kicad_scene.constraints import ConstraintResolver

    catalog = manufacturer.builtin_catalog()
    standard, _ = manufacturer.select_profile(catalog, "fr4-4l-o1-i0.5-standard-color-routed")
    small, _ = manufacturer.select_profile(catalog, "fr4-4l-o1-i0.5-small-via-color-routed")
    assert standard["via_diameter"] == .45
    assert small["via_diameter"] == .4 and small["via_drill"] == .2 and small["via_ring"] == .1
    assert "Extra-cost" in small["notice"]
    assert small["mode"] != standard["mode"]
    resolver = ConstraintResolver(catalog=catalog, profile=small)
    for kind, expected in (("via_diameter", .4), ("via_drill", .2), ("via_ring", .1)):
        assert resolver.minimum(kind, conservative=True).value == expected
    conservative = ConstraintResolver(catalog=catalog, profile=small, board_rules={
        "min_via_diameter": .6, "min_through_hole_diameter": .3, "min_via_annular_width": .15})
    assert conservative.minimum("via_diameter", conservative=True).value == .6
    assert conservative.minimum("via_drill", conservative=True).value == .3
    assert conservative.minimum("via_ring", conservative=True).value == .15
    for key in ("width", "inner_width", "pth_drill", "pth_ring", "npth_drill", "edge_mm"):
        assert small[key] == standard[key]
