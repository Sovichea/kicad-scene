from assembly_policy import violations, compatible_hints
import pytest

base={"C1":{"layer":"F.Cu"},"C2":{"layer":"B.Cu"}}
front={"C1":{"layer":"F.Cu"},"C2":{"layer":"F.Cu"}}

def test_single_sided():
    assert [e["reference"] for e in violations(base,base,{"mode":"single-sided","side":"F.Cu"})]==["C2"]
    assert violations(base,front,{"mode":"single-sided","side":"F.Cu"})==[]

def test_fixed():
    assert violations(base,base,{"mode":"fixed"})==[]
    assert [e["reference"] for e in violations(base,front,{"mode":"fixed"})]==["C2"]

def test_double_and_mixed():
    assert violations(base,base,{"mode":"double-sided"})==[]
    assert violations(base,base,{"mode":"mixed","side":"F.Cu","exceptions":["C2"]})==[]

def test_fail_closed():
    for p in ({},{"mode":"single-sided"},{"mode":"unknown"},{"mode":"single-sided","side":"F.Cu","exceptions":["C2"]}):
        with pytest.raises((ValueError,KeyError)):
            violations(base,base,p)

def test_reference_filter():
    hints=[{"inspect_side":"B","source_value":"C_100n"},{"inspect_side":"F","source_value":"C_4u7"}]
    assert compatible_hints(hints,"F","100n")==[]
    assert len(compatible_hints(hints,"B","100n"))==1
