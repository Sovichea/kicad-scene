"""Portable, bounded project context and evidence-backed advisory experience.

This records human/agent attestations; it does not replace engineering solvers
or authenticate an approval supplied by a caller.
"""
from __future__ import annotations
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import uuid
from datetime import datetime, timezone
from importlib import resources

STAGES = json.loads(resources.files('kicad_scene').joinpath('data/workflow-stages.json').read_text(encoding='utf-8'))
IDS = [s['id'] for s in STAGES]
KINDS = ('requirement', 'correction', 'decision', 'preference', 'failure')
LESSON_KINDS = ('engineering', 'preference', 'procedure', 'failure')


def now():
    return datetime.now(timezone.utc).isoformat()


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def root(path=None):
    p = Path(path or Path.cwd()).resolve()
    for d in (p, *p.parents):
        f = d / '.kicad-scene.json'
        if f.is_file():
            if json.loads(f.read_text(encoding='utf-8')).get('schema') == 'kicad-scene-workspace/1':
                return d
            raise ValueError('unsupported project configuration')
    raise ValueError('run inside a kicad-scene project or use --project PATH')


def safe(project, name):
    p = Path(name)
    if p.is_absolute() or '..' in p.parts:
        raise ValueError('use a project-relative path without ..')
    result = project / p
    for d in (result, *result.parents):
        if d == project:
            break
        if d.is_symlink():
            raise ValueError(f'refusing symlink: {d}')
    if not result.resolve().is_relative_to(project.resolve()):
        raise ValueError('path escapes project')
    return result


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent, delete=False) as stream:
        tmp = Path(stream.name)
        json.dump(value, stream, ensure_ascii=False, indent=2)
        stream.write('\n')
    try:
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def initialize(project):
    path = safe(project, 'docs/workflow.json')
    if not path.exists():
        write(path, {'schema':'kicad-scene-workflow/1', 'project_id':uuid.uuid4().hex,
                     'stage':'G0', 'events':[]})
    return load(project)


def load(project):
    path = safe(project, 'docs/workflow.json')
    if not path.is_file():
        raise ValueError('workflow not initialized; run kicad-scene context --refresh')
    state = read(path)
    if (state.get('schema') != 'kicad-scene-workflow/1' or
        state.get('stage') not in [*IDS, 'complete'] or
        not re.fullmatch(r'[a-f0-9]{32}', state.get('project_id','')) or
        not isinstance(state.get('events'), list)):
        raise ValueError('invalid project workflow state')
    return state


def evidence(project, names):
    result = []
    for name in dict.fromkeys(names):
        file = safe(project, name)
        if not file.is_file() or file.stat().st_size == 0:
            raise ValueError(f'missing or empty evidence: {name}')
        if not file.relative_to(project).as_posix().startswith('docs/'):
            raise ValueError('copy review evidence to tracked docs/ first')
        result.append({'path': file.relative_to(project).as_posix(), 'sha256':digest(file)})
    return result


def accepted_events(state):
    accepted = {}
    for event in state["events"]:
        if event["event"] == "complete":
            accepted[event["stage"]] = event
        else:
            accepted = {k:v for k,v in accepted.items() if IDS.index(k)<IDS.index(event["stage"])}
    return accepted


def managed_root(path):
    """Only managed workspaces get automatic production guards."""
    path = Path(path).resolve()
    for parent in (path, *path.parents):
        if (parent / ".kicad-scene.json").is_file():
            return root(parent)
    return None


def _preserve_copper(parent, current, plan=None):
    """Freeze accepted copper objects, allow only additive general routing.

    Zone fill may evolve, but its authored definition and existing pad
    connectivity must survive. Critical RF/PI/return checks remain separate.
    """
    from .milestones import placement_digest
    from .routing.geometry import audit, region_definition
    if placement_digest(parent) != placement_digest(current):
        raise ValueError("approved placement/constraints changed; reopen M3")
    def canonical(kind, row):
        return region_definition(row) if kind == "regions" else row
    from .routing.fanout_audit import critical_scope, via_transit_findings
    nets, layers = critical_scope(parent, plan or {})
    for kind in ("tracks", "vias", "regions"):
        actual = {r["id"]: canonical(kind, r) for r in current[kind]}
        before_ids = {r["id"] for r in parent[kind]}
        if kind == "vias" and layers:
            reserved = {v["id"]: v for v in (plan or {}).get("vias", [])}
            new = [v for v in current[kind] if v["id"] not in before_ids and layers.intersection(v["layers"])]
            if any(reserved.get(v["id"]) != v for v in new) or (new and list(via_transit_findings(current, plan or {}, new))):
                raise ValueError("unreserved via transit through protected layer")
        if any(r["id"] not in before_ids and (r["net"] in nets or
               r.get("layer") in layers) for r in current[kind]):
            raise ValueError("general routing added copper in approved critical/protected scope")
        for row in parent[kind]:
            if actual.get(row["id"]) != canonical(kind, row):
                raise ValueError("accepted M4 copper changed: " + row["id"])
    before, after = audit(parent), audit(current)
    for net, entry in before["nets"].items():
        groups = [set(g) for g in after["nets"][net]["groups"]]
        if any(not any(set(old) <= new for new in groups) for old in entry["groups"]):
            raise ValueError("accepted M4 connectivity changed: " + net)


