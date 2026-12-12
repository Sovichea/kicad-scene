"""Translate reviewed Python plans into the qualified headless CAD subset.

This is execution, not layout: it never chooses a coordinate, orientation,
connection, field position or component. Unsupported geometry fails explicitly.
Native readback against the reviewed plan is mandatory after execution.
"""
from __future__ import annotations

from pathlib import PurePosixPath

from .headless_backend import BackendError


def command(operation, **params):
    return dict(command=operation, params=params)


def sheet_commands(plan, directory='.'):
    """Compile one clear, supported SchematicPlan into relative-path commands.

    The pinned symbol libraries and project configuration must already be in
    the staged source directory. The backend's current formatting adapter is
    needed for hierarchical labels; the caller must compare every native
    primitive and the full project's connectivity before qualification.
    """
    if set(plan.placements)!=set(plan.parts) or plan.inspect_geometry()['status']!='clear':
        raise BackendError('only clear, complete reviewed plans can be compiled')
    if plan.frames or plan.notes or plan.directives or plan.title!=plan.name:
        raise BackendError('frames, notes, net-class directives and custom titles are not qualified by the headless adapter')
    if not plan.placements:
        raise BackendError('empty schematic plan')
    directory=PurePosixPath(directory)
    path=str(directory/(plan.name+'.kicad_sch'))
    components=[]; updates=[]
    for (ref,unit),pose in sorted(plan.placements.items()):
        part=plan.parts[ref,unit]
        if unit!=1 or pose['mirror'] or pose['style']!=1 or ref.startswith('#') or part.get('datasheet'):
            raise BackendError(f'unqualified unit, mirror, style, power symbol or metadata: {ref}')
        if any(f['anchor']!='middle' or f['size']!=1.27 for f in pose['fields'].values()):
            raise BackendError(f'unqualified field formatting: {ref}')
        components.append(dict(symbol=part['lib_id'],reference=ref,value=part['value'],footprint=part['footprint'],
                               position=dict(x=pose['at'][0],y=pose['at'][1]),rotation=pose['angle'],unit=unit))
        for name,f in sorted(pose['fields'].items()):
            updates.append(dict(reference=ref,property=name,x=f['at'][0],y=f['at'][1],angle=0,visible=True))
    commands=[command('create_schematic',name=plan.name,path=str(directory),paper=plan.paper),
              command('batch_add_components',schematicPath=path,components=components,auto_position_fields=False),
              command('batch_set_schematic_property_positions',schematicPath=path,updates=updates)]
    edges,joints=plan._edges()
    for point in joints:
        if sum(point in edge for edge in edges)<3:
            raise BackendError('explicit junction without three wire arms is not qualified')
    for a,b in sorted(edges):
        commands.append(command('add_schematic_wire',schematicPath=path,waypoints=[list(a),list(b)],snapToPins=False))
    for label in plan.labels:
        if label['kind']!='port' or label['direction'] not in ('input','output','bidirectional'):
            raise BackendError('only the qualified hierarchical terminal subset is supported')
        commands.append(command('add_schematic_hierarchical_label',schematicPath=path,text=label['net'],position=label['at'],
                                shape=label['direction'],orientation=0 if label['side']=='L' else 180))
    for ref,unit,n in plan.markers:
        commands.append(command('add_no_connect',schematicPath=path,position=plan.pin(ref,n,unit)['at']))
    return commands


def hierarchy_commands(plan, directory='.'):
    """Compile the explicit root and children for the qualified worker subset.

    Prefer deterministic HierarchyPlan serialization for reproducible creation.
    These commands do not promise exact UUIDs or text effects from the worker;
    independent native readback (including any formatting adaptation) remains
    mandatory. Unsupported root annotations and child poses fail closed.
    """
    if plan.inspect_geometry()['status']!='clear':
        raise BackendError('only a clear reviewed hierarchy can be compiled')
    if plan.labels or plan.notes or plan.title!=plan.project:
        raise BackendError('unqualified root labels, notes or title')
    directory=PurePosixPath(directory)
    root=str(directory/(plan.project+'.kicad_sch'))
    commands=[command('create_schematic',name=plan.project,path=str(directory),paper=plan.paper)]
    for name,child in sorted(plan.children.items()):
        commands.extend(sheet_commands(child['plan'],directory))
        x,y=child['at'];w,h=child['size']
        commands.append(command('add_hierarchical_sheet',schematicPath=root,
            subsheetPath=str(directory/(name+'.kicad_sch')),sheetName=child['plan'].title,
            position=dict(x=x,y=y),size=dict(width=w,height=h)))
        for port,pin in sorted(child['ports'].items()):
            if pin['direction'] not in ('input','output','bidirectional'):
                raise BackendError('unqualified root port direction')
            commands.append(command('add_sheet_pin',schematicPath=root,sheetName=child['plan'].title,
                pinName=port,pinType=pin['direction'],position=pin['at'],orientation=180 if pin['side']=='L' else 0))
    edges,joints=plan._edges()
    for point in joints:
        if sum(point in edge for edge in edges)<3:
            raise BackendError('unqualified root junction')
    for a,b in sorted(edges):
        commands.append(command('add_schematic_wire',schematicPath=root,waypoints=[list(a),list(b)],snapToPins=False))
    return commands
