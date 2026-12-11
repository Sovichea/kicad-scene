"""Catalog-first agent commands with real compiler output and reference shards."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

from kicad_scene import catalog_package, library, onboarding, setup_cli
from test_library_compiler import HEADER, BASE, ALIAS, FOOTPRINT

ROOT = Path(__file__).resolve().parents[1]


def run(project, *args):
    result = subprocess.run([sys.executable, "-m", "kicad_scene", "catalog", *map(str, args)],
                            cwd=project, text=True, capture_output=True, timeout=40)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


@pytest.fixture
def project(tmp_path):
    return setup_cli.create_project(tmp_path / "board", ROOT)


@pytest.fixture
def library_source(tmp_path):
    symbols = tmp_path / "symbols"
    footprints = tmp_path / "footprints" / "Test.pretty"
    symbols.mkdir()
    footprints.mkdir(parents=True)
    (symbols / "Packed.kicad_sym").write_text(HEADER + BASE + ALIAS + ")")
    (footprints / "Part.kicad_mod").write_text(FOOTPRINT)
    compiled = tmp_path / "compiled"
    assert library.build(symbols, footprints.parent, compiled)["status"] == "complete"
    packed = tmp_path / "library"
    catalog_package.build_package(compiled, packed, quality=4)
    return packed


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def sha(value):
    return hashlib.sha256(value).hexdigest()


@pytest.fixture
def reference_source(tmp_path):
    brotli = pytest.importorskip("brotli")
    root = tmp_path / "reference"
    root.mkdir()
    files = {}
    locators = {}
    def put(rel, payload):
        raw = canonical(payload) + b"\n"
        packed = brotli.compress(raw)
        name = rel + ".br"
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(packed)
        files[rel] = dict(path=name, compressed_bytes=len(packed), uncompressed_bytes=len(raw),
                          compressed_sha256=sha(packed), uncompressed_sha256=sha(raw))
    fields = ["id", "manufacturer", "family", "product", "revision", "layers", "via", "interfaces", "patterns", "components", "license", "public"]
    put("search.json", {"schema": "kicad-scene-reference-search/1", "fields": fields,
                        "records": [["board-a", "Demo", "BGA", "DDR5 test", "rev-1", 6, "through", "DDR5", "bga_backside_decoupling", 20, "MIT", "true"],
                                    ["board-b", "Demo", "USB", "USB test", "rev-2", 2, "through", "USB", "usb_interface", 5, "MIT", "true"]]})
    for kind, payload in {
        "summary": {"id": "board-a", "source": {"revision": "rev-1", "license": {"spdx": "MIT"}}},
        "patterns": {"patterns": [{"id": "board-a:decoupling:1", "kind": "bga_backside_decoupling", "members": []},
                                   {"id": "board-a:usb:1", "kind": "usb_interface", "members": []}]},
        "placement": {"components": [{"reference": "U1", "at_mm": [1, 2]}]},
        "routing": {"vias": [], "tracks": []},
        "metrics": {"patterns": {}},
    }.items():
        rel = f"boards/board-a/{kind}.json"
        put(rel, payload)
        locators[kind] = rel
    manifest = {"schema": "kicad-scene-reference-package/1", "catalog_id": sha(b"fixture"),
                "files": files, "boards": [{"id": "board-a", "locators": locators}, {"id": "board-b", "locators": {}}]}
    manifest["package_id"] = sha(canonical(manifest))
    (root / "manifest.json").write_bytes(canonical(manifest))
    return root


def test_catalog_discovery(project, monkeypatch):
    monkeypatch.chdir(project)
    status = run(project, "status")
    assert status["access"] == "not_tested"
    assert "catalog library search" in status["library"]["commands"]
    assert "catalog reference patterns" in status["reference"]["commands"]
    assert onboarding.capabilities(["catalog"])["catalog"]["reference"] == status["reference"]
    assert (project / ".kicad-scene/CATALOGS.md").is_file()
    assert "catalog library search" in (project / "AGENTS.md").read_text()
    assert "catalog reference search" in (project / "AGENTS.md").read_text()


def test_library_search_exact_and_pair(project, library_source, monkeypatch):
    monkeypatch.setenv("KICAD_SCENE_LIBRARY_CATALOG", str(library_source))
    hits = run(project, "library", "search", "Alias", "--kind", "symbol", "--limit", 1)
    assert hits["result"]["results"][0]["id"] == "Packed:Alias"
    symbol = run(project, "library", "symbol", "Packed:Alias")["result"]
    assert {p["number"] for p in symbol["pins"]} == {"1", "2"}
    assert "definition" in run(project, "library", "symbol", "Packed:Alias", "--full")["result"]
    footprint = run(project, "library", "footprint", "Test:Part")["result"]
    assert {p["number"] for p in footprint["pads"]} >= {"1", "2"}
    assert run(project, "library", "pair", "Packed:Alias", "Test:Part")["result"]["parity"] == {"missing": [], "extra": []}
    failure = subprocess.run([sys.executable, "-m", "kicad_scene", "catalog", "library", "symbol", "Packed:Alias", "--package-id", "wrong"], cwd=project, text=True, capture_output=True)
    assert failure.returncode == 2 and "identity mismatch" in failure.stderr


def test_reference_search_and_artifacts(project, reference_source):
    args = ("--source", reference_source)
    result = run(project, "reference", "search", "DDR5 BGA", "--limit", 1, *args)
    assert result["result"]["results"][0]["id"] == "board-a"
    assert "advisory" not in result["result"] and "evidence only" in result["policy"]
    assert run(project, "reference", "board", "board-a", *args)["result"]["source"]["revision"] == "rev-1"
    patterns = run(project, "reference", "patterns", "board-a", "--kind", "bga_backside_decoupling", *args)["result"]
    assert patterns["total"] == 1 and patterns["results"][0]["id"] == "board-a:decoupling:1"
    output = project / "outputs/placement.json"
    run(project, "reference", "placement", "board-a", "-o", output, *args)
    assert json.loads(output.read_text())["result"]["components"][0]["reference"] == "U1"
    assert run(project, "reference", "routing", "board-a", *args)["result"]["tracks"] == []
    assert run(project, "reference", "metrics", "board-a", *args)["result"]["patterns"] == {}
    corrupt = reference_source / "search.json.br"
    corrupt.write_bytes(b"bad")
    result = subprocess.run([sys.executable, "-m", "kicad_scene", "catalog", "reference", "search", "DDR5", *map(str,args)], cwd=project, text=True, capture_output=True)
    assert result.returncode == 2 and "hash/size mismatch" in result.stderr


@pytest.mark.skipif(not shutil.which("node"), reason="legacy Node compatibility test")
def test_remote_cache_and_lazy_fetch(project, library_source, reference_source):
    script = project / "source/cache-test.mjs"
    script.write_text('''
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import path from 'node:path';
import {openLibraryCatalog, searchLibrary, openReferenceCatalog} from '../.kicad-scene/packages/authoring/catalog-access.mjs';
const [lib, ref] = process.argv.slice(2);
const calls=[];
globalThis.fetch=async url=>{
  const rel=new URL(url).pathname.split('/').slice(2).join('/');
  const source=new URL(url).pathname.startsWith('/lib/')?lib:ref;
  calls.push(String(url));
  return new Response(await fs.readFile(path.join(source,rel)));
};
const l=await openLibraryCatalog({source:'https://example.invalid/lib/'});
await searchLibrary(l,'Alias',{limit:1});
assert.deepEqual(calls.map(x=>x.split('/').at(-1)),['manifest.json','search.json.br']);
const r=await openReferenceCatalog({source:'https://example.invalid/ref/'});
await r.search('DDR5');
assert.equal(calls.length,4);
await r.patterns('board-a',{kind:'bga_backside_decoupling'});
assert.equal(calls.length,5);
await r.patterns('board-a');
assert.equal(calls.length,5);
globalThis.fetch=()=>{throw Error('unexpected network access')};
await searchLibrary(await openLibraryCatalog({source:'https://example.invalid/lib/'}),'Alias');
await (await openReferenceCatalog({source:'https://example.invalid/ref/'})).search('DDR5');
''')
    result = subprocess.run(["node", str(script), str(library_source), str(reference_source)], cwd=project, text=True, capture_output=True, timeout=30)
    assert result.returncode == 0, result.stderr


def test_python_remote_lazy_cache(library_source,reference_source,tmp_path,monkeypatch):
    from io import BytesIO
    from urllib.parse import urlsplit
    from kicad_scene import catalog
    calls=[]
    class Response(BytesIO):
        def geturl(self): return self.url
    def fetch(url,timeout):
        calls.append(url)
        group,rel=urlsplit(url).path.lstrip('/').split('/',1)
        source=library_source if group=='lib' else reference_source
        result=Response((source/rel).read_bytes());result.url=url
        return result
    monkeypatch.setattr(catalog,'urlopen',fetch)
    cache=tmp_path/'py-cache'
    lib=catalog.Catalog('https://example.invalid/lib/',cache=cache)
    assert lib.search('Alias')['results'][0]['id']=='Packed:Alias'
    assert [u.rsplit('/',1)[-1] for u in calls]==['manifest.json','search.json.br']
    ref=catalog.ReferenceCatalog('https://example.invalid/ref/',cache=cache)
    assert ref.search('DDR5')['results'][0]['id']=='board-a'
    assert len(calls)==4
    assert ref.patterns('board-a')['total']==2
    assert len(calls)==5
    ref.patterns('board-a');assert len(calls)==5
    def unavailable(*a,**kw): raise AssertionError('unexpected network access')
    monkeypatch.setattr(catalog,'urlopen',unavailable)
    assert catalog.Catalog('https://example.invalid/lib/',cache=cache).search('Alias')['total']
    assert catalog.ReferenceCatalog('https://example.invalid/ref/',cache=cache).search('DDR5')['total']
