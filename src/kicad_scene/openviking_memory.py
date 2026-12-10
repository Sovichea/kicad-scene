"""Opt-in integration with upstream OpenViking CLI and coding-agent plugins.

No server installation, credentials, or project upload is implicit.
"""
from __future__ import annotations
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from . import workflow_memory as wm


def config(project):
    path = wm.safe(project, '.openviking/config.json')
    state = wm.load(project)
    expected = 'kicad-scene-' + state['project_id']
    if path.exists():
        value = wm.read(path)
        if value.get('version') != 1 or value.get('peer', {}).get('id') != expected:
            raise ValueError('existing OpenViking workspace identity differs; reconcile manually')
        return value
    return {'version':1, 'peer':{'id':expected}, 'recall':{'enabled':False,'peer_scope':'actor','max_items':6},
            'capture':{'enabled':False}, 'labels':{'application':'kicad-scene'}}


def ensure(project):
    path = wm.safe(project, '.openviking/config.json')
    if not path.exists():
        wm.write(path, config(project))


def configure(project, enabled, capture=False):
    if capture and not enabled:
        raise ValueError('capture requires enabled OpenViking integration')
    base = config(project)
    ensure(project)
    path = wm.safe(project, '.openviking/config.local.json')
    local = wm.read(path) if path.exists() else {'version':1}
    if local.get('version') != 1:
        raise ValueError('unsupported local OpenViking configuration')
    if local.get('peer', {}).get('id', base['peer']['id']) != base['peer']['id']:
        raise ValueError('local OpenViking peer differs; reconcile manually')
    local['peer'] = {**local.get('peer',{}), 'id':base['peer']['id']}
    local['recall'] = {**local.get('recall',{}),'enabled':enabled,'peer_scope':'actor','max_items':6}
    local['capture'] = {**local.get('capture',{}),'enabled':capture}
    wm.write(path, local)
    return status(project)


def status(project):
    base = config(project)
    path = wm.safe(project, '.openviking/config.local.json')
    local = wm.read(path) if path.exists() else {}
    if local and local.get('version') != 1:
        raise ValueError('unsupported local OpenViking configuration')
    if local.get('peer',{}).get('id',base['peer']['id']) != base['peer']['id']:
        raise ValueError('local OpenViking peer differs; reconcile manually')
    # Machine-local explicit opt-in only. A checked-out config cannot turn on capture.
    return {'peer':base['peer']['id'], 'recall':local.get('recall',{}).get('enabled') is True,
            'capture':local.get('capture',{}).get('enabled') is True and local.get('recall',{}).get('enabled') is True,
            'cli':shutil.which('ov'), 'plugin':'not_probed','server':'not_probed',
            'scope':'actor','max_items':6}


def launch_environment(project, env):
    """Override inherited auto-capture settings for the managed launcher only."""
    s = status(project)
    env.update({'OPENVIKING_PEER_ID':s['peer'], 'OPENVIKING_RECALL_PEER_SCOPE':'actor',
                'OPENVIKING_RECALL_LIMIT':'6', 'OPENVIKING_AUTO_RECALL':str(s['recall']).lower(),
                'OPENVIKING_AUTO_CAPTURE':str(s['capture']).lower()})
    return s


def sync_public(project):
    """Explicitly upload only managed, verified framework guide Markdown."""
    if not status(project)['recall']:
        raise ValueError('enable OpenViking first; sync uploads framework documentation to your configured server')
    ov = shutil.which('ov')
    if not ov:
        raise ValueError('OpenViking CLI (ov) not installed; see docs/AGENT-MEMORY.md')
    kit = wm.safe(project, '.kicad-scene')
    manifest = wm.read(kit/'context.json')
    identity = wm.framework_id(project)
    # Versioned private user resources; never index project docs, raw chats or source.
    uri = f'viking://~/resources/kicad-scene/{identity}'
    with tempfile.TemporaryDirectory(prefix='kicad-scene-knowledge-') as tmp:
        export = Path(tmp)/'framework'
        export.mkdir()
        for name, expected in manifest['files'].items():
            if not (name.endswith('.md') and (name.startswith('skills/') or name.startswith('docs/') or name in ('START-HERE.md','AUTHORING.md','CATALOGS.md','OPERATING-MANUAL.md'))):
                continue
            p = wm.safe(project, '.kicad-scene/'+name)
            if not p.is_file() or wm.digest(p)!=expected:
                raise ValueError(f'modified framework resource: {name}; refresh the kit first')
            target = export/name
            target.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(p,target)
        result = subprocess.run([ov,'add-resource',str(export),'--to',uri,'--wait'],cwd=project,
                                check=False,timeout=300)
        if result.returncode:
            raise ValueError('OpenViking resource import failed; consult ov output')
    return {'uri':uri,'framework':identity,'status':'import_command_succeeded'}
