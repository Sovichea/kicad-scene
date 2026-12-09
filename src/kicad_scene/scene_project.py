"""The installed KiCad Scene project lifecycle.

A manifest declares an authored source builder. Generation always writes
native outputs into a separate build directory; no demo registry is used.
Command builders are trusted project code, not a sandbox.
"""
from __future__ import annotations

import base64
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from uuid import uuid4

from . import pdn, viewer, sexpr, erc, parity, drc
from .native import discover
from .render import export_renders, verify_renders, project_hashes
from .scene_builder import build_scene_project
from .onboarding import CATALOG

MANIFEST = "scene-project.json"
SCHEMA = "kicad-scene-project/1"
REPORT_SCHEMA = "kicad-scene-generation/1"
STAGES = ("project", "render", "pdn", "preview")
CORE_STAGES = ("project", "preview")
FULL_STAGES = ("project", "render", "preview")
DELIVERY_STAGES = ("project", "verify", "pdn", "render", "preview")
DEFAULT_INTENT = "simulation/pdn/intent.json"
SAFE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*\Z")


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def relative_path(root, name, label):
    """Resolve a manifest path, rejecting escapes (including symlinks)."""
    if not isinstance(name, str) or not name or Path(name).is_absolute():
        raise ValueError(f"{label} must be a relative path")
    result = (root / name).resolve()
    if result != root and root not in result.parents:
        raise ValueError(f"{label} must stay inside {root}")
    return result


def project_root(path=None):
    if path is None:
        here = Path.cwd().resolve()
        for candidate in (here, *here.parents):
            if (candidate / MANIFEST).is_file():
                return candidate
        raise ValueError(f"no {MANIFEST} found; run kicad-scene init first")
    here = Path(path).expanduser().resolve()
    if here.name == MANIFEST:
        here = here.parent
    if not (here / MANIFEST).is_file():
        raise ValueError(f"no {MANIFEST} in {here}")
    return here


def load_manifest(root):
    config = json.loads((root / MANIFEST).read_text(encoding="utf-8"))
    if not isinstance(config, dict) or config.get("schema") != SCHEMA:
        raise ValueError(f"expected {SCHEMA} manifest")
    for key in ("id", "native_stem"):
        if not isinstance(config.get(key), str) or not SAFE_NAME.fullmatch(config[key]):
            raise ValueError(f"invalid manifest {key}")
    source = relative_path(root, config.get("source", "source"), "source")
    if source == root or not source.is_dir():
        raise ValueError("source must be an existing project subdirectory")
    builder = config.get("builder")
    if not isinstance(builder, dict) or builder.get("type") not in ("native", "scene", "command"):
        raise ValueError("builder.type must be native, scene or command")
    if builder["type"] == "scene":
        if builder.get("route") not in ("fill", "replay", "route"):
            raise ValueError("scene builder requires explicit routing strategy")
        if builder["route"] == "replay":
            replay = relative_path(source, builder.get("replay_script"), "replay_script")
            if not replay.is_file():
                raise ValueError("missing authored replay script")
    if builder["type"] == "command":
        command = builder.get("command")
        if not isinstance(command, list) or not command or not all(isinstance(x, str) and x for x in command):
            raise ValueError("builder.command must be a nonempty argument array")
        if not isinstance(builder.get("options", {}), dict):
            raise ValueError("builder.options must be an object")
        for key, flag in builder.get("options", {}).items():
            if key not in ("dataset", "kicad_cli") or not isinstance(flag, str) or not flag.startswith("--"):
                raise ValueError("invalid builder option")
    if "output" in config and (not isinstance(config["output"], str) or not config["output"]):
        raise ValueError("output must be a nonempty path")
    for key in ("catalog", "dataset"):
        if config.get(key) is not None and not isinstance(config[key], str):
            raise ValueError(f"{key} must be a path or URL")
    if builder["type"] == "command":
        for key in ("project_dir", "verification_dir"):
            if key in builder and not isinstance(builder[key], str):
                raise ValueError(f"builder.{key} must be a relative path")
        files = builder.get("verification_files", [])
        optional = builder.get("optional_verification_files", [])
        if not isinstance(files, list) or not all(isinstance(x, str) for x in files):
            raise ValueError("builder.verification_files must be an array of paths")
        if not isinstance(optional, list) or not all(isinstance(x, str) for x in optional):
            raise ValueError("builder.optional_verification_files must be an array of paths")
        if set(files) & set(optional):
            raise ValueError("required and optional verification files must not overlap")
    pdn_config = config.get("pdn", DEFAULT_INTENT)
    if pdn_config is not None:
        relative_path(root, pdn_config, "pdn intent")
    return config, source


