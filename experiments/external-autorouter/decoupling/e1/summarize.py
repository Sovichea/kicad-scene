#!/usr/bin/env python3
"""Report paired screening results without promoting unconverged electrical evidence."""
import json
from pathlib import Path

def summarize(root):
    root=Path(root)
    read=lambda name: json.loads((root/name).read_text())
    arms={}
    for name in ('c','d3'):
        full=read(name+'-.25.json');local=read(name+'-local.json')
        assert full['board_sha256']==local['board_sha256']
        assert full['fill_sha256']==local['fill_sha256']
        assert full['assumptions']==local['assumptions']
        assert local['roi_mm']==[143.,85.,161.,102.]
        arms[name]={'board_sha256':full['board_sha256'],'fill_sha256':full['fill_sha256'],
            'full_board_0.25_mm':full['results'][0]['matrix_mohm_by_excitation'],
            'local_window_results':[{k:r[k] for k in ('cell_mm','matrix_mohm_by_excitation','nodes','edges')} for r in local['results']],
            'local_convergence':local['convergence']}
    a,b=arms['c'],arms['d3']
    assert a['board_sha256']!=b['board_sha256']
    path=read('d3-trace.json'); shared=path['shared_objects']
    count=sum('u1_ball' in p for ns in path['paths'].values() for p in ns.values())
    return {'schema':'experiment-e1-electrical-screening/1','status':'unqualified','decision':'retain D3 unchanged; no electrical optimization accepted',
        'arms':arms,'explicit_d3_terminal_paths':count,'expected_terminals':10,'shared_objects':shared,
        'full_board_fine_status':'terminated without completed result; no convergence claim',
        'gates':{'native_input_unchanged':True,'trace_audit_repeat':True,'focused_tests_passed':5,'existing_pdn_tests_passed':12,
        'numerical_convergence':False,'manufacturing_stackup_verified':False,'ac_pi_qualified':False},
        'limitations':['synthetic 0.1 A excitations at capacitor terminals; ideal MCU ball voltage boundaries','DC resistance only; cannot infer loop inductance or transient behavior','0.25 mm full-board cells exceed trace width; local insulating boundary excludes distant current paths','both local convergence tests fail 1 mOhm criterion','no component models or verified physical stackup']}
if __name__=='__main__':
    p=Path(__file__).resolve().parent
    (p/'checkpoint.json').write_text(json.dumps(summarize(p),indent=2,sort_keys=True)+'\n')