def preserve_breakout(placed, candidate, plan):
    """Before M4 only exact reserved ordinary breakout copper may be added."""
    from .routing.fanout_audit import critical_scope, via_transit_findings, _merge, require_pass, reservation_id
    from .routing.geometry import audit, region_definition
    from .routing.fanout_audit import _lost_partitions
    nets, layers = critical_scope(placed, plan)
    for kind in ("tracks", "vias", "regions"):
        def canonical(row):
            return region_definition(row) if kind == "regions" else row
        if kind == "vias" and layers:
            old_ids = {v["id"] for v in placed[kind]}
            planned = {v["id"]: v for v in plan.get("vias", [])}
            new = [v for v in candidate[kind] if v["id"] not in old_ids and layers.intersection(v["layers"])]
            if any(planned.get(v["id"]) != v for v in new) or (new and list(via_transit_findings(_merge(candidate, plan)[0], plan, new))):
                raise ValueError("unreserved via transit through protected layer")
        protected = lambda r: r["net"] not in nets or r.get("layer") in layers
        previous = {r["id"]: canonical(r) for r in placed[kind] if protected(r)}
        current = {r["id"]: canonical(r) for r in candidate[kind] if protected(r)}
        reserved = {r["id"]: canonical(r) for r in plan.get(kind, [])}
        if kind == "tracks" and (set(current) - set(previous) - set(reserved)).intersection(
                reservation_id(candidate, "fanout-exit:" + p["id"]) for p in candidate["pads"]):
            report = require_pass(candidate, plan)
            for pad in report["pads"]:
                if "onward_reservation" in pad:
                    r = pad["onward_reservation"]
                    reserved[r["id"]] = r
        if any(current.get(i) != r for i, r in previous.items()):
            raise ValueError("ordinary or protected-layer copper changed before M4")
        if any(i not in previous and (reserved.get(i) != r or
                (r["net"] not in nets and (kind == "regions" or r.get("layer") in layers)))
               for i, r in current.items()):
            raise ValueError("unreserved ordinary routing before M4")
    if list(_lost_partitions(audit(placed), audit(candidate))):
        raise ValueError("M4 lost existing M3 pad connectivity")


def routing_guard(project, board, *, checkpoint, fanout_plan=None):
    """Return effective M4 plan and a candidate guard for managed routing."""
    from .routing.fanout_audit import placement_key, preserve_scope, require_pass
    state = load(project)
    accepted = accepted_events(state)
    stage = state["stage"]
    if status(project)["stale_evidence"]:
        raise ValueError("workflow evidence stale; reopen affected stage")
    if stage == "M4":
        if not checkpoint:
            raise ValueError("M4 requires scoped checkpoint routing with fanout preservation")
        record = accepted["M3"]["fanout"]
        approved = read(safe(project, record["plan"]))
        plan = fanout_plan if fanout_plan is not None else approved
        preserve_scope(approved, plan)
        placed = read(safe(project, record["snapshot"]))
        def guard(candidate):
            if placement_key(candidate) != record["placement_digest"]:
                raise ValueError("candidate changed approved M3 placement/constraints")
            preserve_breakout(placed, candidate, plan)
            require_pass(candidate, plan)
        guard(board)
        return plan, guard
    if stage == "M5":
        record = accepted["M4"]["fanout"]
        parent = read(safe(project, record["snapshot"]))
        plan = read(safe(project, record["plan"]))
        def guard(candidate):
            _preserve_copper(parent, candidate, plan)
            require_pass(candidate, plan)
        guard(board)
        return plan, guard
    raise ValueError("managed routing requires active M4 or M5; use disposable planning outside production for trials")


