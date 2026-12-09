#!/usr/bin/env python3
"""Experimental offline Specctra exchange and benchmark; not a production router."""
import argparse
import collections
import hashlib
import json
import math
import re
import shlex
import shutil
import subprocess
import sys
import time
from pathlib import Path

# Native worker can be run by a different interpreter, e.g. KiCad's Python.
if len(sys.argv) > 1 and sys.argv[1] == '_native':
    import pcbnew as p
    mode, board, target = sys.argv[2:5]
    b = p.LoadBoard(board)
    if mode == 'export':
        ok = p.ExportSpecctraDSN(b, target)
    elif mode == 'import':
        ok = p.ImportSpecctraSES(b, target)
        if ok:
            ok = p.SaveBoard(board, b)
    else:
        raise ValueError(mode)
    print('KiCad', p.Version(), mode, ok, flush=True)
    sys.exit(0 if ok else 1)

from kicad_scene.sexpr import parse, parse_file, child, child_all, tag, value, values

ROUTE = {'segment', 'arc', 'via'}
FILLS = {'filled_polygon', 'fill_segments'}


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def write(p, obj):
    p.write_text(json.dumps(obj, indent=2, sort_keys=True) + '\n', encoding='utf-8')


def spans(text):
    """Immediate child form spans, preserving every byte of untouched KiCad text."""
    depth = 0
    start = None
    for m in re.finditer(r'"(?:\\.|[^"\\])*"|[()]', text):
        if m[0] == '(':
            if depth == 1:
                start = m.start()
            depth += 1
        elif m[0] == ')':
            depth -= 1
            if depth == 1:
                yield start, m.end()
            if depth < 0:
                raise ValueError('unbalanced form')
    if depth:
        raise ValueError('unbalanced form')


def edit(text, fn):
    parts = []
    pos = 0
    for a, b in spans(text):
        parts.extend((text[pos:a], fn(text[a:b])))
        pos = b
    return ''.join(parts) + text[pos:]


def head(text):
    return re.match(r'\(\s*([^\s()]+)', text)[1]


def strip_routes(text):
    def one(s):
        if head(s) in ROUTE:
            return ''
        if head(s) == 'zone':
            return edit(s, lambda x: '' if head(x) in FILLS else x)
        return s
    return edit(text, one)


def exchange_board(text):
    removed = []
    def one(s):
        if head(s) != 'zone':
            return s
        z = parse(s)
        k = child(z, 'keepout')
        if (k and {tag(x): x[1:] for x in k[1:]} ==
                {x: ['allowed'] for x in ('tracks', 'vias', 'pads', 'copperpour', 'footprints')}
                and value(child(z, 'placement'), 'enabled') == 'no' and not child(z, 'net')):
            removed.append({'name': value(z, 'name'), 'uuid': value(z, 'uuid')})
            return ''
        return s
    return edit(text, one), removed


def invariant(board):
    """Independent structural check: all non-routing native objects, except fill cache."""
    result = []
    for n in board[1:]:
        if tag(n) in ROUTE | {'generator', 'generator_version', 'version'}:
            continue
        if tag(n) == 'zone':
            n = [x for x in n if tag(x) not in FILLS]
        result.append(json.dumps(n, ensure_ascii=False, separators=(',', ':')))
    return collections.Counter(result)


def immutable_diff(a, b):
    a, b = invariant(a), invariant(b)
    return {'removed': dict(collections.Counter(json.loads(x)[0] for x in (a-b).elements())),
            'added': dict(collections.Counter(json.loads(x)[0] for x in (b-a).elements()))}


def metrics(b):
    lengths = collections.defaultdict(float)
    layers = collections.Counter()
    widths = collections.Counter()
    vias = collections.Counter()
    segments = arcs = 0
    for n in b[1:]:
        k = tag(n)
        if k == 'via':
            vias[(value(n,'size'),value(n,'drill'),tuple(values(n,'layers')), 'micro' if 'micro' in n else 'blind' if 'blind' in n else 'through')] += 1
        elif k in {'segment', 'arc'}:
            layers[value(n,'layer')] += 1
            widths[value(n,'width')] += 1
            if k == 'segment':
                segments += 1
                lengths[value(n,'net')] += math.dist(list(map(float,values(n,'start'))), list(map(float,values(n,'end'))))
            else:
                arcs += 1
    return {'segments':segments,'arcs':arcs,'straight_track_length_mm':round(sum(lengths.values()),6),
            'via_count':sum(vias.values()),'via_geometries':[{'diameter_mm':d,'drill_mm':h,'layers':ls,'type':t,'count':c} for (d,h,ls,t),c in sorted(vias.items())],
            'segments_and_arcs_by_layer':dict(layers),'width_counts':dict(widths),
            'straight_length_by_net_mm':{k:round(v,6) for k,v in lengths.items()}}


