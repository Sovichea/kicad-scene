from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import em_toolchain


def test_profiles_cover_required_capabilities():
    assert "review" in em_toolchain.PROFILES
    assert "electronics" in em_toolchain.PROFILES
    assert "mechanical" in em_toolchain.PROFILES
    assert "print" in em_toolchain.PROFILES
    assert "circuit" in em_toolchain.PROFILES
    assert "em" in em_toolchain.PROFILES
    assert "structural" in em_toolchain.PROFILES


def test_doctor_is_json_safe():
    report = em_toolchain.doctor(em_toolchain.DEFAULT_ROOT, ["review"])
    assert report["schema"] == "em-toolchain/1"
    assert "profiles" in report and "tools" in report
    json.dumps(report)


def test_skill_manifest_and_install_round_trip(tmp_path):
    destination = tmp_path / "skills"
    manifest = em_toolchain.skill_manifest()
    assert manifest["skill_count"] == 21
    result = em_toolchain.skills_install(destination)
    assert result["status"] == "installed"
    assert (destination / "kicad-optimizer" / "SKILL.md").is_file()
    check = em_toolchain.skills_check(destination)
    assert check["ready"] is True
    assert not check["missing"]
    removed = em_toolchain.skills_uninstall(destination)
    assert removed["status"] == "removed"
    assert not destination.exists() or not (destination / "kicad-layout").exists()
    assert not (destination / "kicad-optimizer").exists()


def test_skill_conflict_is_not_overwritten(tmp_path):
    destination = tmp_path / "skills"
    destination.mkdir()
    (destination / "kicad-layout").mkdir()
    (destination / "kicad-layout" / "SKILL.md").write_text("local\n", encoding="utf-8")
    result = em_toolchain.skills_install(destination)
    assert result["status"] == "conflict"
    assert (destination / "kicad-layout" / "SKILL.md").read_text(encoding="utf-8") == "local\n"


def test_lock_contains_pinned_hashes():
    lock = json.loads(em_toolchain.LOCK_PATH.read_text(encoding="utf-8"))
    assert lock["schema"] == "em-toolchain-lock/1"
    for name in ("ngspice", "slicer", "openems"):
        assert len(lock["tools"][name]["sha256"]) == 64


def test_freerouting_profiles_and_aliases(tmp_path, monkeypatch):
    monkeypatch.setattr(em_toolchain, '_tool_record', lambda tool, root: {'id': tool, 'status': 'missing'})
    for profile in ('routing', 'electronics', 'pcb', 'all'):
        report = em_toolchain.doctor(tmp_path, [profile])
        assert 'error' not in report['profiles'][profile]
        assert sum(a['tool'] == 'freerouting' for a in report['actions']) == 1
    assert 'freerouting' not in em_toolchain.PROFILES['review']


def test_freerouting_cached_install_and_discovery(tmp_path, monkeypatch):
    import hashlib
    from kicad_scene.toolchain_paths import discover_freerouting
    monkeypatch.delenv('KICAD_SCENE_FREEROUTING', raising=False)
    monkeypatch.setenv('KICAD_SCENE_TOOLCHAIN_ROOT', str(tmp_path))
    monkeypatch.setattr(em_toolchain.platform, 'machine', lambda: 'x86_64')
    monkeypatch.setattr(em_toolchain.sys, 'platform', 'linux')
    lock = em_toolchain._load_lock()
    asset = lock['tools']['freerouting']['assets']['linux-x64']
    cached = tmp_path / 'cache' / asset['archive']
    cached.parent.mkdir()
    cached.write_bytes(b'test executable')
    asset['sha256'] = hashlib.sha256(cached.read_bytes()).hexdigest()
    monkeypatch.setattr(em_toolchain, '_load_lock', lambda: lock)
    def no_download(*args):
        raise AssertionError('offline install must not download')
    monkeypatch.setattr(em_toolchain, '_download', no_download)
    result = em_toolchain.install(['routing'], tmp_path, yes=True, offline=True)[0]
    assert result['status'] == 'installed'
    assert Path(result['path']).read_bytes() == cached.read_bytes()
    assert discover_freerouting() == result['path']
    assert em_toolchain.doctor(tmp_path, ['routing'])['tools']['freerouting']['version'] == '2.6.0'
    assert em_toolchain.install(['routing'], tmp_path, yes=True, offline=True)[0]['status'] == 'no-action'
    assert discover_freerouting(str(tmp_path / 'missing')) is None
    manual = tmp_path / 'freerouting' / 'manual'
    manual.mkdir()
    assert em_toolchain.uninstall('freerouting', tmp_path)['status'] == 'removed'
    assert manual.exists() and cached.exists() and not Path(result['path']).exists()