def fill_guard(project, before, after):
    """A managed fill may change polygons, never route or placement intent."""
    from .routing.fanout_audit import require_filled_reference
    from .routing.geometry import region_definition
    for kind in ("tracks", "vias", "regions"):
        canonical = region_definition if kind == "regions" else lambda row: row
        if {r["id"]: canonical(r) for r in before[kind]} != {r["id"]: canonical(r) for r in after[kind]}:
            raise ValueError("fill changed authored copper inventory: " + kind)
    _preserve_copper(before, after)
    plan, _ = routing_guard(project, after, checkpoint=True)
    require_filled_reference(after, plan)
    return plan


def complete(project, stage, revision, paths, approval=None, schematic=None,
             fanout_board=None, fanout_plan=None, fanout_report=None):
    state = load(project)
    if status(project)['stale_evidence']:
        raise ValueError('earlier recorded evidence changed; reopen the affected gate first')
    if stage != state['stage'] or stage not in IDS:
        raise ValueError(f'current stage is {state["stage"]}; cannot complete {stage}')
    item = STAGES[IDS.index(stage)]
    if not revision.strip() or not paths:
        raise ValueError('candidate revision and tracked review evidence required')
    if item['human'] and not (approval or '').strip():
        raise ValueError('explicit human approval of exact candidate required; record the actual user wording')
    if not item['human'] and approval:
        raise ValueError('this is an internal gate, not a human approval gate')
    native_sources = []
    assertion_spec = safe(project, 'docs/electrical-assertions.json')
    if stage == 'M1' and assertion_spec.is_file():
        from .electrical_assertions import validate_specification
        specification = read(assertion_spec)
        validate_specification(specification)
        if specification['intent_revision'] != revision:
            raise ValueError('electrical assertions must identify the exact M1 revision')
        paths = [*paths, 'docs/electrical-assertions.json']
    if stage == 'M2':
        from . import schematic_audit
        if not schematic:
            raise ValueError('M2 requires --schematic PROJECT_RELATIVE_NATIVE_FILE and a passing schematic audit before approval')
        native = safe(project, schematic)
        references = safe(project, 'docs/schematic-references.json')
        report = safe(project, 'docs/schematic-audit.json')
        if not report.is_file():
            raise ValueError('run schematic-audit with -o docs/schematic-audit.json before requesting M2 approval')
        if assertion_spec.is_file():
            # Derived checks for an older approved M1 may be added later, but
            # must identify the same approved electrical-intent revision.
            m1_events = [e for e in state['events'] if e.get('event') == 'complete' and e.get('stage') == 'M1']
            from .electrical_assertions import validate_specification
            specification = read(assertion_spec)
            validate_specification(specification)
            if not m1_events or specification['intent_revision'] != m1_events[-1]['revision']:
                raise ValueError('electrical assertions do not identify the approved M1 revision')
            paths = [*paths, 'docs/electrical-assertions.json']
        fresh = schematic_audit.audit(native, references)
        if fresh['status'] != 'pass':
            raise ValueError(f"M2 schematic audit failed: {len(fresh['findings'])} blocking findings; correct and re-audit before requesting approval")
        if schematic_audit.comparable_report(read(report)) != schematic_audit.comparable_report(fresh):
            raise ValueError('M2 schematic audit report is stale or altered; regenerate and review the exact candidate')
        root_file, _, _, _ = schematic_audit.native(native)
        for name, digest_value in fresh['sources'].items():
            source = safe(project, (root_file.parent / name).relative_to(project).as_posix())
            relative = source.relative_to(project).as_posix()
            if relative.split('/')[0] in ('outputs','build','.kicad-scene','.git','dist'):
                raise ValueError('M2 requires authoritative native schematic sources outside generated/managed directories')
            native_sources.append({'path':relative,'sha256':digest_value})
        from . import schematic_review
        render_dir=safe(project,'docs/schematic-render')
        replay_report=safe(project,'docs/schematic-reproduction.json')
        if not (render_dir/'manifest.json').is_file() or not (render_dir/'review.json').is_file():
            raise ValueError('M2 requires current native schematic-render plots and per-sheet visual review')
        if not replay_report.is_file():
            raise ValueError('M2 requires a verified compose reproduction record')
        try:
            render_paths=schematic_review.verify_render(native,render_dir)
            compose_paths=schematic_review.verify_reproduction(project,native,read(replay_report))
        except OSError as e:
            raise ValueError(f'M2 review evidence missing or unreadable: {e}') from e
        native_sources.extend({'path':p.relative_to(project).as_posix(),'sha256':digest(p)} for p in compose_paths)
        if fresh.get('config_sha256'):
            snapshot_config=fresh['config_sha256']
            config=schematic_audit.native(native)[1]
            native_sources.append({'path':config.relative_to(project).as_posix(),'sha256':snapshot_config})
        paths = [*paths,'docs/schematic-references.json','docs/schematic-audit.json',
                 'docs/schematic-reproduction.json',*[p.relative_to(project).as_posix() for p in render_paths]]
    fanout_record = None
    board_record = None
    if stage in ("M3", "M4"):
        from .routing.fanout_audit import load_board, check_report, require_m4, preserve_scope, critical_scope
        if not all((fanout_board, fanout_plan, fanout_report)):
            raise ValueError(f"{stage} requires --fanout-board, --fanout-plan and --fanout-report")
        board_path, plan_path, report_path = [safe(project, p) for p in
                                               (fanout_board, fanout_plan, fanout_report)]
        svg_path = report_path.with_suffix(".svg")
        board = load_board(board_path, authoritative=True)
        plan, fresh = check_report(board, plan_path, report_path, svg_path)
        critical_scope(board, plan, required=True)
        if stage == "M4":
            require_m4(board, plan)
            prior = [e for e in state["events"] if e.get("event") == "complete" and e.get("stage") == "M3"]
            if not prior or prior[-1].get("fanout", {}).get("placement_digest") != fresh["placement_digest"]:
                raise ValueError("M4 fanout placement or constraints differ from approved M3; reopen M3")
            preserve_scope(read(safe(project, prior[-1]["fanout"]["plan"])), plan)
            preserve_breakout(read(safe(project, prior[-1]["fanout"]["snapshot"])), board, plan)
        fanout_record = {k: fresh[k] for k in ("board_digest", "plan_digest", "placement_digest")}
        fanout_record.update(board=board_path.relative_to(project).as_posix(),
                             plan=plan_path.relative_to(project).as_posix(),
                             report=report_path.relative_to(project).as_posix())
        snapshot_path = report_path.with_suffix(".board.json")
        if snapshot_path in (board_path, plan_path, report_path, svg_path):
            raise ValueError("fanout board snapshot must be distinct from inputs")
        snapshot_name = snapshot_path.relative_to(project).as_posix()
        # Retain the accepted historical geometry independently of future native edits.
        if snapshot_path.exists() and read(snapshot_path) != board:
            raise ValueError("fanout board snapshot already exists with different content")
        if not snapshot_path.exists():
            write(snapshot_path, board)
        fanout_record["snapshot"] = snapshot_name
        paths = [*paths, *[p.relative_to(project).as_posix() for p in (plan_path, report_path, svg_path)], snapshot_name]
    if stage == "M5":
        from .routing.fanout_audit import load_board, require_m4, require_pass, geometry_findings
        from .routing.geometry import audit, digest as geometry_digest
        prior = accepted_events(state)["M4"]["fanout"]
        if not fanout_board:
            raise ValueError("M5 requires --fanout-board for the exact final PCB")
        board_path = safe(project, fanout_board)
        board = load_board(board_path, authoritative=True)
        plan = read(safe(project, prior["plan"]))
        require_m4(board, plan)
        _preserve_copper(read(safe(project, prior["snapshot"])), board, plan)
        require_pass(board, plan)
        result = audit(board)
        if (result["joined_links"] != result["required_links"] or
                list(geometry_findings(board, plan, result))):
            raise ValueError("M5 geometry is incomplete or has findings")
        board_record = {"board": board_path.relative_to(project).as_posix(),
                        "board_digest": geometry_digest(board)}
    # M2 and M3/M4 independently re-run their mandatory geometry checks.
    reports = evidence(project, [*paths, *item['evidence']])
    event = {'event':'complete','stage':stage,'revision':revision,
             'evidence':reports,'approval':approval,'time':now()}
    if native_sources:
        event['native_sources'] = native_sources
    if fanout_record is not None:
        event['fanout'] = fanout_record
    if board_record is not None:
        event['board'] = board_record
    state['events'].append(event)
    state['stage'] = IDS[IDS.index(stage)+1] if stage != IDS[-1] else 'complete'
    state.pop('checkpoint',None)
    write(safe(project, 'docs/workflow.json'), state)
    return state['stage']


