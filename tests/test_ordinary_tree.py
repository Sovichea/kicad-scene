from copy import deepcopy
from test_bga_layers import fixture
from kicad_scene.routing.geometry import audit, digest
from kicad_scene.routing.ordinary_tree import route_ordinary_tree
from kicad_scene.routing.transaction import route_two_terminal


def ordinary_fixture():
    b, _ = fixture()
    b['nets'].append('ORD')
    for i, (x, y) in enumerate(((2, 2), (4, 2), (9, 2))):
        p = f'O{i}'; at = [x, y]
        b['parts'].append({'id':p,'origin':at,'fixed':True,'envelope':{'kind':'rect','bounds':[x-.2,y-.2,x+.2,y+.2]}})
        b['pads'].append({'id':p+':1','part':p,'pin':'1','at':at,'net':'ORD','shape':{'kind':'circle','at':at,'diameter':.38},'layers':['F.Cu'],'drill_mm':0,'plated':False})
    q = {'schema':'pcb-route-branch/1','baseline_digest':digest(b),'net':'ORD','active_layers':['F.Cu'],'protected_layers':[],'protected_nets':['GND'],'width_mm':.1,'grid_mm':.1,'max_length_mm':20.,'via_diameter_mm':.48,'via_drill_mm':.25,'max_vias':0,'max_cells':50000,'region_mm':[.2,.2,12.,4.],'costs':{'layer_weights':[1.],'via':5.,'secondary_via_extra':1.,'bend':.3,'extra_turn':1.}}
    return b,q


def test_alternative_branch_search_real_copper():
    b,q=ordinary_fixture(); original=deepcopy(b)
    def route(base, intent):
        if intent['terminals']==['O0:1','O1:1'] and not base['tracks']:
            return base,{'status':'blocked','reason':'simulated first branch budget exhaustion'}
        return route_two_terminal(base,intent)
    c,r=route_ordinary_tree(b,q,branch_router=route)
    assert r['status']=='accepted',r
    assert r['attempts'][0]['status']=='blocked' and len(r['attempts'])>1
    assert b==original and audit(c)['nets']['ORD']['components']==1 and not audit(c)['findings']


def test_tree_failure_rolls_back_partial_branch():
    b,q=ordinary_fixture();original=deepcopy(b)
    def route(base,intent):
        if base['tracks']:return base,{'status':'blocked','reason':'second branch budget exhaustion'}
        return route_two_terminal(base,intent)
    c,r=route_ordinary_tree(b,q,max_trials=2,branch_router=route)
    assert r['status']=='blocked' and r['budget_exhausted'] and r['attempts'][0]['status']=='accepted'
    assert c==original and b==original and audit(c)['joined_links']==0