def init_project(destination, name=None):
    """Create an independent empty native-source project, without overwrites."""
    requested = Path(destination).expanduser()
    if requested.is_symlink():
        raise ValueError("refusing to initialize through a symbolic link")
    target = requested.resolve()
    stem = name or target.name
    if not isinstance(stem, str) or not SAFE_NAME.fullmatch(stem):
        raise ValueError("project name must contain only letters, digits, dots, underscores or hyphens")
    if target.exists() and (not target.is_dir() or any(target.iterdir())):
        raise ValueError(f"initialization requires an empty directory: {target}")
    target.parent.mkdir(parents=True, exist_ok=True)
    # Prepare the complete scaffold before publishing it.
    with tempfile.TemporaryDirectory(prefix=".scene-init-", dir=target.parent) as tmp:
        stage = Path(tmp) / "project"
        stage.mkdir()
        source = stage / "source"
        source.mkdir()
        (stage / "library").mkdir()
        (stage / "simulation" / "pdn").mkdir(parents=True)
        write_json(stage / MANIFEST, {
            "schema": SCHEMA, "id": stem, "native_stem": stem,
            "source": "source", "builder": {"type": "native"},
        })
        (stage / ".gitignore").write_text("build/\nbuild.failed-*/\n*.kicad_prl\n*.lck\n*-backups/\n__pycache__/\n", encoding="utf-8")
        # A real but deliberately empty schematic and two-layer outline.
        # No circuit, electrical assumptions or qualification is invented.
        uid = str(uuid4())
        (source / f"{stem}.kicad_sch").write_text(
            f'(kicad_sch (version 20231120) (generator "kicad_scene") (uuid "{uid}") (paper "A4")\n'
            '  (lib_symbols)\n  (sheet_instances (path "/" (page "1")))\n)\n', encoding="utf-8")
        (source / f"{stem}.kicad_pcb").write_text(
            '(kicad_pcb (version 20240108) (generator "kicad_scene")\n'
            '  (general (thickness 1.6)) (paper "A4")\n'
            '  (layers (0 "F.Cu" signal) (31 "B.Cu" signal) (32 "B.Adhes" user) (33 "F.Adhes" user) '
            '(34 "B.Paste" user) (35 "F.Paste" user) (36 "B.SilkS" user) (37 "F.SilkS" user) '
            '(38 "B.Mask" user) (39 "F.Mask" user) (44 "Edge.Cuts" user))\n'
            '  (setup (pad_to_mask_clearance 0))\n'
            '  (gr_rect (start 10 10) (end 50 40) (stroke (width 0.05) (type default)) '
            f'(fill none) (layer "Edge.Cuts") (uuid "{uuid4()}"))\n)\n', encoding="utf-8")
        write_json(source / f"{stem}.kicad_pro", {})
        (stage / "library" / "README.md").write_text(
            "# Project-local libraries\n\n"
            "Use this directory for local catalogs and other authoring inputs. For libraries "
            "referenced by native KiCad library tables, keep them under source/library/ so "
            "both authored and generated projects resolve the same ${KIPRJMOD}/library paths.\n",
            encoding="utf-8")
        (stage / "simulation" / "pdn" / "README.md").write_text(
            "# PDN intent\n\n"
            "Add a valid intent.json when sources, loads, materials and power nets are known. "
            "Use `kicad-scene pdn --help` and the PDN workflow documentation. "
            "No empty or invented simulation is generated for this starter.\n", encoding="utf-8")
        (stage / "README.md").write_text(
            f"# {stem}\n\n"
            "This is an empty KiCad Scene project, with a provisional two-layer outline. "
            "Edit the authored native files under source/ or configure a scene or command builder "
            "in scene-project.json. Generated files are not the source of truth.\n\n"
            "```sh\nkicad-scene generate all\n"
            "kicad-scene generate all --pdn\n"
            "kicad-scene generate all --full\n"
            "kicad-scene generate delivery --force\n"
            "kicad-scene generate project\nkicad-scene generate render\n"
            "kicad-scene generate pdn\nkicad-scene generate preview\n"
            "kicad-scene generate all --force\n```\n\n"
            "Preview and PDN drawings come from kicad-scene and need no KiCad CLI; native 2D plots "
            "are publication artifacts and native images are used only for 3D. Native renders, "
            "and therefore `all --full` or `render`, require KiCad 10 CLI and a rasterizer. "
            "For complete PCB delivery use generate delivery, which requires intent.json and full renders. "
            "PDN is opt-in for quick all with --pdn; an explicit PDN request without intent "
            "fails. Generation does not certify electrical correctness.\n",
            encoding="utf-8")
        if target.exists():
            # Preserve the directory inode: `init .` must not detach the
            # calling shell from its current working directory.
            created = []
            try:
                for item in sorted(stage.rglob("*")):
                    dest = target / item.relative_to(stage)
                    if item.is_dir():
                        dest.mkdir()
                        created.append(dest)
                    else:
                        with dest.open("xb") as stream:
                            created.append(dest)
                            stream.write(item.read_bytes())
            except OSError:
                for dest in reversed(created):
                    if dest.is_dir():
                        try:
                            dest.rmdir()
                        except OSError:
                            pass
                    else:
                        dest.unlink(missing_ok=True)
                raise
        else:
            stage.rename(target)
    return target