def reopen(project, stage, reason):
    state = load(project)
    if IDS.index(stage) > (IDS.index(state['stage']) if state['stage'] in IDS else len(IDS)):
        raise ValueError('cannot reopen a future stage')
    if not reason.strip():
        raise ValueError('reason required')
    state['events'].append({'event':'reopen','stage':stage,'reason':reason,'time':now()})
    state['stage'] = stage
    state.pop('checkpoint',None)
    write(safe(project, 'docs/workflow.json'), state)


def records(directory):
    if not directory.exists():
        return []
    if directory.is_symlink():
        raise ValueError('refusing symlink memory directory')
    result = []
    for path in sorted(directory.glob('*.json')):
        if path.is_symlink():
            raise ValueError('refusing symlink memory record')
        item = read(path)
        if item.get('id') != path.stem:
            raise ValueError(f'invalid memory id in {path.name}')
        result.append(item)
    return sorted(result, key=lambda r:(r['time'],r['id']))


def active(items):
    replaced = {i for r in items for i in r.get('supersedes', [])}
    return [r for r in items if r['id'] not in replaced]


def decisions(project, history=False):
    items = records(safe(project, 'docs/decisions'))
    return items if history else active(items)


def add(project, kind, stage, text, reason, source, authority, entities, supersedes):
    if not all(s.strip() for s in (text, reason, source)):
        raise ValueError('decision, reason and source are required')
    if authority == 'user' and not source.strip():
        raise ValueError('actual user wording required')
    if len(text) > 1800 or len(reason) > 1200 or len(source) > 4000:
        raise ValueError('store concise atomic decisions; keep extensive evidence in docs/')
    before = {r['id']:r for r in decisions(project)}
    for key in supersedes:
        if key not in before:
            raise ValueError(f'not an active decision: {key}')
        if before[key]['authority'] == 'user' and authority != 'user':
            raise ValueError('agent inference cannot supersede user authority')
    for r in before.values():
        if (r['kind'],r['stage'],r['text'],r['reason'],r['source'],r['authority'],r['entities']) == (kind,stage,text.strip(),reason.strip(),source.strip(),authority,entities) and not supersedes:
            return r['id']
    identifier = 'D-' + uuid.uuid4().hex[:16]
    record = {'schema':'kicad-scene-decision/1','id':identifier,'time':now(),
              'kind':kind,'stage':stage,'text':text.strip(),'reason':reason.strip(),
              'source':source.strip(),'authority':authority,'entities':entities,
              'supersedes':supersedes}
    write(safe(project, f'docs/decisions/{identifier}.json'), record)
    return identifier


