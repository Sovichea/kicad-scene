from pathlib import Path
import importlib.util

spec = importlib.util.spec_from_file_location("verify_authoring_native", Path(__file__).resolve().parents[1] / "tools" / "verify_authoring_native.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def test_native_net_partition_comparison(tmp_path):
    path = tmp_path / "export.xml"
    intent = {"netlist": {"A": ["R1.1", "J1.1"], "B": ["R1.2", "J1.2"]},
              "no_connects": ["J1.3"]}
    path.write_text('<export><nets><net name="native_A"><node ref="R1" pin="1"/><node ref="J1" pin="1"/></net><net name="native_B"><node ref="R1" pin="2"/><node ref="J1" pin="2"/></net><net name="unconnected"><node ref="J1" pin="3"/></net></nets></export>')
    assert module.compare_xml(path, intent)["status"] == "pass"
    path.write_text('<export><nets><net name="short"><node ref="R1" pin="1"/><node ref="R1" pin="2"/><node ref="J1" pin="1"/><node ref="J1" pin="2"/></net></nets></export>')
    assert module.compare_xml(path, intent)["status"] == "mismatch"