def test_freerouting_rejects_bad_offline_cache(tmp_path, monkeypatch):
    import pytest
    monkeypatch.setattr(em_toolchain.platform, 'machine', lambda: 'x86_64')
    monkeypatch.setattr(em_toolchain.sys, 'platform', 'linux')
    lock = em_toolchain._load_lock()
    cache = tmp_path / 'cache' / lock['tools']['freerouting']['assets']['linux-x64']['archive']
    cache.parent.mkdir()
    cache.write_bytes(b'wrong')
    with pytest.raises(RuntimeError, match='checksum-verified'):
        em_toolchain._install_freerouting(tmp_path, lock, offline=True)
    assert not (tmp_path / 'freerouting').exists()


def test_freerouting_windows_extraction_dispatch(tmp_path, monkeypatch):
    import hashlib
    import subprocess
    monkeypatch.setattr(em_toolchain.platform, 'machine', lambda: 'AMD64')
    monkeypatch.setattr(em_toolchain.sys, 'platform', 'win32')
    lock = em_toolchain._load_lock()
    asset = lock['tools']['freerouting']['assets']['win32-x64']
    cache = tmp_path / 'cache' / asset['archive']
    cache.parent.mkdir()
    cache.write_bytes(b'mocked MSI')
    asset['sha256'] = hashlib.sha256(cache.read_bytes()).hexdigest()
    def extract(command, timeout):
        assert command[:2] == ['msiexec.exe', '/a']
        stage = Path(command[-1].split('=', 1)[1])
        exe = stage / 'freerouting' / 'freerouting.exe'
        exe.parent.mkdir()
        exe.write_bytes(b'mocked exe')
        return subprocess.CompletedProcess(command, 0, '', '')
    monkeypatch.setattr(em_toolchain, '_run', extract)
    result = em_toolchain._install_freerouting(tmp_path, lock, offline=True)
    assert Path(result['path']).name == 'freerouting.exe'
    assert Path(result['path']).is_file()


def test_install_selected_exact_tools_and_independent_failures(tmp_path, monkeypatch):
    def record(tool, root):
        return {'status': 'ready' if tool == 'ngspice' else 'missing', 'path': '/mock/ngspice'}
    calls = []
    def install_tool(tool, root, lock, offline):
        calls.append((tool, offline))
        if tool == 'freerouting':
            raise RuntimeError('cache missing')
        return {'tool': tool, 'status': 'manual'}
    monkeypatch.setattr(em_toolchain, '_tool_record', record)
    monkeypatch.setattr(em_toolchain, '_install_tool', install_tool)
    results = em_toolchain.install_selected(['ngspice', 'freerouting', 'freecad', 'freecad'], tmp_path, offline=True)
    assert [r['status'] for r in results] == ['ready', 'failed', 'manual']
    assert calls == [('freerouting', True), ('freecad', True)]


def test_linux_ngspice_install_prerequisite_and_offline_dispatch(tmp_path, monkeypatch):
    import hashlib
    import pytest
    monkeypatch.setattr(em_toolchain.sys, 'platform', 'linux')
    lock = em_toolchain._load_lock()
    source = lock['tools']['ngspice']['source']
    assert len(source['sha256']) == 64
    monkeypatch.setattr(em_toolchain.shutil, 'which', lambda name: None)
    assert em_toolchain._install_ngspice(tmp_path, lock, offline=True)['status'] == 'manual'
    monkeypatch.setattr(em_toolchain.shutil, 'which', lambda name: '/mock/' + name)
    cached = tmp_path / 'cache' / source['archive']
    cached.parent.mkdir()
    cached.write_bytes(b'mock source')
    with pytest.raises(RuntimeError, match='checksum-verified'):
        em_toolchain._install_ngspice(tmp_path, lock, offline=True)
    source['sha256'] = hashlib.sha256(cached.read_bytes()).hexdigest()
    def build(archive, target):
        assert archive == cached
        exe = target / 'bin/ngspice'
        exe.parent.mkdir(parents=True)
        exe.write_bytes(b'mock ngspice')
        em_toolchain._owned_marker(target, 'ngspice', '47')
    monkeypatch.setattr(em_toolchain, '_ngspice_build', build)
    result = em_toolchain._install_ngspice(tmp_path, lock, offline=True)
    assert result['status'] == 'installed'
    assert Path(result['path']).read_bytes() == b'mock ngspice'
    assert em_toolchain._install_ngspice(tmp_path, lock, offline=True)['status'] == 'already-installed'


def test_setup_inventory_is_read_only_and_isolates_probe_errors(tmp_path, monkeypatch):
    calls = []
    def probe(tool, root):
        calls.append((tool, root))
        if tool == "ccx":
            raise OSError("probe unavailable")
        return {"id": tool, "status": "ready" if tool == "freerouting" else "missing"}
    monkeypatch.setattr(em_toolchain, "_tool_record", probe)
    records = em_toolchain.inspect_selected(["freerouting", "ccx", "gmsh", "freerouting"], tmp_path)
    assert calls == [(tool, tmp_path) for tool in ("freerouting", "ccx", "gmsh")]
    assert records["freerouting"]["status"] == "ready"
    assert records["ccx"]["status"] == "unknown"
    assert records["gmsh"]["status"] == "missing"
    assert not list(tmp_path.iterdir())
