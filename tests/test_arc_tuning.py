"""True circular-arc meanders, curve-aware checks and native roundtrip."""
from copy import deepcopy
import json
import math

import pytest

from kicad_scene import pcb_export, pcb_model, drc
from kicad_scene.routing.geometry import audit, validate
from kicad_scene.routing.group import audit_group, route_group
from kicad_scene.routing.kernel import load_kernel
from kicad_scene.routing.native_input import prepare_native
from kicad_scene.track_geometry import arc_parameters, track_length, track_tangent
from test_tuning_windows import pair


def native_ready(board):
    library = '''(footprint "TuningPad" (layer "F.Cu")
      (fp_rect (start -.15 -.15) (end .15 .15) (stroke (width .05) (type default)) (fill none) (layer "F.CrtYd"))
      (pad "1" smd rect (at 0 0) (size .25 .25) (layers "F.Cu" "F.Paste" "F.Mask")))'''
    for part in board['parts']:
        part.update(layer='F.Cu',angle=0,footprint='Test:TuningPad',footprint_native=library)
    board['native_source']={'name':'arc-fixture.kicad_pcb'}
    return board


def test_arc_meanders_are_tangent_and_repeated_on_one_straight_run():
    b,s=pair(); b['tuning_windows'][0].update(amplitude_mm=.5,min_radius_mm=.15)
    s['tuning']['max_amplitude_mm']=.5
    candidate,report=route_group(b,s,load_kernel(prefer='python'))
    assert report['status']=='accepted',report
    assert len(report['tuning'])==1 and report['tuning'][0]['cells']==2
    arcs=[t for t in candidate['tracks'] if 'mid' in t]
    assert len(arcs)==5
    sweeps=sorted(abs(arc_parameters(t['a'],t['mid'],t['b'])[3]) for t in arcs)
    assert sweeps==pytest.approx([math.pi/2]*2+[math.pi]*3,abs=2e-5)
    # A true 180-degree crest joins the two transitions directly.
    for t in arcs:
        if abs(abs(arc_parameters(t['a'],t['mid'],t['b'])[3])-math.pi)<1e-5:
            assert all(any(q is not t and end in (q['a'],q['b']) for q in arcs) for end in (t['a'],t['b']))
    assert all(arc_parameters(t['a'],t['mid'],t['b'])[1]>=.15-1e-5 for t in arcs)
    assert all(t['style']=='semicircular' for t in report['tuning'])
    measured=sum(track_length(t) for t in candidate['tracks'] if t['net']=='N')
    assert measured==pytest.approx(report['lengths_mm']['N'],abs=1e-7)
    assert measured>sum(math.dist(t['a'],t['b']) for t in candidate['tracks'] if t['net']=='N')
    assert audit_group(candidate,s,report)['status']=='accepted'
    assert not audit(candidate)['findings']
    for arc in arcs:
        for end in ('a','b'):
            adjacent=next(t for t in candidate['tracks'] if t['id']!=arc['id'] and t['net']==arc['net'] and arc[end] in (t['a'],t['b']))
            a=track_tangent(arc,end=='a'); c=track_tangent(adjacent,arc[end]==adjacent['a'])
            assert math.hypot(a[0]+c[0],a[1]+c[1])<1e-4
    s['tuning']['min_radius_mm']=.4
    out,r=route_group(b,s,load_kernel(prefer='python'))
    assert out==b and r['status']=='blocked'


def test_native_roundtrip_keeps_arcs_and_analytical_length(tmp_path):
    b,s=pair();c,r=route_group(native_ready(b),s,load_kernel(prefer='python'))
    assert r['status']=='accepted',r
    src=tmp_path/'tuned.json';src.write_text(json.dumps(c))
    dst=tmp_path/'tuned.kicad_pcb'
    report=pcb_export.write_native(src,pcb_model.load(src),dst,project=dst.with_suffix('.kicad_pro'),
                                   project_rules={'min_track_width':.15,'min_clearance':.15})
    assert report['native_placement_geometry_parity']['tracks']==len(c['tracks'])
    assert dst.read_text().count('(arc (start ')==3
    assert len([t for t in pcb_model.load(dst).tracks if t.arc])==3
    reimport=prepare_native(dst)
    assert len([t for t in reimport['tracks'] if 'mid' in t])==3
    assert sum(map(track_length,reimport['tracks']))==pytest.approx(sum(map(track_length,c['tracks'])),abs=1e-6)
    assert not audit(reimport)['findings'] and audit(reimport)['joined_links']==2
    assert not [f for f in drc.check(src)['findings'] if f['rule'] in ('DRC-SHORT','DRC-CLEARANCE','DRC-OPEN')]


def test_arc_crest_collision_is_not_hidden_by_straight_chord(tmp_path):
    b,_=pair(); b.pop('tuning_windows'); b['parts']=[]; b['pads']=[]
    b['tracks']=[{'id':'curve','net':'P','layer':'F.Cu','a':[3,3],'mid':[5,5],'b':[7,3],'width_mm':.15},
                 {'id':'straight','net':'N','layer':'F.Cu','a':[4,5],'b':[6,5],'width_mm':.15}]
    assert track_length(b['tracks'][0])==pytest.approx(2*math.pi)
    assert ['short','F.Cu','curve','straight'] in audit(b)['findings']
    src=tmp_path/'collision.json';src.write_text(json.dumps(b))
    assert any(f['rule']=='DRC-SHORT' for f in drc.check(src)['findings'])
    b['tracks'][0]['mid']=[5,3]
    with pytest.raises(ValueError,match='degenerate circular track arc'):validate(b)