def call(cmd, log, timeout):
    start = time.monotonic()
    with log.open('w') as f:
        subprocess.run(cmd, stdout=f, stderr=subprocess.STDOUT, timeout=timeout, check=True)
    return round(time.monotonic()-start,3)


def native(args, mode, board, target, log):
    return call(shlex.split(args.native_python)+[str(Path(__file__).resolve()),'_native',mode,str(board),str(target)], log, args.timeout)


def copy_native(src, dest):
    """Flat project only; don't copy prior board derivatives, logs, or vendor archives."""
    dest.mkdir(parents=True)
    for p in src.parent.iterdir():
        if p.is_file() and (p.suffix == '.kicad_sch' or p.name in {'fp-lib-table','sym-lib-table'} or p == src or p.name in {src.stem+'.kicad_pro',src.stem+'.kicad_dru'}):
            shutil.copy2(p,dest/p.name)
    for name in ('libraries','symbol-cache'):
        if (src.parent/name).is_dir():
            shutil.copytree(src.parent/name,dest/name)
    return dest/src.name


def dsn_audit(p):
    # Native DSN contains the unescaped grammar declaration (string_quote ").
    d = parse(p.read_text().replace('(string_quote ")', '(string_quote "\\\"")'))
    st = child(d,'structure')
    return {'layers':[x[1] for x in child_all(st,'layer')],
            'planes':[(x[1],x[2][1]) for x in child_all(st,'plane')],
            'keepouts':len(child_all(st,'keepout')),'via_names':values(st,'via'),
            'structure_rule':child(st,'rule'),
            'class_rules':[child(x,'rule') for x in child_all(child(d,'network'),'class')],
            'placements':sum(len(child_all(x,'place')) for x in child_all(child(d,'placement'),'component')),
            'net_count':len(child_all(child(d,'network'),'net'))}


def prepare(a):
    src = a.board.resolve(); out = a.output.resolve()
    out.mkdir(parents=True)  # no overwrite
    baseline = copy_native(src,out/'baseline')
    pro = baseline.with_suffix('.kicad_pro')
    cfg = json.loads(pro.read_text())
    rules = cfg['board']['design_settings']['rules']
    classes = cfg['net_settings']['classes']
    if len(classes)!=1 or cfg['net_settings'].get('netclass_patterns') or cfg['net_settings'].get('netclass_assignments'):
        raise ValueError('PoC supports a single default net class only')
    if a.width < rules['min_track_width']:
        raise ValueError('requested width below native minimum')
    original = parse_file(src)
    text = strip_routes(src.read_text())
    baseline.write_text(text)
    exchange = copy_native(baseline,out/'exchange')
    text, removed = exchange_board(text)
    exchange.write_text(text)
    cfg['net_settings']['classes'][0]['track_width'] = a.width
    write(exchange.with_suffix('.kicad_pro'),cfg)
    dsn = out/'input.dsn'
    seconds = native(a,'export',exchange,dsn,out/'export.log')
    audit = dsn_audit(dsn)
    if audit['placements'] != len(child_all(original,'footprint')):
        raise ValueError('DSN placement count differs')
    for rule in [audit['structure_rule'], *audit['class_rules']]:
        if not math.isclose(float(value(rule,'width'))/1000,a.width,abs_tol=1e-6):
            raise ValueError('DSN nominal width mismatch')
        if not math.isclose(float(value(rule,'clearance'))/1000,classes[0]['clearance'],abs_tol=1e-6):
            raise ValueError('DSN nominal clearance mismatch')
    report = {'source_sha256':sha(src),'source_rules_sha256':sha(pro), 'dsn_sha256':sha(dsn),
              'board':src.name,'nominal_width_mm':a.width,'native_rules':rules,
              'native_class':json.loads(pro.read_text())['net_settings']['classes'][0],
              'removed_nonrestrictive_exchange_rule_areas':removed,'dsn':audit,
              'export_seconds':seconds,'reference_metrics':metrics(original),
              'original_to_baseline_nonrouting_diff':immutable_diff(original,parse_file(baseline)),
              'note':'DSN is not rule-equivalent to KiCad. Plane/keepout/width/layer review and native verification required.'}
    write(out/'prepare.json',report)
    print(json.dumps({k:v for k,v in report.items() if k!='reference_metrics'},indent=2))