def local_option(value, base):
    if not value:
        return None
    if "://" in value:
        return value
    return str((base / Path(value).expanduser()).resolve())


def tool_option(value):
    if not value:
        return None
    value = os.path.expanduser(value)
    if os.sep in value or (os.altsep and os.altsep in value):
        return str(Path(value).resolve())
    return value


def build_output(root, source, config, output):
    requested = root / Path(output or config.get("output", "build")).expanduser()
    if requested.is_symlink():
        raise ValueError("refusing a symbolic-link output directory")
    path = requested.resolve()
    if path == root or path in root.parents or path == source or source in path.parents or path in source.parents:
        raise ValueError("output must not overwrite authored project source")
    protected_names = ["simulation", "library", "export", ".git"]
    if config.get("pdn"):
        protected_names.append(config["pdn"])
    for name in protected_names:
        protected = (root / name).resolve()
        if path == protected or protected in path.parents or path in protected.parents:
            raise ValueError(f"output must not overwrite {name}")
    return path


def report_owner(root, config):
    return {"schema": REPORT_SCHEMA, "project_root": str(root), "id": config["id"]}


def read_report(out, owner):
    path = out / "generation.json"
    if not path.is_file() or path.is_symlink():
        raise ValueError(f"not a managed build directory: {out}; choose a new --output")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("_project") != owner:
        raise ValueError(f"build directory belongs to another project: {out}")
    return data


def check_native(native, stem):
    for suffix in (".kicad_pro", ".kicad_sch", ".kicad_pcb"):
        path = native / (stem + suffix)
        if not path.is_file():
            raise RuntimeError(f"missing generated native file: {path}")


def validate_native(native, stem):
    check_native(native, stem)
    project = json.loads((native / (stem + ".kicad_pro")).read_text(encoding="utf-8"))
    if not isinstance(project, dict):
        raise ValueError("generated project metadata must be a JSON object")
    for suffix, tag in ((".kicad_sch", "kicad_sch"), (".kicad_pcb", "kicad_pcb")):
        node = sexpr.parse_file(native / (stem + suffix))
        if not node or node[0] != tag:
            raise ValueError(f"generated {suffix} is not a {tag} document")


