"""Native schematic review and reproduction evidence; never overwrite design files."""
from pathlib import Path
import json
import subprocess

from . import schematic_audit as audit
from .native import discover
from .render import require_svg

RENDER='kicad-scene-native-schematic-render/1'
REPRO='kicad-scene-schematic-reproduction/1'


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def write(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')


def snapshot(input_path):
    root, config, _, scopes=audit.native(input_path)
    return root, {
        'root':root.name,
        'sources':{p.relative_to(root.parent).as_posix():audit.hash_file(p)
                   for p in sorted({p for p,_ in scopes.values()})},
        'config_sha256':audit.hash_file(config) if config!=root else None,
        'sheet_count':len(scopes),
    }


def render(input_path, destination, explicit_cli=None):
    root, before=snapshot(input_path)
    cli=discover(explicit_cli)
    if cli is None:
        raise ValueError('native schematic review requires KiCad 10 CLI; authoring SVG is not a substitute')
    try:
        version=subprocess.run([str(cli),'version'],check=True,capture_output=True,text=True).stdout.strip()
        if not version.startswith('10.'):
            raise ValueError('native schematic review requires KiCad 10')
        destination=Path(destination).resolve()
        destination.mkdir(parents=True,exist_ok=False)
        subprocess.run([str(cli),'sch','export','svg','--output',str(destination)+'/',str(root)],
                       check=True,capture_output=True,text=True)
        plots=sorted(destination.glob('*.svg'))
        if len(plots)!=before['sheet_count']:
            raise ValueError('native plot inventory does not cover every sheet instance')
        for p in plots: require_svg(p)
        if snapshot(input_path)[1]!=before:
            raise ValueError('native project changed during plotting; discard candidate plots')
        hashes={p.name:audit.hash_file(p) for p in plots}
        manifest={'schema':RENDER,'kicad_version':version,**before,'plots':hashes}
        write(destination/'manifest.json',manifest)
        write(destination/'review.json',{'manifest_sha256':audit.hash_file(destination/'manifest.json'),
              'sheets':{p:{'sha256':h,'observations':''} for p,h in hashes.items()}})
        return manifest
    except subprocess.CalledProcessError as e:
        raise ValueError('native KiCad plotting failed: '+(e.stderr or str(e))) from e
    except RuntimeError as e:
        raise ValueError(str(e)) from e


def verify_render(input_path, destination):
    destination=Path(destination)
    m=read(destination/'manifest.json')
    review=read(destination/'review.json')
    _, current=snapshot(input_path)
    if m.get('schema')!=RENDER or not str(m.get('kicad_version','')).startswith('10.') or any(m.get(k)!=v for k,v in current.items()):
        raise ValueError('native schematic render is stale or invalid; replot the finalized KiCad sheets')
    plots=m.get('plots',{})
    if not isinstance(plots,dict) or len(plots)!=current['sheet_count'] or set(plots)!={p.name for p in destination.glob('*.svg')}:
        raise ValueError('incomplete native schematic plot inventory')
    if review.get('manifest_sha256')!=audit.hash_file(destination/'manifest.json') or set(review.get('sheets',{}))!=set(plots):
        raise ValueError('native schematic review is stale or incomplete')
    for name, h in plots.items():
        if Path(name).name!=name or not name.endswith('.svg'):
            raise ValueError('invalid plot path')
        p=destination/name
        if p.is_symlink() or audit.hash_file(p)!=h:
            raise ValueError('native schematic plot changed')
        try: require_svg(p)
        except RuntimeError as e: raise ValueError(str(e)) from e
        r=review['sheets'][name]
        if r.get('sha256')!=h or not audit.nonempty(r.get('observations')):
            raise ValueError('record actual visual inspection observations for every final native plot')
    return [destination/'manifest.json',destination/'review.json',*[destination/n for n in sorted(plots)]]


def relative(project, path):
    path=Path(path).resolve()
    if not path.is_relative_to(project.resolve()):
        raise ValueError('reproduction paths must be inside the project')
    return path.relative_to(project.resolve()).as_posix()


def reproduction(project, input_path, reproduced, sources):
    final_root, final=snapshot(input_path)
    replay_root, replay=snapshot(reproduced)
    if final['root']!=replay['root'] or final['sources']!=replay['sources'] or final['sheet_count']!=replay['sheet_count']:
        raise ValueError('compose reproduction differs from finalized native schematic; reconcile and regenerate in a separate directory')
    if final_root.parent==replay_root.parent:
        raise ValueError('reproduce into a separate directory, not the authoritative native project')
    if not sources:
        raise ValueError('record the compose source and any replay/correction inputs')
    inputs={}
    for path in sources:
        name=relative(project,path)
        if name.split('/')[0] in ('outputs','build','.git','.kicad-scene','dist') or not Path(path).is_file():
            raise ValueError('compose inputs must be persistent project files')
        inputs[name]=audit.hash_file(Path(path))
    return {'schema':REPRO,'root':final['root'],'sources':final['sources'],'sheet_count':final['sheet_count'],
            'reproduced':relative(project,reproduced),'compose_inputs':inputs}


def verify_reproduction(project, input_path, report):
    from .workflow_memory import safe
    if report.get('schema')!=REPRO or not isinstance(report.get('compose_inputs'),dict):
        raise ValueError('missing valid compose reproduction record')
    replay=safe(project,report['reproduced'])
    paths=[safe(project,n) for n in report['compose_inputs']]
    if reproduction(project,input_path,replay,paths)!=report:
        raise ValueError('compose reproduction or its inputs are stale')
    return paths


def cli(args):
    try:
        return _cli(args)
    except OSError as e:
        raise ValueError(str(e)) from e


def _cli(args):
    if args.command=='schematic-render':
        print(json.dumps(render(args.input,args.output,args.kicad_cli),indent=2))
    else:
        output=Path(args.output).resolve()
        if output.name!='schematic-reproduction.json' or output.parent.name!='docs':
            raise ValueError('use -o PROJECT/docs/schematic-reproduction.json')
        data=reproduction(output.parent.parent,args.input,args.reproduced,args.compose_source)
        output.parent.mkdir(parents=True,exist_ok=True)
        write(output,data)
        print('Compose reproduction matches finalized native schematic.')
    return 0


def add_parsers(sub):
    p=sub.add_parser('schematic-render',help='plot every native schematic sheet using KiCad 10 and bind plots to source hashes')
    p.add_argument('input');p.add_argument('-o','--output',required=True);p.add_argument('--kicad-cli')
    p.set_defaults(func=cli)
    p=sub.add_parser('schematic-reproduction',help='verify independent compose regeneration matches finalized native sheets')
    p.add_argument('input');p.add_argument('reproduced');p.add_argument('--compose-source',action='append',required=True)
    p.add_argument('-o','--output',required=True);p.set_defaults(func=cli)