def knowledge_dir():
    base = Path(os.environ.get('KICAD_SCENE_MEMORY_HOME') or Path.home()/'.kicad-scene/memory').expanduser()
    return base / 'lessons'


def learn(project, source_id, kind, text, applies, entities, share):
    # Explicit promotion, never copy the project quote, coordinates or filenames.
    source = next((r for r in decisions(project) if r['id'] == source_id), None)
    if source is None:
        raise ValueError('source must be an active project decision')
    if not share:
        raise ValueError('explicit --share required for cross-project knowledge')
    if not text.strip() or not applies.strip() or len(text) > 1200 or len(applies) > 800:
        raise ValueError('concise generalized lesson and applicability required')
    fingerprint = framework_id(project) if kind == 'procedure' else None
    normalized = ' '.join(text.casefold().split())
    key = 'L-' + hashlib.sha256(json.dumps([kind,normalized,' '.join(applies.casefold().split()),fingerprint]).encode()).hexdigest()[:20]
    directory = knowledge_dir()
    if directory.is_symlink():
        raise ValueError('refusing symlink knowledge directory')
    file = directory / (key+'.json')
    if file.is_symlink():
        raise ValueError('refusing symlink lesson')
    if not file.exists():
        write(file, {'schema':'kicad-scene-lesson/1','id':key,'time':now(),'kind':kind,
                     'text':text.strip(),'applies':applies.strip(),'entities':entities,
                     'authority':'advisory','source':{'project_id':load(project)['project_id'],'decision':source_id,
                     'authority':source['authority']}, 'framework':fingerprint})
    return key


def framework_id(project):
    # Content identity, not only the package version (which may stay unchanged).
    return digest(safe(project, '.kicad-scene/context.json'))[:20]


STOP_WORDS = set('a an and are as at be before by can do for from have if in is it of on or that the their then this to use with when will should check ensure project board design'.split())