def _copy_native(source, target, *, clean_evidence=False):
    ignored = [
        "*.kicad_prl", "*.lck", "*-backups", "__pycache__", ".git",
        "*.review.html",
    ]
    if clean_evidence:
        ignored += [
            "board.json", "fabrication.json", "routing-intent.json",
            "mechanical-placement.json", "routed-copper.json",
            "schematic.net", "fill-report.json", "native-drc.json",
            "acceptance.json",
        ]
    shutil.copytree(source, target, ignore=shutil.ignore_patterns(*ignored))


def _build_native(root, source, config, args, stage, catalog, dataset):
    """Run the declared source builder into a fresh stage directory."""
    builder = config["builder"]
    stem = config["native_stem"]
    native = stage / "project"
    work = stage / "work"
    verification = stage / "verification"
    steps = []
    env = dict(os.environ, PYTHON=sys.executable, KICAD_SCENE_CATALOG=catalog,
               KICAD_SCENE_PROJECT=str(root))
    env.pop("JLCPCB_DATASET", None)
    if dataset:
        env["JLCPCB_DATASET"] = dataset

    def run(name, command, *, stdout=None, required=True):
        print(name, flush=True)
        proc = subprocess.run([str(arg) for arg in command], cwd=root, env=env,
                              text=True, capture_output=True)
        steps.append({"name": name, "exit_code": proc.returncode})
        if stdout is not None:
            Path(stdout).write_text(proc.stdout, encoding="utf-8")
        elif proc.stdout:
            print(proc.stdout, end="")
        if proc.stderr:
            print(proc.stderr, end="", file=sys.stderr)
        if required and proc.returncode:
            raise RuntimeError(f"{name} failed ({proc.returncode})")
        return proc.returncode

    def cli(name, *arguments, **kwargs):
        return run(name, [sys.executable, "-m", "kicad_scene", *arguments], **kwargs)

    try:
        if builder["type"] == "native":
            _copy_native(source, native)
            verification.mkdir()
            qualification = "native source copied; electrical verification not run"
        elif builder["type"] == "scene":
            replay = None
            if builder["route"] == "replay":
                replay = relative_path(source, builder["replay_script"], "replay_script")
            project = build_scene_project(
                source, work, stem, catalog, dataset, run, cli,
                route_mode=builder["route"], replay_script=replay,
                render_scene=builder.get("render_scene", True))
            _copy_native(project.parent, native, clean_evidence=True)
            shutil.copytree(work / "export" / "verification", verification)
            qualification = "standalone candidate checks passed; not a fabrication release"
        else:
            values = {"python": sys.executable, "root": str(root), "source": str(source),
                      "work": str(work), "catalog": catalog, "stem": stem}
            try:
                command = [token.format_map(values) for token in builder["command"]]
            except (KeyError, ValueError) as exc:
                raise ValueError(f"invalid builder command placeholder: {exc}") from exc
            for key, flag in builder.get("options", {}).items():
                value = dataset if key == "dataset" else args.kicad_cli
                if value:
                    command += [flag, value]
            run("run authored project builder", command)
            built = relative_path(work, builder.get("project_dir", "project"), "builder project_dir")
            _copy_native(built, native, clean_evidence=True)
            reports = builder.get("verification_dir")
            if reports is not None:
                shutil.copytree(relative_path(work, reports, "builder verification_dir"), verification)
            else:
                verification.mkdir()
            for name in builder.get("verification_files", []):
                src = relative_path(work, name, "builder verification file")
                if not src.is_file():
                    raise ValueError(f"missing builder verification file: {name}")
                if (verification / src.name).exists():
                    raise ValueError(f"duplicate verification filename: {src.name}")
                shutil.copy2(src, verification / src.name)
            for name in builder.get("optional_verification_files", []):
                src = relative_path(work, name, "builder optional verification file")
                if not src.is_file():
                    continue
                if (verification / src.name).exists():
                    raise ValueError(f"duplicate verification filename: {src.name}")
                shutil.copy2(src, verification / src.name)
            qualification = "authored builder completed; consult its verification evidence"
        validate_native(native, stem)
        intent = config.get("pdn", DEFAULT_INTENT)
        if intent is not None:
            intent_source = relative_path(root, intent, "pdn intent")
            if intent_source.is_file():
                target = native / DEFAULT_INTENT
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(intent_source, target)
        write_json(verification / "generation-project.json", {
            "builder": builder["type"], "steps": steps, "status": "complete",
            "qualification": qualification, "manufacturing_release": False,
        })
    except Exception:
        verification.mkdir(exist_ok=True)
        write_json(verification / "generation-project.json", {
            "builder": builder["type"], "steps": steps, "status": "failed",
            "manufacturing_release": False,
        })
        raise