@pytest.mark.parametrize('amplitude,separation,ratio,arcs,segments',[
    (.8,.8,1,3,3), (1,.8,1,3,5), (1,.8,.75,4,7), (.6,.8,1,4,5),
])
def test_unified_accordion_geometry(amplitude,separation,ratio,arcs,segments):
    from kicad_scene.track_geometry import arc_meander, accordion_dimensions, accordion_amplitude
    radius,span,extra=accordion_dimensions(amplitude,separation,ratio)
    pieces=arc_meander([0,0],[1,0],1,amplitude,separation,ratio)
    assert len(pieces)==segments and sum('mid' in p for p in pieces)==arcs
    assert pieces[-1]['b']==pytest.approx([span,0],abs=1e-6)
    assert sum(map(track_length,pieces))-span==pytest.approx(extra,abs=5e-6)
    assert accordion_amplitude(extra,amplitude*2,separation,ratio)==pytest.approx(amplitude)
    for a,b in zip(pieces,pieces[1:]):
        assert a['b']==b['a']
        assert track_tangent(a,False)==pytest.approx([-v for v in track_tangent(b)],abs=1e-5)
    for p in pieces:
        if 'mid' in p:
            assert arc_parameters(p['a'],p['mid'],p['b'])[1]==pytest.approx(radius,abs=3e-6)


@pytest.mark.parametrize('ratio,arc_count',[(1,3),(.75,4)])
def test_rounded_accordion_reserved_route_and_native_roundtrip(tmp_path,ratio,arc_count):
    from kicad_scene.routing.tuning_windows import review
    from kicad_scene.track_geometry import accordion_dimensions
    b,s=pair();w=b['tuning_windows'][0]
    w.update(amplitude_mm=1,leg_separation_mm=.8,corner_radius_ratio=ratio,min_radius_mm=.2)
    s['tuning']['max_amplitude_mm']=1
    radius,span,extra=accordion_dimensions(1,.8,ratio)
    info=review(b)[0]
    assert info['template_radius_mm']==pytest.approx(radius)
    assert info['template_span_mm']==pytest.approx(span)
    assert info['template_extra_mm']==pytest.approx(info['template_count']*extra,abs=1e-6)
    c,r=route_group(native_ready(b),s,load_kernel(prefer='python'))
    assert r['status']=='accepted',r
    assert r['tuning'][0]['style']=='rounded_accordion'
    assert r['tuning'][0]['arc_radius_mm']==pytest.approx(accordion_dimensions(r['tuning'][0]['amplitude_mm'],.8,ratio)[0])
    assert r['tuning'][0]['added_mm']==pytest.approx(1,abs=5e-6)
    assert audit_group(c,s,r)['status']=='accepted'
    assert not audit(c)['findings']
    assert sum('mid' in t for t in c['tracks'])==arc_count
    src=tmp_path/'tuned.json';src.write_text(json.dumps(c));dst=tmp_path/'tuned.kicad_pcb'
    pcb_export.write_native(src,pcb_model.load(src),dst,project=dst.with_suffix('.kicad_pro'),
                            project_rules={'min_track_width':.15,'min_clearance':.15})
    out=prepare_native(dst)
    assert sum('mid' in t for t in out['tracks'])==arc_count
    assert sum(map(track_length,out['tracks']))==pytest.approx(sum(map(track_length,c['tracks'])),abs=1e-6)
    assert not audit(out)['findings'] and audit(out)['joined_links']==2
    w['corner_radius_ratio']=1.1
    with pytest.raises(ValueError,match='accordion dimensions'):validate(b)
    w['corner_radius_ratio']=ratio;s['tuning']['corner_radius_ratio']=.5
    with pytest.raises(ValueError,match='approved tuning window'):route_group(b,s)


@pytest.mark.parametrize('amplitude,separation,ratio,cells',[(.8,.8,1,3),(1,.8,1,2),(1,.8,.75,4)])
def test_continuous_train_has_uniform_pitch_and_no_added_lead(amplitude,separation,ratio,cells):
    from kicad_scene.track_geometry import arc_meander, accordion_train_dimensions
    r,span,extra=accordion_train_dimensions(amplitude,separation,ratio,cells)
    pieces=arc_meander([0,0],[1,0],1,amplitude,separation,ratio,cells)
    assert span==pytest.approx((2*cells-1)*separation+2*r)
    assert pieces[-1]['b']==pytest.approx([span,0],abs=1e-6)
    assert sum(map(track_length,pieces))-span==pytest.approx(extra,abs=2e-5)
    for a,b in zip(pieces,pieces[1:]):
        assert a['b']==b['a']
        assert track_tangent(a,False)==pytest.approx([-v for v in track_tangent(b)],abs=1e-5)
    top_flats=[p for p in pieces if 'mid' not in p and p['a'][1]==p['b'][1]==0]
    if abs(separation-2*r)<1e-9:
        assert not top_flats
        assert sum('mid' in p for p in pieces)==2*cells+1
    else:
        assert len(top_flats)==cells-1
        assert all(track_length(p)==pytest.approx(separation-2*r,abs=1e-6) for p in top_flats)