def words(text):
    return {w for w in re.findall(r'[\w]+', text.casefold()) if w not in STOP_WORDS}


def search(items, query, limit):
    tokens = words(query)
    if not tokens:
        raise ValueError('nonempty search query required')
    ranked = []
    for item in items:
        match = tokens & words(' '.join([item.get('text',''),item.get('reason',''),item.get('applies',''),
                                        ' '.join(item.get('entities',[])),item.get('title',''),item.get('kind','')]))
        if match:
            ranked.append((len(match),item))
    return [r for _,r in sorted(ranked,key=lambda x:(-x[0],x[1]['id']))[:limit]]


def lessons(project):
    return [r for r in active(records(knowledge_dir())) if not r.get('retired') and (not r.get('framework') or r['framework']==framework_id(project))]


def status(project):
    state = load(project)
    accepted = accepted_events(state)
    stale = []
    for stage, event in accepted.items():
        if stage=='M2' and not event.get('native_sources'):
            stale.append({'stage':'M2','path':'docs/schematic-audit.json','reason':'legacy M2 record lacks native qualification; reopen M2'})
        if stage in ('M3', 'M4') and not event.get('fanout', {}).get('snapshot'):
            stale.append({'stage':stage,'path':'fanout-audit','reason':'legacy record lacks mandatory fanout verification; reopen stage'})
        for ref in [*event['evidence'], *event.get('native_sources',[])]:
            file = safe(project, ref['path'])
            if not file.is_file() or digest(file)!=ref['sha256']:
                stale.append({'stage':stage,'path':ref['path']})
    # A historical fanout report remains immutable, but the live PCB may
    # legitimately gain copper. Compare the latest live source against the
    # appropriate accepted invariant, not an obsolete whole-file hash.
    latest = next((s for s in ("M5", "M4", "M3") if s in accepted), None)
    if latest:
        event = accepted[latest]
        record = event.get("board" if latest == "M5" else "fanout") or {}
        if record.get("board") and (latest == "M5" or record.get("snapshot")):
            try:
                from .routing.fanout_audit import load_board, placement_key
                from .routing.geometry import digest as geometry_digest
                board = load_board(safe(project, record["board"]), authoritative=True)
                if latest == "M5":
                    if geometry_digest(board) != record["board_digest"]:
                        raise ValueError("accepted M5 board changed")
                elif placement_key(board) != record["placement_digest"]:
                    stale.append({"stage":"M3", "path":record["board"],
                                  "reason":"approved placement or constraints changed"})
                elif latest == "M4":
                    _preserve_copper(read(safe(project, record["snapshot"])), board,
                                     read(safe(project, record["plan"])))
            except (ValueError, OSError, KeyError, TypeError) as exc:
                stale.append({"stage":latest, "path":record["board"], "reason":str(exc)})
    return {'project_id':state['project_id'],'stage':state['stage'],
            'accepted_records':list(accepted),'stale_evidence':stale,
            'active_decisions':len(decisions(project)), 'checkpoint':state.get('checkpoint'), 'note':'Recorded attestations, not independent verification.'}


