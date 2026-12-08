"""Independent native round-trip path checks for the six-layer BGA fixture."""
from pathlib import Path
from copy import deepcopy
import json,sys
from kicad_scene.routing.bga_layers import audit_bga_bundle
from kicad_scene.routing.geometry import audit
from kicad_scene.routing.placement import clean
from kicad_scene.routing.native_input import prepare_native
from benchmark_six_layer_bga import save


def run(p):
    b=prepare_native(p/'power-improved.kicad_pcb');base=json.loads((p/'baseline.json').read_text());reports=json.loads((p/'timing-reports.json').read_text());raw=json.loads((p/'power-improved.json').read_text());b['tuning_windows']=raw['tuning_windows'];ids={p['id']:(p['part'],p['pin'],p['net']) for p in base['pads']};native={(p['part'],p['pin'],p['net']):p['id'] for p in b['pads']};results={}
    for r in json.loads((p/'intents.json').read_text()):
        s=deepcopy(r['intent']);n=s['timing']['id'];rep=reports[n]
        if rep['status']!='accepted':continue
        for a in s['timing']['pairs']:
            for m in a['group']['members']:
                for side in ('from','to'):m[side]=native[ids[m[side]]]
        a=audit_bga_bundle(b,s,rep['target_length_mm'],expected_vias=rep['via_count_per_signal']);results[n]=a;print(n,a['status'],a['violations'],a['inter_skew_mm'],a['max_intra_skew_mm'])
        assert a['status']=='accepted',a
    save(p,'native-timing-audits',results);a=audit(b);assert clean(a),a['findings'];print('joined links',a['joined_links'],'/',a['required_links'])

if __name__=='__main__':run(Path(sys.argv[1]))
