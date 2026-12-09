#!/usr/bin/env python3
"""Two-port DC copper access probe. Not an operating PDN or AC model.
Uses existing native filled-copper mesh and solver; synthetic test currents.
"""
import argparse, copy, json
from pathlib import Path
from shapely.geometry import box, Point
from kicad_scene.pdn import (load_board, validate_intent, build_mesh, solve_mesh,
    board_fingerprint, fill_fingerprint)

PORTS = {'C16': ('C17','C13'), 'C19': ('E11','C13')}
CURRENT_A = 0.1

def intent_for(layers, cell, thickness=.035, plating=.025):
    if len(layers)!=6: raise ValueError('expected six copper layers')
    sources = [{'id':f'clamp-{ref}', 'ref':'U1','pin':p,'ground_ref':'U1','ground_pin':g,
               'voltage_v':3.3,'status':'provisional','provenance':'ideal test boundary; D3 verified local escape ball, not an operating source'}
              for ref,(p,g) in PORTS.items()]
    loads = [{'id':ref,'ref':ref,'pin':'1','ground_ref':ref,'ground_pin':'2','current_a':CURRENT_A,
              'max_drop_mv':1000.,'status':'provisional','provenance':'synthetic test current, not MCU or capacitor DC current; placeholder budget not acceptance'} for ref in PORTS]
    return {'schema':'kicad-scene-pdn-intent/1','temperature_c':20.,
        'material':{'copper_conductivity_s_per_m':58e6,'temperature_coefficient_per_c':.00393,'plating_thickness_mm':plating},
        'stackup':{'copper_thickness_mm':dict.fromkeys(layers,thickness), 'layer_z_mm':{l:1.6*i/5 for i,l in enumerate(layers)}},
        'mesh':{'cell_mm':cell,'samples_per_cell':4,'convergence_cell_mm':cell/2,'convergence_tolerance_mv':.1},
        'scenarios':[{'id':'shared-return-probe','rails':[{'id':'local-3v3','net':'+3V3','ground_net':'GND','nominal_v':3.3,'sources':sources,'loads':loads}]}]}

def probe(boardpath, cells, thickness, plating, out, roi=None):
    board,path,_,fills,warnings=load_board(boardpath,refill=False)
    before=board_fingerprint(path)
    if not fills or any(not z.keepout and z.net in ('+3V3','GND') and z.id not in fills for z in board.zones):
        raise ValueError('missing native stored power/return fill')
    if roi is not None:
        # Optional local-window sensitivity test. Insulating boundary at the
        # crop; never treat as a full-board result. Preserve source file.
        window=box(*roi)
        if not board.outline.covers(window): raise ValueError('window not inside native outline')
        board=copy.copy(board)
        board.outline=window
        board.pads=[p for p in board.pads if window.covers(Point(p.at))]
        board.vias=[v for v in board.vias if window.covers(Point(v.at))]
    results=[]
    for cell in cells:
        raw=intent_for(list(board.copper_layers),cell,thickness,plating)
        intent,w=validate_intent(raw,board); scenario=intent['scenarios'][0]
        mesh=build_mesh(board,fills,intent,scenario)
        matrix={}; diagnostics={}
        for exc in PORTS:
            m=copy.copy(mesh);m.warnings=list(mesh.warnings);m.terminals=copy.deepcopy(mesh.terminals)
            for t in m.terminals:
                if t['role']=='load': t['current_a']=CURRENT_A if t['id']==exc else 0.
            result=solve_mesh(m,intent,scenario);s=result['summary']
            matrix[exc]={row['id']:row['drop_mv']/CURRENT_A for row in s['loads']}
            diagnostics[exc]={'residual_a':s['solver_residual_max'],'power_balance_error_w':s['power_balance_error_w'],'isolated_nodes':s['isolated_node_count'],'warnings':result['warnings']}
            if s['solver_residual_max']>1e-6 or abs(s['power_balance_error_w'])>1e-6: raise ValueError('solver balance check failed')
        if abs(matrix['C16']['C19']-matrix['C19']['C16'])>0.01: raise ValueError('reciprocity failed')
        results.append({'cell_mm':cell,'nodes':mesh.node_count,'edges':len(mesh.edge_i),'matrix_mohm_by_excitation':matrix,'diagnostics':diagnostics})
        print(json.dumps(results[-1],sort_keys=True),flush=True)
    assert board_fingerprint(path)==before
    data={'schema':'experimental-dc-access-probe/1','board_sha256':before,'fill_sha256':fill_fingerprint(fills),'native_stackup':board.stackup,'roi_mm':roi,'assumptions':{'copper_mm':thickness,'plating_mm':plating,'layer_z_mm':raw['stackup']['layer_z_mm'],'temperature_c':20.,'test_current_a':CURRENT_A,'ports':PORTS,'core_solver':'kicad-scene-dc-mesh/1','boundary':'both designated MCU power balls ideal 3.3 V and shared C13 ideal 0 V; capacitor terminals tested as synthetic loads; actual planes and native copper included'},'results':results,'warnings':warnings+w,'limitations':['DC transfer resistance only, not loop inductance or capacitor performance','stackup and plating are assumed, not manufacturing data','fixed voltage boundaries are artificial; not operating PDN','no board edits or acceptance of PI'] + (['local window has insulating crop boundary; pads/vias with centers outside excluded; not a full board result'] if roi is not None else [])}
    if len(results)>1:
        a,b=results[-2:];delta={i:{j:abs(a['matrix_mohm_by_excitation'][i][j]-b['matrix_mohm_by_excitation'][i][j]) for j in PORTS} for i in PORTS}
        data['convergence']={'absolute_tolerance_mohm':1.,'delta_mohm':delta,'converged':max(v for r in delta.values() for v in r.values())<=1.}
    Path(out).write_text(json.dumps(data,indent=2,sort_keys=True)+'\n')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('board');p.add_argument('out');p.add_argument('--cells',nargs='+',type=float,default=[.25,.125]);p.add_argument('--thickness',type=float,default=.035);p.add_argument('--plating',type=float,default=.025);p.add_argument('--roi',nargs=4,type=float,help='optional local sensitivity window x0 y0 x1 y1');a=p.parse_args();probe(a.board,a.cells,a.thickness,a.plating,a.out,a.roi)
