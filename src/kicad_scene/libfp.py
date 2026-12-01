"""Footprint library definitions as scene items."""

from __future__ import annotations

from pathlib import Path

from . import sexpr
from .pcb import BoardLoader
from .scene import Document, Scene


def load(path) -> Scene:
    path = Path(path)
    scene = Scene(project=path.stem, root=str(path))
    if path.suffix == ".pretty" or path.is_dir():
        files = sorted(path.glob("*.kicad_mod"))
        name = path.stem
    else:
        files = [path]
        name = path.stem
    doc = Document(name=name, kind="footprints", path=str(path))
    doc.meta["library"] = name
    for file in files:
        try:
            _footprint(file, doc, scene)
        except Exception as error:
            scene.errors.append(f"{file.name}: {error}")
    scene.docs.append(doc)
    scene.meta["footprints"] = sum(1 for item in doc.items if item.kind == "footprint")
    return scene


def _footprint(file: Path, doc: Document, scene: Scene) -> None:
    tree = sexpr.parse_file(file)
    if sexpr.tag(tree) not in ("footprint", "module"):
        raise ValueError("not a footprint")
    if sexpr.child(tree, "at") is None:
        tree.append(["at", "0", "0", "0"])
    loader = BoardLoader(file)
    loader.nets = {}
    loader.doc = doc
    loader.scene = scene
    uid = str(sexpr.value(tree, "uuid", "")) or f"{file.stem}:{len([item for item in doc.items if item.kind == 'footprint'])}"
    before = len(doc.items)
    loader._footprint(tree, uid)
    name = str(tree[1]) if len(tree) > 1 else file.stem
    seen = set()
    for index, item in enumerate(doc.items[before:], start=before):
        if not item.uid or item.uid in seen:
            item.uid = f"{file.stem}:{item.kind}:{index}"
        seen.add(item.uid)
        if item.kind == "footprint":
            item.meta["library"] = name
            item.meta["file"] = file.name
            item.ref = "REF**"
    doc.meta.setdefault("footprints", []).append(name)
