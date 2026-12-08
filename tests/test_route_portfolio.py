from kicad_scene.routing.route_portfolio import select_routes
from test_bga_layers import fixture


def test_route_portfolio_replaces_route_to_preserve_and_add_unit():
    b,_=fixture()
    def option(unit,identifier,y,reference=False):
        return dict(unit=unit,joined=1,reference=reference,tracks=[dict(id=identifier,net=unit,layer='B.Cu',a=[3.,y],b=[8.,y],width_mm=.15)],vias=[],tuning_windows=[])
    options=[option('D0','a',5.,True),option('D0','b',6.),option('D1','c',5.)]
    ids,r=select_routes(b,dict(tracks=[],vias=[],tuning_windows=[]),options,{'D0'})
    assert ids==[1,2] and r['selected_joined']==2 and r['conflicts']==1
    ids,r=select_routes(b,dict(tracks=[],vias=[],tuning_windows=[]),options,{'D0'},exclude=[ids])
    assert ids==[0] and r['selected_joined']==1


def test_fixed_through_via_blocks_route_option():
    b,_=fixture()
    fixed=dict(tracks=[],vias=[dict(id='fixed',net='GND',at=[5.,5.],diameter_mm=.48,drill_mm=.25,layers=b['layers'])],tuning_windows=[])
    option=dict(unit='D0',joined=1,tracks=[dict(id='a',net='D0',layer='B.Cu',a=[3.,5.],b=[8.,5.],width_mm=.15)],vias=[],tuning_windows=[])
    ids,r=select_routes(b,fixed,[option],{'D0'})
    assert not ids and r['status']=='blocked' and r['fixed_conflicts']==1
