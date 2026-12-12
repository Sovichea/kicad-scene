"""Experimental, pinned native CAD worker and isolated candidate transactions.

No MCP or Node dependency. This module is deliberately not a sandbox and does
not replace independent native validation. A candidate is never promoted over
its input. Only explicitly supported worker operations are accepted.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
from pathlib import Path
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
from dataclasses import dataclass

UPSTREAM = 'efb5ad6bfc19a165d156dc3615525d3f474d4acd'
SCHEMA = 'kicad-scene-native-candidate/1'


class BackendError(RuntimeError):
    """Failed or uncertain operation. Never retry a mutation automatically."""


def _json(path, value):
    Path(path).write_text(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + '\n', encoding='utf-8')


def _remaining(deadline):
    seconds = deadline - time.monotonic()
    if seconds <= 0:
        raise BackendError('worker timed out; candidate state is uncertain; no replay')
    return seconds


def run_worker(python, entry, commands, directory, *, timeout=120):
    """Run correlated requests sequentially, stopping at the first failure.

    Unlike batching all requests into stdin, no subsequent mutation can be
    queued after a failed or uncertain reply. Preserve logs on every outcome.
    This low-level transport accepts trusted commands; use NativeCandidate
    for path-scoped execution against a disposable project copy.
    """
    if not math.isfinite(timeout) or timeout <= 0:
        raise ValueError('positive finite timeout required')
    directory = Path(directory).resolve()
    directory.mkdir(parents=True, exist_ok=False)
    home = directory / 'home'
    home.mkdir()
    requests = [dict(c, requestId=f'poc-{i:04}') for i, c in enumerate(commands)]
    _json(directory / 'requests.json', requests)
    env = {k: os.environ[k] for k in ('PATH', 'LANG', 'LC_ALL', 'LD_LIBRARY_PATH',
           'KICAD_PYTHONPATH', 'KICAD10_SYMBOL_DIR', 'KICAD10_FOOTPRINT_DIR',
           'KICAD10_TEMPLATE_DIR', 'KICAD_SYMBOL_DIR', 'KICAD_FOOTPRINT_DIR') if k in os.environ}
    env.update(HOME=str(home), XDG_CONFIG_HOME=str(home / 'config'),
               XDG_CACHE_HOME=str(home / 'cache'), KICAD_BACKEND='swig', PYTHONUNBUFFERED='1')
    start = time.monotonic()
    deadline = start + timeout
    report = dict(responses=[], failed=[], sent=0, status='not_run')
    process = None
    messages = queue.Queue()
    eof = object()
    # Keep stderr out of the protocol channel and avoid pipe-buffer deadlock.
    with (directory/'stderr.log').open('w',encoding='utf-8') as err, (directory/'stdout.jsonl').open('w',encoding='utf-8') as out:
        try:
            process = subprocess.Popen([str(python), str(Path(entry).resolve())], cwd=directory, env=env,
                                       stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=err,
                                       text=True, encoding='utf-8', bufsize=1)

            def reader():
                try:
                    for line in process.stdout:
                        messages.put(line)
                except Exception as exc:
                    messages.put(exc)
                finally:
                    messages.put(eof)

            thread = threading.Thread(target=reader, daemon=True)
            thread.start()

            def read_message():
                try:
                    line = messages.get(timeout=_remaining(deadline))
                except queue.Empty as exc:
                    raise BackendError('worker timed out; candidate state is uncertain; no replay') from exc
                if isinstance(line, Exception):
                    raise BackendError('worker output could not be read; no replay') from line
                if line is eof:
                    return eof
                out.write(line)
                out.flush()
                try:
                    return json.loads(line)
                except json.JSONDecodeError as exc:
                    raise BackendError(f'non-JSON worker output: {line[:160]}') from exc

            ready = read_message()
            if ready is eof:
                raise BackendError('worker did not announce readiness; ready=False; see logs')
            if ready != {'type': 'ready'}:
                raise BackendError(f'worker did not announce readiness: {str(ready)[:1000]}; see logs')
            for request in requests:
                _remaining(deadline)
                # Commands in this interface are small control records. The
                # trusted worker reads stdin; large library data belongs in files.
                payload = json.dumps(request, allow_nan=False) + '\n'
                if len(payload.encode()) > 1024 * 1024:
                    raise BackendError('command exceeds 1 MiB; split into explicit batches')
                # A stalled worker can stop draining its pipe. Bound writing
                # as well as reading by the same transaction deadline.
                written = queue.Queue()
                def send():
                    try:
                        process.stdin.write(payload)
                        process.stdin.flush()
                        written.put(True)
                    except Exception as exc:
                        written.put(exc)
                writer = threading.Thread(target=send, daemon=True)
                writer.start()
                try:
                    result = written.get(timeout=_remaining(deadline))
                except queue.Empty as exc:
                    raise BackendError('worker timed out writing; candidate state is uncertain; no replay') from exc
                if isinstance(result, Exception):
                    raise BackendError('worker input closed; candidate state is uncertain; no replay') from result
                report['sent'] += 1
                response = read_message()
                if response is eof:
                    raise BackendError(f'worker closed output; responses={len(report["responses"])}/{len(requests)}; see logs')
                key = response.get('_requestId') if isinstance(response, dict) else None
                if key != request['requestId']:
                    raise BackendError(f'unexpected or duplicate response ID: {key!r}')
                report['responses'].append(response)
                if response.get('success') is not True or response.get('failed') or response.get('errors'):
                    report['failed'].append(dict(request=request, response=response))
                    break
            process.stdin.close()
            if read_message() is not eof:
                raise BackendError('unexpected or duplicate response after final command')
            try:
                code = process.wait(timeout=_remaining(deadline))
            except subprocess.TimeoutExpired as exc:
                raise BackendError('worker timed out; candidate state is uncertain; no replay') from exc
            if code:
                raise BackendError(f'worker exit={code}; see logs')
            report['status'] = 'failed' if report['failed'] else 'executed'
        except Exception as exc:
            report['status'] = 'uncertain'
            report['error'] = str(exc)
            raise
        finally:
            if process is not None:
                if process.poll() is None:
                    process.kill()
                process.wait()
                if process.stdin and not process.stdin.closed:
                    process.stdin.close()
                if process.stdout:
                    process.stdout.close()
            report['seconds'] = round(time.monotonic()-start,3)
            _json(directory/'worker-report.json', report)
    return report


def manifest(directory):
    """Hash all regular files in a deliberately narrow project-source tree."""
    root = Path(directory)
    if root.is_symlink() or not root.is_dir():
        raise BackendError('source must be a real directory')
    result = {}
    for path in sorted(root.rglob('*')):
        rel = path.relative_to(root)
        if path.is_symlink() or '.git' in rel.parts:
            raise BackendError(f'symlink or repository metadata is outside candidate contract: {rel}')
        if path.is_dir():
            continue
        if not path.is_file():
            raise BackendError(f'unsupported source entry: {rel}')
        with path.open('rb') as f:
            digest = hashlib.sha256()
            for block in iter(lambda: f.read(1024*1024), b''):
                digest.update(block)
        result[rel.as_posix()] = digest.hexdigest()
    return result


# Exact, deliberately narrow commands qualified or under qualification. No
# arbitrary tool dispatch, project publication, shell execution or autorouting.
_FIELDS = {
    'create_schematic': {'name','path','paper','portrait','metadata'},
    'batch_add_components': {'schematicPath','components','auto_position_fields'},
    'batch_set_schematic_property_positions': {'schematicPath','updates'},
    'add_schematic_wire': {'schematicPath','waypoints','snapToPins'},
    'add_schematic_hierarchical_label': {'schematicPath','text','position','shape','orientation'},
    'add_schematic_net_label': {'schematicPath','netName','position','labelType','orientation'},
    'add_no_connect': {'schematicPath','position'},
    'add_hierarchical_sheet': {'schematicPath','subsheetPath','sheetName','position','size'},
    'add_sheet_pin': {'schematicPath','sheetName','pinName','pinType','position','orientation'},
    'move_schematic_component': {'schematicPath','reference','position','unit','preserveWires','straightenWires'},
    'open_board': {'boardPath'},
    'move_component': {'reference','position','rotation','layer'},
    'save_board': {'boardPath'},
}
_PATHS = {'path','schematicPath','subsheetPath','boardPath'}


def scoped_commands(commands, candidate):
    """Translate caller-relative paths into the private candidate directory."""
    root = Path(candidate).resolve()
    output = []
    for c in commands:
        name, params = c.get('command'), c.get('params', {})
        if set(c) != {'command','params'} or name not in _FIELDS or not isinstance(params,dict) or set(params)-_FIELDS[name]:
            raise BackendError(f'unsupported command or parameters: {name}')
        params = json.loads(json.dumps(params,allow_nan=False))
        required = ({'path','name'} if name=='create_schematic' else
                    {'boardPath'} if name in ('open_board','save_board') else
                    {'schematicPath'} if name not in ('move_component',) else set())
        if name=='add_hierarchical_sheet': required.add('subsheetPath')
        if required-set(params):
            raise BackendError(f'missing explicit candidate paths: {name}')
        if name=='create_schematic' and not re.fullmatch(r'[A-Za-z0-9_-]+',params['name']):
            raise BackendError('invalid schematic filename')
        if name=='add_schematic_wire' and params.get('snapToPins') is not False:
            raise BackendError('explicit reviewed wire geometry requires snapToPins=false')
        if name=='batch_add_components' and params.get('auto_position_fields') is not False:
            raise BackendError('reviewed component placement requires auto_position_fields=false')
        for key in _PATHS & params.keys():
            raw = params[key]
            if not isinstance(raw,str) or '\\' in raw or ':' in raw:
                raise BackendError(f'invalid relative path: {key}')
            path = Path(raw)
            if path.is_absolute() or '..' in path.parts or '.git' in path.parts:
                raise BackendError(f'path escapes candidate: {raw}')
            resolved = (root/path).resolve()
            if not resolved.is_relative_to(root):
                raise BackendError(f'path escapes candidate: {raw}')
            if key in ('schematicPath','subsheetPath') and resolved.suffix!='.kicad_sch':
                raise BackendError(f'expected schematic file: {raw}')
            if key=='boardPath' and resolved.suffix!='.kicad_pcb':
                raise BackendError(f'expected board file: {raw}')
            params[key] = str(resolved)
        output.append(dict(command=name,params=params))
    return output


def discover(upstream=None, python=None, *, probe=False):
    """Offline discovery; explicit probe checks interpreter and pinned checkout.

    No installation, network access, CAD GUI, or worker mutation. A successful
    import is availability evidence, not production operation qualification.
    """
    upstream = upstream or os.environ.get("KICAD_SCENE_HEADLESS_UPSTREAM")
    python = python or os.environ.get("KICAD_SCENE_HEADLESS_PYTHON") or sys.executable
    executable = shutil.which(str(python))
    result = {"status":"not_configured" if not upstream else "unavailable",
              "upstream":str(Path(upstream).expanduser().resolve()) if upstream else None,
              "revision":UPSTREAM,"python":executable,"execution":"not_tested",
              "backend":"swig","scope":"qualified subset only; independent readback required"}
    if not upstream:
        return result
    if not executable or not Path(result["upstream"],"python/kicad_interface.py").is_file():
        result["reason"]="missing configured interpreter or worker entry"
        return result
    result["status"]="discoverable"
    if not probe:
        return result
    try:
        backend = HeadlessBackend(Path(result["upstream"]), executable)
        backend.entry()
        env = {k: os.environ[k] for k in ("PATH","LANG","LC_ALL","LD_LIBRARY_PATH","KICAD_PYTHONPATH") if k in os.environ}
        env.update(KICAD_BACKEND="swig",PYTHONUNBUFFERED="1")
        with __import__("tempfile").TemporaryDirectory() as tmp:
            env.update(HOME=tmp,XDG_CONFIG_HOME=tmp,XDG_CACHE_HOME=tmp)
            command = [executable,"-c","import json, pcbnew; print(json.dumps({'pcbnew':str(pcbnew.Version())}))"]
            checked = subprocess.run(command, cwd=tmp, env=env, capture_output=True, text=True, timeout=20, check=True)
        version = json.loads(checked.stdout)["pcbnew"]
        if not re.search(r"(?:^|[^0-9])10\\.", version):
            raise BackendError("headless experiment requires KiCad 10 Python bindings")
        result.update(status="ready",execution="binding_import_verified",pcbnew_version=version)
    except (BackendError, OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        result.update(status="unavailable",reason=str(error),execution="probe_failed")
    return result


def configured_backend(*, probe=True):
    result = discover(probe=probe)
    if result["status"] != ("ready" if probe else "discoverable"):
        raise BackendError(result.get("reason") or "configure KICAD_SCENE_HEADLESS_UPSTREAM and KICAD_SCENE_HEADLESS_PYTHON")
    return HeadlessBackend(Path(result["upstream"]), result["python"])


@dataclass(frozen=True)
class HeadlessBackend:
    upstream: Path
    python: str = sys.executable
    revision: str = UPSTREAM

    def entry(self):
        root=Path(self.upstream).resolve()
        top=subprocess.check_output(['git','-C',str(root),'rev-parse','--show-toplevel'],text=True,timeout=15).strip()
        if Path(top).resolve()!=root:
            raise BackendError('expected upstream checkout root')
        actual=subprocess.check_output(['git','-C',str(root),'rev-parse','HEAD'],text=True,timeout=15).strip()
        if actual!=self.revision or self.revision!=UPSTREAM:
            raise BackendError(f'unsupported upstream revision: {actual}')
        if subprocess.check_output(['git','-C',str(root),'status','--porcelain','--untracked-files=normal'],text=True,timeout=15).strip():
            raise BackendError('upstream checkout must be clean')
        entry=root/'python/kicad_interface.py'
        if entry.is_symlink() or not entry.is_file(): raise BackendError('missing pinned worker entry point')
        return entry

    def execute(self, source, output, commands, *, expected_baseline, verify, timeout=120):
        """Execute once in a new candidate directory; require independent readback.

        ``verify(candidate, evidence)`` returns a JSON-serializable dict with
        ``qualified: True`` only after the required checks. It may write reports
        under evidence, not candidate. A false/exceptional result is retained
        for diagnosis, never promoted. The source directory is not modified.
        Caller owns any later publication/approval.
        """
        source=Path(source).absolute()
        output=Path(output).absolute()
        if source.is_symlink() or output.is_symlink():
            raise BackendError('source and output must not be symlinks')
        source,output=source.resolve(),output.resolve()
        if source==output or source.is_relative_to(output) or output.is_relative_to(source):
            raise BackendError('candidate output must be separate from source')
        before=manifest(source)
        if before!=expected_baseline:
            raise BackendError('stale source baseline; refusing mutation')
        entry=self.entry()
        output.mkdir(parents=True,exist_ok=False)
        candidate=output/'candidate'; evidence=output/'evidence'; evidence.mkdir()
        report=dict(schema=SCHEMA,upstream=self.revision,baseline=before,status='preparing',qualified=False)
        try:
            shutil.copytree(source,candidate,symlinks=True)
            if manifest(candidate)!=before or manifest(source)!=before:
                raise BackendError('source changed while preparing candidate')
            scoped=scoped_commands(commands,candidate)
            if not scoped: raise BackendError('empty candidate transaction')
            report['worker']=run_worker(shutil.which(self.python) or self.python,entry,scoped,evidence/'worker',timeout=timeout)
            if report['worker']['failed']:
                report['status']='execution_failed'
            else:
                after=manifest(candidate)
                checked=verify(candidate,evidence)
                if manifest(candidate)!=after:
                    raise BackendError('verification modified candidate source')
                json.dumps(checked, allow_nan=False)
                report['verification']=checked
                report['candidate']=after
                report['qualified']=isinstance(checked,dict) and checked.get('qualified') is True
                report['status']='qualified' if report['qualified'] else 'verification_failed'
            if manifest(source)!=before:
                raise BackendError('source changed during transaction; candidate not qualified')
        except Exception as exc:
            report.update(status='uncertain',qualified=False,error=f'{type(exc).__name__}: {exc}')
        finally:
            _json(output/'transaction.json',report)
        return report
