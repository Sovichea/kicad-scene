"""Focused acceptance tests for the experimental sheet discretization."""
import math
import numpy as np
import pytest
from shapely.geometry import box,LineString,MultiPolygon
from benchmarks import SIGMA,T,LENGTH,WIDTH,strip,annulus,gap,raster,barrel_coupon
from conformal_probe import discretize,electrode_nodes,probe,measure
from kicad_scene.pdn.geometry import _barrel_resistance_ohm

@pytest.mark.parametrize('angle',[0,30,45,90])
def test_narrow_strip(angle):
    g,a,b=strip(angle); expected=1000*LENGTH/(SIGMA*T/1000*WIDTH)
    r=probe(g,a,b,3)
    assert r['status']=='connected'
    assert r['resistance_mohm']==pytest.approx(expected,rel=.001)
    assert r['area_mm2']==pytest.approx(g.area,rel=1e-10)


def test_radial_spreading():
    g,a,b=annulus(); exact=1000*math.log(5)/(2*math.pi*SIGMA*T/1000)
    coarse=probe(g,a,b,2); fine=probe(g,a,b,3)
    assert abs(fine['resistance_mohm']-exact)<abs(coarse['resistance_mohm']-exact)
    assert fine['resistance_mohm']==pytest.approx(exact,rel=.01)


def test_gap_is_not_bridge():
    g,a,b=gap(); assert probe(g,a,b,2)['status']=='disconnected'
    # Existing implementation exhibits the regression at this specific phase.
    # This characterization is not a production acceptance assertion.
    assert raster(g,a,b,.25)['status']=='connected'


def test_missing_or_partial_contact_fails():
    g,a,b=strip(); sheet=discretize(g)
    for electrode in [LineString([(1.03,1.5),(1.03,1.6)]),LineString([a.coords[0],a.interpolate(.5,normalized=True).coords[0]])]:
        with pytest.raises(ValueError,match='electrode'):
            electrode_nodes(sheet,electrode)


def test_corner_contact_fails_closed():
    g=MultiPolygon([box(0,0,1,1),box(1,1,2,2)])
    with pytest.raises(ValueError,match='ambiguous'):
        discretize(g)


def test_mesh_budget_and_material():
    g,_,_=annulus()
    with pytest.raises(ValueError,match='budget'):discretize(g,refinement=7)
    with pytest.raises(ValueError,match='material'):discretize(g,sigma=0)


def test_via_barrel_and_radial_contacts():
    drill=.2032; length=1.6; plating=.025
    expected=(length/1000)/(SIGMA*math.pi*(((drill/2+plating)/1000)**2-((drill/2)/1000)**2))
    actual=_barrel_resistance_ohm(drill,length,SIGMA,plating)
    assert actual==pytest.approx(expected,rel=1e-12)
    exact=1000*expected+2000*math.log(5)/(2*math.pi*SIGMA*T/1000)
    result=barrel_coupon(3,actual)
    assert result['resistance_mohm']==pytest.approx(exact,rel=.002)
    assert result['terminal_imbalance_a']<1e-8
