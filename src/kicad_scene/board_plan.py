"""Python PCB placement and copper authoring using existing native geometry.

This is a planning adapter to pcb-geometry/1, not a second PCB parser,
router or DRC implementation. Coordinates are mm, y down; placement angles
are clockwise, as in the portable geometry contract.
"""
from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path

from . import pcb_export, pcb_model, sexpr
from .routing import geometry
from .routing.native_input import _courtyard, _pad_record


class BoardPlan:
    def __init__(self, *, outline, layers, nets, rules, catalog_id, package_id,
                 constraints=None, keepouts=(), title='PCB'):
        if not catalog_id or not package_id:
            raise ValueError('pinned catalog and package identities required')
        if len(layers) < 2 or layers[0] != 'F.Cu' or layers[-1] != 'B.Cu':
            raise ValueError('invalid copper stack')
        if any(l not in pcb_export.LAYER_ORDER for l in layers):
            raise ValueError('unsupported copper layer')
        if not isinstance(outline, dict):
            outline = dict(kind='rect',bounds=list(outline))
        self.title = title
        self._model = copy.deepcopy(dict(schema='pcb-geometry/1', units='mm',
            source_revision=package_id, catalog_id=catalog_id, authoring_geometry='native-footprint-projection/1',
            outline=outline, layers=list(layers), nets=list(nets), rules=rules,
            parts=[], pads=[], tracks=[], vias=[], regions=[], keepouts=list(keepouts)))
        if constraints is not None:
            from .routing.constraints import apply
            self._model = apply(self._model, constraints)
        geometry.validate(self._model)

    def snapshot(self):
        return copy.deepcopy(self._model)

    def _replace(self, candidate):
        geometry.validate(candidate)
        self._model = candidate
        return self

    def place(self, part, footprint, at, *, angle=0, side='F.Cu', fixed=False):
        b = self.snapshot()
        ref = part['ref']
        if not ref or any(p['id']==ref for p in b['parts']):
            raise ValueError('duplicate or invalid reference')
        if footprint['kind']!='footprint' or footprint['id']!=part['footprint']:
            raise ValueError('footprint identity mismatch')
        if side not in ('F.Cu','B.Cu') or angle not in (0,90,180,270):
            raise ValueError('invalid cardinal placement pose')
        geometry.xy(list(at))
        raw=footprint['native']['text']; digest=footprint['native']['sha256']
        if hashlib.sha256(raw.encode()).hexdigest()!=digest:
            raise ValueError('footprint content digest mismatch')
        if any(n is not None and n not in b['nets'] for n in part['pins'].values()):
            raise ValueError('unknown approved net')
        record=dict(id=ref,origin=list(at),angle=angle,layer=side,fixed=bool(fixed),
                    sheet_instance=part.get('sheet_instance','/'),footprint=part['footprint'],
                    value=part.get('value',''),pins=copy.deepcopy(part['pins']),footprint_native=raw,
                    footprint_sha256=digest,footprint_source=footprint['native'].get('source'),
                    catalog_id=b['catalog_id'])
        net_ids={n:i+1 for i,n in enumerate(b['nets'])}
        native=pcb_export._instantiate_footprint(record,[dict(pin=k,net=v) for k,v in part['pins'].items()],net_ids,part['footprint'])
        node=sexpr.parse(native)
        if sexpr.child_all(node,'zone'):
            raise ValueError('footprint-local zones not supported by portable planning')
        tree=['kicad_pcb',['layers',*[[str(pcb_export.LAYER_ORDER[l][0]),l,'signal'] for l in b['layers']]],
              *[['net',str(i),n] for n,i in net_ids.items()],
              sexpr.parse(pcb_export._outline(pcb_model._from_pcb_geometry(b,Path('virtual.json')))),node]
        board=pcb_model._from_kicad(tree,Path('virtual.kicad_pcb'))
        if board.unsupported or board.net_ties or len(board.parts)!=1:
            raise ValueError(f'unsupported footprint geometry: {board.unsupported}')
        expected=set(part['pins']); actual={p.number for p in board.pads if p.number and p.pad_type!='np_thru_hole' and p.layers}
        if actual!=expected or any(p.net!=part['pins'].get(p.number) for p in board.pads):
            raise ValueError('approved pin/pad mapping mismatch')
        record['envelope']=_courtyard(node,board.parts[0]); bounds=geometry.shape(record['envelope']).bounds
        record['reference_at']=[at[0],bounds[1]-.8]
        if not geometry.shape(b['outline']).covers(geometry.shape(record['envelope'])):
            raise ValueError('courtyard outside outline')
        if any(geometry.shape(k['shape']).intersects(geometry.shape(record['envelope'])) for k in b['keepouts'] if side in k['layers']):
            raise ValueError('courtyard intersects placement keepout')
        b['parts'].append(record)
        b['pads'].extend(_pad_record(p) for p in board.pads if p.layers)
        return self._replace(b)

    def pad(self, ref, pin, *, layer='F.Cu'):
        matches=[p for p in self._model['pads'] if p['part']==ref and p['pin']==str(pin) and layer in p['layers']]
        if len(matches)!=1:
            raise ValueError('ambiguous or missing physical pad')
        return list(matches[0]['at'])

    def track(self, net, layer, width, *points):
        b=self.snapshot()
        if len(points)<2:
            raise ValueError('track needs two points')
        for a,z in zip(points,points[1:]):
            if a!=z:
                b['tracks'].append(dict(id=f't{len(b["tracks"])}',net=net,layer=layer,a=list(a),b=list(z),width_mm=width))
        return self._replace(b)

    def via(self, net, at, *, diameter=.6, drill=.3):
        b=self.snapshot(); b['vias'].append(dict(id=f'v{len(b["vias"])}',net=net,at=list(at),diameter_mm=diameter,drill_mm=drill,layers=b['layers'][:]))
        return self._replace(b)

    def region(self, net, layer, outer, holes=()):
        b=self.snapshot();b['regions'].append(dict(id=f'z{len(b["regions"])}',net=net,layer=layer,fill_status='unfilled',shape=dict(kind='polygon',outer=list(outer),holes=list(holes))))
        return self._replace(b)

    def inspect_geometry(self):
        return geometry.audit(self.snapshot())

    def render_svg(self, path=None, *, mode='placement'):
        from .viewer import _board_svg
        board=pcb_model._from_pcb_geometry(self.snapshot(),Path('virtual.json'))
        result=_board_svg(board,mode=mode)
        if path is not None:
            Path(path).write_text(result,encoding='utf-8')
        return result

    def save(self,path):
        Path(path).write_text(json.dumps(self.snapshot(),ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