def _install_stage(stage, out):
    # Only managed directories can reach this replacement branch. Keep
    # the previous build until the replacement has completed.
    if not out.exists():
        stage.rename(out)
        return
    backup = stage.parent / "previous"
    out.rename(backup)
    try:
        stage.rename(out)
    except OSError:
        backup.rename(out)
        raise


def generate(args):
    try:
        return _generate(args)
    except OSError as exc:
        raise ValueError(str(exc)) from exc


def _generate(args):
    root = project_root(args.directory)
    config, source = load_manifest(root)
    out = build_output(root, source, config, args.output)
    owner = report_owner(root, config)
    stem = config["native_stem"]
    catalog = (local_option(args.catalog, Path.cwd())
               or local_option(os.environ.get("KICAD_SCENE_CATALOG"), Path.cwd())
               or local_option(config.get("catalog"), root) or CATALOG)
    dataset = (local_option(args.dataset, Path.cwd())
               or local_option(os.environ.get("JLCPCB_DATASET"), Path.cwd())
               or local_option(config.get("dataset"), root))
    for label, value in (("catalog", catalog), ("dataset", dataset)):
        if value and "://" not in value:
            location = Path(value).resolve()
            if out == location or out in location.parents:
                raise ValueError(f"output must not overwrite the {label} input")
    args.kicad_cli = tool_option(args.kicad_cli)
    args.rasterizer = tool_option(args.rasterizer)
    delivery = args.stage == "delivery"
    if not delivery and any((args.manufacturer, args.profile, args.stackup)):
        raise ValueError("manufacturing overrides are only supported for generate delivery")
    if delivery:
        args.full = True
        selected = DELIVERY_STAGES
    elif args.stage == "all":
        base = FULL_STAGES if args.full else CORE_STAGES
        selected = base[:-1] + (("pdn",) if args.pdn else ()) + base[-1:]
    else:
        selected = (args.stage,)
    report = {"_project": owner}
    if out.exists():
        report = read_report(out, owner)
    if "project" in selected:
        if out.exists() and not args.force:
            raise ValueError(f"build already exists: {out}; use --force or choose --output")
        out.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=".scene-build-", dir=out.parent) as temp:
            stage = Path(temp) / "candidate"
            stage.mkdir()
            report = {"_project": owner}
            try:
                _build_native(root, source, config, args, stage, catalog, dataset)
            except (OSError, ValueError, RuntimeError, KeyError, subprocess.CalledProcessError) as exc:
                report["project"] = {"status": "failed", "reason": str(exc)}
                if delivery:
                    report["delivery"] = {"status": "failed", "reason": "project generation failed",
                                          "manufacturing_release": False}
                write_json(stage / "generation.json", report)
                if out.exists():
                    # Preserve both the valid previous build and failed work.
                    failed = out.parent / (out.name + ".failed-" + uuid4().hex[:8])
                    stage.rename(failed)
                    print(f"Failed build retained: {failed}", file=sys.stderr)
                else:
                    stage.rename(out)
                print(f"project: {exc}", file=sys.stderr)
                return 1
            report["project"] = {"status": "complete"}
            write_json(stage / "generation.json", report)
            _install_stage(stage, out)
        print(f"KiCad project: {out / 'project' / (stem + '.kicad_pro')}")
    elif not out.is_dir() or report.get("project", {}).get("status") != "complete":
        raise ValueError("generate project first")
    if not delivery and "delivery" in report:
        report["delivery"] = {"status": "pending",
                              "reason": "independent stage changed; rerun generate delivery",
                              "manufacturing_release": False}
        write_json(out / "generation.json", report)
    native = out / "project" / (stem + ".kicad_pro")

    def require_project():
        check_native(native.parent, stem)

    def verify():
        require_project()
        # Check the exact serialized deliverable, even for native-copy builders.
        reports = out / "verification"
        reports.mkdir(exist_ok=True)
        checks = (
            ("erc", erc.check, erc.exit_code, {}),
            ("parity", parity.check, parity.exit_code, {}),
            ("drc", drc.check, drc.exit_code,
             {"require_current_zones": True, "dataset_path": dataset,
              "manufacturer_name": args.manufacturer, "profile_id": args.profile,
              "stackup_id": args.stackup}),
        )
        failures = []
        for name, check, exit_code, options in checks:
            try:
                result = check(native, **options)
                write_json(reports / ("delivery-" + name + ".json"), result)
                if exit_code(result, strict=True):
                    failures.append(name)
            except (OSError, ValueError, RuntimeError, KeyError) as exc:
                write_json(reports / ("delivery-" + name + ".json"),
                           {"status": "failed", "reason": str(exc)})
                failures.append(name)
        write_json(reports / "delivery-verification.json", {
            "status": "failed" if failures else "complete",
            "failed_checks": failures, "project_sources": project_hashes(native.parent),
            "manufacturing_release": False,
        })
        if failures:
            raise RuntimeError("strict final verification failed: " + ", ".join(failures))

    def render():
        require_project()
        cli = discover(args.kicad_cli)
        if cli is None:
            raise RuntimeError("render requires a working KiCad 10 CLI")
        rasterizer = (args.rasterizer or os.environ.get("RSVG_CONVERT")
                      or shutil.which("rsvg-convert") or shutil.which("cairosvg"))
        if not rasterizer:
            raise RuntimeError("render requires rsvg-convert or cairosvg")

        def run(name, command):
            print(name, flush=True)
            subprocess.run([str(arg) for arg in command], cwd=root, check=True)

        # Retain previous renders on failed regeneration.
        with tempfile.TemporaryDirectory(prefix=".render-", dir=out) as tmp:
            saved = Path(tmp)
            paths = [out / "render", out / "render-pending"]
            if any(path.exists() for path in paths) and not args.force:
                raise RuntimeError("render already exists; use --force to regenerate")
            moved = []
            for path in paths:
                if path.exists():
                    path.rename(saved / path.name)
                    moved.append(path)
            try:
                export_renders(out, stem, run, str(cli), rasterizer,
                               require_verified=False, include_inner=args.full,
                               quick=not args.full)
            except Exception:
                for path in paths:
                    if path.exists():
                        failed = out / ("render-failed-" + uuid4().hex[:8])
                        path.rename(failed)
                        print(f"Failed render retained: {failed}", file=sys.stderr)
                for path in moved:
                    (saved / path.name).rename(path)
                raise

    def simulate():
        require_project()
        intent = config.get("pdn", DEFAULT_INTENT)
        intent_source = relative_path(root, intent, "pdn intent") if intent is not None else None
        if intent_source is None or not intent_source.is_file():
            raise ValueError("no authored PDN intent; configure pdn in scene-project.json")
        target = native.parent / DEFAULT_INTENT
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(intent_source, target)
        summaries = pdn.solve(native, force=True)
        for summary in summaries:
            print(f"PDN {summary['scenario']}: {summary['status']}", flush=True)
        if not summaries or any(s["status"] != "qualified" for s in summaries):
            raise RuntimeError("one or more PDN scenarios are not qualified; diagnostics retained")

    def preview():
        require_project()
        target = viewer.export_review(native, force=True, quick=not args.full)
        print(f"Preview: {target}")
        if delivery and all(report.get(stage, {}).get("status") == "complete"
                            for stage in ("verify", "pdn", "render")):
            # Do not accept a merely existing HTML file or a stale/partial heatmap.
            verification = json.loads((out / "verification/delivery-verification.json").read_text(encoding="utf-8"))
            if verification["project_sources"] != project_hashes(native.parent):
                raise RuntimeError("native project changed after final verification")
            verify_renders(out, stem)
            pdn_status = pdn.status(native)
            rows = pdn_status["results"]
            expected = {scenario["id"] for scenario in pdn.load_intent(native.parent / DEFAULT_INTENT)["scenarios"]}
            if ({row["scenario"] for row in rows} != expected or not rows or
                    any(not row["fresh"] or row["status"] != "qualified" for row in rows)):
                raise RuntimeError("PDN results are missing, stale or unqualified")
            html = target.read_text(encoding="utf-8")
            for side in ("top", "bottom"):
                data = (out / "render" / f"pcb-{side}-3d.png").read_bytes()
                image = "data:image/png;base64," + base64.b64encode(data).decode("ascii")
                if f'<img src="{image}" alt="pcb-{side}-3d.png"' not in html:
                    raise RuntimeError(f"review HTML omitted the {side} 3D render")
            match = re.search(r'<script id="pdn-data" type="application/json">(.*?)</script>', html, re.S)
            embedded = json.loads(match[1])["results"] if match else []
            if ({row["scenario"] for row in embedded} != expected or
                    any(not row.get("images") for row in embedded)):
                raise RuntimeError("review HTML omitted required PDN heatmaps")

    handlers = {"verify": verify, "render": render, "pdn": simulate, "preview": preview}
    failed = False
    for stage in selected:
        if stage == "project":
            continue
        if delivery and stage in ("pdn", "render") and report.get("verify", {}).get("status") != "complete":
            failed = True
            report[stage] = {"status": "blocked", "reason": "strict final verification must pass first"}
            write_json(out / "generation.json", report)
            continue
        try:
            result = handlers[stage]()
            report[stage] = ({"status": result[0], "reason": result[1]}
                             if result else {"status": "complete"})
        except (OSError, ValueError, RuntimeError, KeyError, subprocess.CalledProcessError) as exc:
            failed = True
            report[stage] = {"status": "failed", "reason": str(exc)}
            print(f"{stage}: {exc}", file=sys.stderr)
        write_json(out / "generation.json", report)
    if delivery:
        report["delivery"] = {"status": "failed" if failed else "complete",
                              "qualification": "artifact generation only; human M6 approval required",
                              "manufacturing_release": False}
        write_json(out / "generation.json", report)
    return int(failed)


