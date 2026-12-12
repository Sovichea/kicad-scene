import copy
import json
import pytest

from kicad_scene.pcb_corrections import capture_pcb_corrections, replay_pcb_corrections
from test_native_routing_input import _native


def test_exact_scoped_native_pcb_replay(tmp_path):
    before=_native(tmp_path).read_text()
    after=before.replace('(at 2 2)', '(at 2 3)',1).replace('\n','\r\n')
    args=dict(intent_revision="approved-m3",constraints_fingerprint="rules")
    record=capture_pcb_corrections(before,after,allowed_parts=["R1"],**args)
    assert record["changes"]["modified_parts"]==["R1"]
    assert replay_pcb_corrections(before,json.loads(json.dumps(record)),**args)==after
    with pytest.raises(ValueError,match="stale"):
        replay_pcb_corrections(before,record,**{**args,"constraints_fingerprint":"changed"})
    with pytest.raises(ValueError,match="stale"):
        replay_pcb_corrections(before+"\n",record,**args)
    corrupted=copy.deepcopy(record)
    corrupted["chunks"][0]={"text":"bad"}
    with pytest.raises(ValueError,match="hash mismatch"):
        replay_pcb_corrections(before,corrupted,**args)


@pytest.mark.parametrize("defect",["unapproved_pose","pad_net","pad_size","outline","settings","copper"])
def test_reject_unscoped_or_electrical_changes(tmp_path,defect):
    before=_native(tmp_path).read_text()
    changes={
        "unapproved_pose":("(at 10 2)","(at 10 3)"),
        "pad_net":('(net 1 "A") )','(net 2 "B") )'),
        "pad_size":("(size 0.5 0.5)","(size 0.6 0.5)"),
        "outline":("(end 20 20)","(end 21 20)"),
        "settings":("(pad_to_mask_clearance 0)","(pad_to_mask_clearance 0.1)"),
    }
    if defect=="copper":
        after=before[:-1]+'(segment (start 2 2) (end 10 2) (width 0.2) (layer "F.Cu") (net 1)))'
    else:
        a,b=changes[defect];after=before.replace(a,b,1)
    assert before!=after
    with pytest.raises(ValueError):
        capture_pcb_corrections(before,after,intent_revision="m3",constraints_fingerprint="rules",allowed_parts=["R1"])


def test_explicit_copper_scope(tmp_path):
    before=_native(tmp_path).read_text()
    after=before[:-1]+'(segment (start 2 2) (end 10 2) (width 0.2) (layer "F.Cu") (net 1)))'
    args=dict(intent_revision="m4",constraints_fingerprint="rules")
    r=capture_pcb_corrections(before,after,allowed_nets=["A"],**args)
    assert r["changes"]["modified_nets"]==["A"]
    assert replay_pcb_corrections(before,r,**args)==after
