import os
from pathlib import Path
import tempfile
import unittest
from native_verify_broker import geometry, read_regular
B=b'(kicad_pcb (version 20260101) (net 1 "a") (footprint x (uuid 00ce7593-5d16-4d58-aba5-fe4372c3fd3d)))'
S=b'(segment (start 1 1) (end 2 2) (width .2) (layer "F.Cu") (net 1) (uuid cc3346fe-00da-4744-862b-89d102f558a5))'
Z=b'(zone (net 1) (net_name "a") (layer "B.Cu") (hatch edge .5) (connect_pads (clearance .2)) (min_thickness .2) (fill (thermal_gap .2) (thermal_bridge_width .3) (island_removal_mode 1) (island_removal_area_threshold 2)) (polygon (pts (xy 1 1) (xy 1 2) (xy 2 2))) (uuid 854afd18-128b-453b-811f-1ff43069dac0))'
def plus(x):
    return B[:-1]+b' '+x+B[-1:]

class Tests(unittest.TestCase):
    def test_identical(self):
        self.assertEqual(geometry(B,B),{})
    def test_supported_segment_and_zone(self):
        self.assertEqual(geometry(B,plus(S+b' '+Z)),{"segment":1,"zone":1})
    def test_reject_component_change(self):
        with self.assertRaises(ValueError):
            geometry(B,B.replace(b'footprint x',b'footprint z'))
    def test_reject_unapproved_nets(self):
        with self.assertRaises(ValueError):
            geometry(B,plus(S.replace(b'(net 1)',b'(net 4)')))
    def test_reject_nested_directive(self):
        with self.assertRaises(ValueError):
            geometry(B,plus(Z.replace(b'(fill ',b'(fill (property (file "/etc/passwd")) ')))
    def test_reject_rule_area(self):
        with self.assertRaises(ValueError):
            geometry(B,plus(Z.replace(b'(fill ',b'(keepout) (fill ')))
    def test_reject_duplicate_uuid(self):
        with self.assertRaises(ValueError):
            geometry(B,plus(S+b' '+S))
    def test_reject_removed_copper(self):
        with self.assertRaises(ValueError):
            geometry(plus(S),B)
    def test_reject_new_top_level_drc_waiver(self):
        with self.assertRaises(ValueError):
            geometry(B,plus(b'(drc_exclusion nope)'))
    def test_file_safety(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); f=p/'ok'; f.write_bytes(b'check')
            self.assertEqual(read_regular(f,10),b'check')
            with self.assertRaises(ValueError):
                read_regular(f,2)
            s=p/'sym';s.symlink_to(f)
            with self.assertRaises(ValueError):
                read_regular(s,10)
            h=p/'hard';os.link(f,h)
            with self.assertRaises(ValueError):
                read_regular(h,10)
            pipe=p/'pipe';os.mkfifo(pipe)
            with self.assertRaises(ValueError):
                read_regular(pipe,10)