def evaluate(a, ses, out, prep):
    board = copy_native(prep/'baseline'/json.loads((prep/'prepare.json').read_text())['board'],out/'native')
    before = parse_file(board)
    sec = native(a,'import',board,ses,out/'import.log')
    cmd = shlex.split(a.kicad_cli)+['pcb','drc','--format','json','--severity-all','--refill-zones','--save-board','-o',str(out/'drc.json')]
    if board.with_suffix('.kicad_sch').is_file():
        cmd += ['--schematic-parity']
    call(cmd+[str(board)],out/'drc.log',a.timeout)
    after = parse_file(board)
    diff = immutable_diff(before,after)
    drc = json.loads((out/'drc.json').read_text())
    m = metrics(after)
    disallowed = sorted(set(m['segments_and_arcs_by_layer'])-set(a.signal_layers.split(',')))
    # Require conventional via dimensions exactly as exported in native default class.
    c = json.loads((prep/'prepare.json').read_text())['native_class']
    bad_vias = [x for x in m['via_geometries'] if x['type']!='through' or
                not math.isclose(float(x['diameter_mm']),c['via_diameter'],abs_tol=1e-6) or
                not math.isclose(float(x['drill_mm']),c['via_drill'],abs_tol=1e-6) or
                set(x['layers'])!={'F.Cu','B.Cu'}]
    hashes_ok = all(sha(f)==sha(board.parent/f.name) for f in (prep/'baseline').iterdir() if f.is_file() and f.suffix in {'.kicad_pro','.kicad_dru','.kicad_sch'})
    counts = {k:len(drc[k]) for k in ('violations','unconnected_items','schematic_parity') if k in drc}
    report = {'status':'evaluated','session_sha256':sha(ses),'result_board_sha256':sha(board),
              'native_counts':counts,'ignored_native_checks':drc.get('ignored_checks',[]),'immutable_geometry_diff':diff,'native_project_files_unchanged':hashes_ok,
              'disallowed_track_layers':disallowed,'nonconforming_vias':bad_vias,'metrics':m,'import_seconds':sec,
              'connectivity_gate':(all(k in counts and counts[k]==0 for k in ('violations','unconnected_items')) and counts.get('schematic_parity',0)==0 and not any(diff.values()) and hashes_ok and not disallowed and not bad_vias),
              'qualification':'Not SI/PI, timing, electrical, fabrication or visual quality acceptance.'}
    write(out/'result.json',report)
    print(json.dumps({k:v for k,v in report.items() if k!='metrics'},indent=2))
    return report


def run(a):
    prep = a.prepared.resolve(); out = a.output.resolve()
    out.mkdir(parents=True)
    dsn = out/'input.dsn'; shutil.copy2(prep/'input.dsn',dsn)
    assert sha(dsn)==json.loads((prep/'prepare.json').read_text())['dsn_sha256']
    ses = out/'output.ses'
    cmd = [x.replace('{dsn}',str(dsn)).replace('{ses}',str(ses)) for x in shlex.split(a.router_command)]
    if not any(str(dsn) in x for x in cmd) or not any(str(ses) in x for x in cmd):
        raise ValueError('router command must include {dsn} and {ses}')
    write(out/'command.json',{'argv':cmd,'input_sha256':sha(dsn),'timeout_seconds':a.timeout})
    try:
        seconds = call(cmd,out/'router.log',a.timeout)
    except (OSError,subprocess.TimeoutExpired,subprocess.CalledProcessError) as exc:
        write(out/'failure.json',{'status':'router_failed','error':str(exc),'partial_session_exists':ses.is_file()})
        raise
    if not ses.is_file() or not ses.stat().st_size:
        raise ValueError('router produced no session')
    result = evaluate(a,ses,out,prep)
    result['router_seconds']=seconds
    write(out/'result.json',result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--native-python',default=sys.executable,help='shell-quoted argv prefix for Python with pcbnew')
    parser.add_argument('--kicad-cli',default='kicad-cli',help='shell-quoted native CLI argv prefix')
    parser.add_argument('--timeout',type=float,default=900)
    sub = parser.add_subparsers(dest='mode',required=True)
    p = sub.add_parser('prepare'); p.add_argument('board',type=Path); p.add_argument('output',type=Path); p.add_argument('--width',type=float,required=True)
    for mode in ('run','evaluate'):
        p = sub.add_parser(mode); p.add_argument('prepared',type=Path); p.add_argument('output',type=Path); p.add_argument('--signal-layers',required=True)
        if mode=='run': p.add_argument('--router-command',required=True)
        else: p.add_argument('--session',type=Path,required=True)
    a = parser.parse_args()
    if a.mode=='prepare': prepare(a)
    elif a.mode=='run':
        if not run(a)['connectivity_gate']: sys.exit(2)
    else:
        a.output.mkdir(parents=True)
        if not evaluate(a,a.session.resolve(),a.output.resolve(),a.prepared.resolve())['connectivity_gate']: sys.exit(2)


if __name__=='__main__': main()