def _init(args):
    try:
        target = init_project(args.directory, args.name)
    except OSError as exc:
        raise ValueError(str(exc)) from exc
    print(f"Initialized KiCad Scene project: {target}")
    return 0


def add_parsers(sub):
    init = sub.add_parser("init", help="initialize a new KiCad Scene project")
    init.add_argument("directory", nargs="?", default=".", help="new or empty project directory")
    init.add_argument("--name", help="project id and native filename stem")
    init.set_defaults(func=_init)
    command = sub.add_parser("generate", help="generate artifacts from a KiCad Scene project")
    command.add_argument("stage", choices=("all", "delivery", *STAGES), nargs="?", default="all")
    command.add_argument("directory", nargs="?", help="project directory or scene-project.json; default nearest project")
    command.add_argument("--output", help="build directory (relative to project)")
    command.add_argument("--catalog", help="offline catalog directory or URL")
    command.add_argument("--dataset", help="local manufacturing dataset")
    command.add_argument("--manufacturer", help="approved manufacturer for final delivery DRC")
    command.add_argument("--profile", help="approved fabrication profile for final delivery DRC")
    command.add_argument("--stackup", help="approved physical stackup for final delivery DRC")
    command.add_argument("--kicad-cli", help="KiCad 10 CLI executable")
    command.add_argument("--rasterizer", help="rsvg-convert or cairosvg executable")
    command.add_argument("--force", action="store_true", help="replace an existing managed build or render")
    command.add_argument("--pdn", action="store_true",
                         help="include the DC PDN stage when running all")
    command.add_argument("--full", action="store_true",
                         help="render native KiCad images and use the full kicad-scene preview")
    command.set_defaults(func=generate)