def instruction(project, checklist=False):
    state = status(project)
    if state['stage']=='complete':
        return 'Recorded M6 complete. Reopen affected stage before material changes. Check evidence freshness and active decisions.\n'+json.dumps(state)
    stage = next(s for s in STAGES if s['id']==state['stage'])
    if checklist:
        full = safe(project,'.kicad-scene/skills/kicad-scene/references/checklist.md').read_text(encoding='utf-8')
        start = full.index('## '+stage['gate'])
        end = full.find('\n## ', start+3)
        section = full[start:end if end!=-1 else len(full)]
        if stage['id'] in ('M4','M5'):
            cut = section.index('### G4c.')
            section = section[:cut] if stage['id']=='M4' else section[cut:]
        return section
    relevant = [r for r in decisions(project) if r['stage'] in ('all',stage['id']) or r['authority']=='user']
    lines = [f"{stage['id']}: {stage['title']}",stage['instructions'],
             'Human approval required.' if stage['human'] else 'Internal engineering acceptance; no human routing stop.',
             'Before completion: `kicad-scene workflow instructions --checklist` (current gate only); use full checklist operating rules when needed.',
             'Read only as needed: '+', '.join('.kicad-scene/'+p for p in stage['read']),
             'Record exact candidate and checked evidence: `kicad-scene workflow complete --help`.',
             'Use host subagents whenever possible: research, parts/catalogs, sheets/blocks, PCB layout, verification and other independent tasks. Dispatch concurrently; isolate edits, verify integration and report fallback. See .kicad-scene/docs/AGENT-PARALLEL.md.',
             'Each user turn: record new corrections/preferences/requirements with `memory add` before edits or replying; after verification retain permitted reusable lessons with `memory learn --share`.',
             'Active decisions (user constraints across stages, plus current-stage decisions):']
    if state.get('checkpoint'):
        lines.insert(2,'Saved progress (not approval): '+json.dumps(state['checkpoint'],ensure_ascii=False))
    used = 0
    for r in relevant:
        line = f"{r['id']} [{r['authority']}/{r['stage']}] {r['text']} Reason: {r['reason']}"
        if used + len(line)>6000:
            lines.append('Additional active decisions omitted from this bounded view. Run `kicad-scene memory decisions` before changing design; do not treat omitted decisions as waived.')
            break
        used+=len(line)
        lines.append(line)
    if not relevant:
        lines.append('(none recorded)')
    if state['stale_evidence']:
        lines.append('WARNING: recorded evidence changed; inspect `workflow status` and reopen affected gates.')
    # Match current stage and the requirements/decision entities against local, shared
    # advisory memory. A small result budget is separate from mandatory decisions.
    requirements = safe(project, 'requirements.md')
    req_text = requirements.read_text(encoding='utf-8')[:12000] if requirements.is_file() else ''
    query = ' '.join([stage['title'], stage['instructions'], req_text,
                      *[r['text']+' '+' '.join(r.get('entities',[])) for r in relevant]])
    recalled = search(lessons(project),query,3) if words(query) else []
    if recalled:
        lines.append('Relevant shared lessons (advisory, recheck applicability):')
        size = 0
        for r in recalled:
            line = f"{r['id']} [{r['kind']}] {r['text']} Applies: {r['applies']}"
            if size + len(line) > 2000:
                break
            lines.append(line)
            size += len(line)
    lines.append('Search `kicad-scene knowledge search QUERY` for relevant reusable lessons; advice never overrides current requirements.')
    return '\n'.join(lines)


def output(value):
    print(json.dumps(value, ensure_ascii=False, indent=2))
    return 0


def cli(args):
    try:
        project = root(args.project)
        op = args.operation
        if args.command=='workflow':
            if op=='status':
                return output(status(project))
            if op in ('instructions','next'):
                print(instruction(project, getattr(args,'checklist',False)))
                return 0
            if op=='checkpoint':
                state=load(project)
                if len(args.summary)+len(args.next)+len(args.blocker)>2000 or not args.summary.strip() or not args.next.strip():
                    raise ValueError('checkpoint requires concise summary and next action (combined <=2000 characters)')
                state['checkpoint']={'stage':state['stage'],'summary':args.summary,'next':args.next,'blocker':args.blocker,'time':now()}
                write(safe(project,'docs/workflow.json'),state)
                return output(state['checkpoint'])
            if op=='complete':
                return output({'stage':complete(project,args.stage,args.revision,args.evidence,args.approval,args.schematic,
                                                args.fanout_board,args.fanout_plan,args.fanout_report)})
            if op=='reopen':
                reopen(project,args.stage,args.reason)
                return output(status(project))
        if args.command=='memory':
            if op=='add':
                return output({'id':add(project,args.kind,args.stage,args.text,args.reason,args.source,args.authority,args.entity,args.supersedes)})
            if op=='decisions':
                return output(decisions(project,args.history))
            if op=='search':
                return output(search(decisions(project),args.query,args.limit))
            if op=='learn':
                return output({'id':learn(project,args.source,args.kind,args.text,args.applies,args.entity,args.share)})
            if op=='status':
                from . import openviking_memory as ov
                return output({'project':status(project),'shared_lessons':len(lessons(project)), 'openviking':ov.status(project)})
            if op=='openviking':
                from . import openviking_memory as ov
                if args.action=='enable':
                    return output(ov.configure(project,True,args.capture))
                if args.capture:
                    raise ValueError('--capture applies only to enable')
                if args.action=='disable':
                    return output(ov.configure(project,False))
                if args.action=='sync':
                    return output(ov.sync_public(project))
                return output(ov.status(project))
        if args.command=='knowledge':
            if op=='search':
                guides = [{'id':'guide:'+s['id'],'title':s['title'],'kind':'framework','text':s['instructions'],
                           'entities':s['commands'],'read':s['read']} for s in STAGES]
                return output(search([*lessons(project),*guides],args.query,args.limit))
            if op=='retire':
                directory = knowledge_dir()
                if not re.fullmatch(r'L-[a-f0-9]{20}',args.id):
                    raise ValueError('invalid lesson ID')
                file = directory/(args.id+'.json')
                if not file.is_file() or file.is_symlink():
                    raise ValueError('lesson not found')
                value = read(file)
                value['retired'] = {'reason':args.reason,'time':now()}
                write(file,value)
                return output({'retired':args.id})
        raise ValueError('unsupported operation')
    except (OSError, ValueError, KeyError, subprocess.TimeoutExpired) as exc:
        print(f'{args.command}: {exc}',file=__import__('sys').stderr)
        return 2


