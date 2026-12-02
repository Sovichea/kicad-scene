"""Run both lane orders against measured V7 geometry and a constructed control."""
import copy,json
from pathlib import Path
from pair_transition import search
from test_pair_transition import fixture
D=Path(__file__).resolve().parent
b=json.loads((D/'v7_candidate.json').read_text());cfg=json.loads((D/'transition_intent.json').read_text());reports=[]
for sign in (1,-1):
    c=copy.deepcopy(cfg);c['lane_signs']=[sign,-sign];c['via_center_spacings_mm']=[sign*abs(x) for x in cfg['via_center_spacings_mm']];c['bank_x_staggers_mm']=[[0,.4,.8,1.2,1.6,2,2.4],[0,-.4,.4,-.8,.8]]
    candidate,r=search(b,c);r['lane_signs']=c['lane_signs'];reports.append(r)
    if r['status'].startswith('blocked') and candidate!=b:raise ValueError('rollback failed')
control,ci=fixture();result,r=search(control,ci)
report=dict(scope='Measured CT200h fixed-placement trial, plus explicitly constructed positive control. No actual board layer transition accepted.',actual=reports,constructed_control=r)
(D/'transition_report.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n');print(json.dumps(report,indent=2))
