"""Optional integration test using actual supplied corpus and Experiment C evidence.
Set REFERENCE_CATALOG and EXPERIMENT_C to run; never fetch over the network.
"""
import copy
import json
import os
from pathlib import Path
import pytest
from catalog_probe import probe
from kicad_scene_reference.catalog import Catalog
from kicad_scene_reference.pattern_validation import validate_series_endpoints

CAT = os.environ.get('REFERENCE_CATALOG')
EXP = os.environ.get('EXPERIMENT_C')
pytestmark = pytest.mark.skipif(not CAT or not EXP, reason='local catalog and Experiment C evidence required')
BOARD = 'antmicro-stm32h7-renode-reference-platform'
PATTERN = BOARD + ':bga_backside_decoupling:u1-3v3-gnd'
PACKAGE = '23b543153342a1899daababeb8791ca9e383296ad88991ecef4c2d99986260fd'
MAP = {'+3V3':'+3V3','GND':'GND'}


def args():
    root=Path(EXP)/'evidence/placement'
    return (CAT, BOARD, PATTERN, root/'C-seed-geometry.json', root/'placed-poses.json', 'U1', MAP, PACKAGE)


def test_real_reference_is_advisory_and_repeatable():
    a=probe(*args());b=probe(*args())
    assert a == b
    assert a['status']=='advisory_only'
    assert a['compatibility']['physical_pins_matched']==265
    assert a['compatibility']['max_position_error_mm'] <= .002
    assert a['compatibility']['power_pin_associations_matched']==27
    assert len(a['inspection_hints'])==27
    assert sum(h['inspect_side']=='B' for h in a['inspection_hints'])==24


def test_wrong_package_rejected():
    with pytest.raises(ValueError,match='pinned'):
        probe(*args()[:-1], '0'*64)


def test_wrong_power_net_rejected():
    with pytest.raises(ValueError,match='power pin mismatch'):
        probe(*args()[:-2], {'+3V3':'+5V','GND':'GND'}, PACKAGE)


def test_shifted_pad_rejected(tmp_path):
    a=list(args());geom=json.loads(a[3].read_text());p=next(p for p in geom['pads'] if p['part']=='U1');p['at'][0]+=.01
    f=tmp_path/'geometry.json';f.write_text(json.dumps(geom));a[3]=f
    with pytest.raises(ValueError,match='geometry does not match'):
        probe(*a)


def test_old_catalog_bad_series_pattern_rejected():
    c=Catalog(CAT); comps=c.placement(BOARD)['components']
    p=next(p for p in c.patterns(BOARD,kind='series_termination') if validate_series_endpoints(p,comps))
    a=list(args());a[2]=p['id']
    with pytest.raises(ValueError,match='semantic validation failed'):
        probe(*a)