def limit(value):
    result = int(value)
    if not 1<=result<=20:
        raise ValueError('limit must be 1–20')
    return result


def add_parsers(sub):
    def group(name,help):
        p = sub.add_parser(name,help=help)
        p.set_defaults(func=cli)
        return p.add_subparsers(dest='operation',required=True)
    def action(g,name,help):
        p = g.add_parser(name,help=help)
        p.add_argument('--project',help='project directory (default: nearest workspace)')
        return p
    g = group('workflow','stage-specific engineering instructions and reviewed milestone records')
    action(g,'status','show stage, accepted records and stale evidence')
    p = action(g,'instructions','read only the current stage'); p.add_argument('--checklist',action='store_true',help='print the exact current gate checklist')
    action(g,'next','show current stage instructions without advancing')
    p=action(g,'checkpoint','save resumable progress without accepting a gate'); p.add_argument('--summary',required=True); p.add_argument('--next',required=True); p.add_argument('--blocker',default='')
    p = action(g,'complete','record reviewed milestone; M2 independently rechecks native schematic')
    p.add_argument('stage',choices=IDS); p.add_argument('--revision',required=True); p.add_argument('--evidence',action='append',required=True); p.add_argument('--approval',help='actual human approval wording, required at human gates'); p.add_argument('--schematic',help='project-relative authoritative native root/project, required at M2')
    p.add_argument('--fanout-board', help='authoritative PCB/project or authored geometry JSON; mandatory M3/M4/M5')
    p.add_argument('--fanout-plan', help='project-relative immutable fanout plan in docs/; mandatory M3/M4')
    p.add_argument('--fanout-report', help='project-relative fresh fanout audit JSON and sibling SVG in docs/; mandatory M3/M4')
    p = action(g,'reopen','invalidate this and later stage acceptances'); p.add_argument('stage',choices=IDS); p.add_argument('--reason',required=True)
    g = group('memory','persistent project decisions and optional OpenViking integration')
    p = action(g,'add','record one decision or correction before design changes')
    p.add_argument('--kind',choices=KINDS,required=True); p.add_argument('--stage',choices=['all',*IDS],default='all')
    p.add_argument('--text',required=True); p.add_argument('--reason',required=True); p.add_argument('--source',required=True,help='actual user wording or evidence reference; no secrets'); p.add_argument('--authority',choices=['user','agent','verified'],required=True); p.add_argument('--entity',action='append',default=[]); p.add_argument('--supersedes',action='append',default=[])
    p = action(g,'decisions','list active decisions'); p.add_argument('--history',action='store_true')
    p = action(g,'search','search active project decisions'); p.add_argument('query'); p.add_argument('--limit',type=limit,default=5)
    p = action(g,'learn','promote a de-identified conditional lesson to shared local memory')
    p.add_argument('--source',required=True,help='active decision ID'); p.add_argument('--kind',choices=LESSON_KINDS,required=True); p.add_argument('--text',required=True); p.add_argument('--applies',required=True); p.add_argument('--entity',action='append',default=[]); p.add_argument('--share',action='store_true',help='explicitly allow cross-project storage on this machine')
    action(g,'status','show local and optional backend configuration')
    p = action(g,'openviking','configure installed upstream plugins, or sync public framework docs'); p.add_argument('action',choices=['enable','disable','status','sync']); p.add_argument('--capture',action='store_true',help='opt in to sending conversation turns to the configured server')
    g = group('knowledge','search reusable engineering experience and version-aware framework recipes')
    p = action(g,'search','retrieve bounded advisory knowledge'); p.add_argument('query'); p.add_argument('--limit',type=limit,default=5)
    p = action(g,'retire','retire inaccurate or outdated local lesson'); p.add_argument('id'); p.add_argument('--reason',required=True)
