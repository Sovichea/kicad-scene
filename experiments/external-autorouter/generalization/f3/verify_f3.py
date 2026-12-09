"""Reuse the F2 acceptance gate, enable In2 and preserve all other fill geometry."""
import sys
from pathlib import Path
from verify_group import audit,write
if __name__=='__main__':
 args=list(map(Path,sys.argv[1:]));r=audit(*args[:-1],layer='In2.Cu',preserve_other_fills=True);write(args[-1],r);print('gate',r['gate_passed'],'counts',r['native_counts']);raise SystemExit(0 if r['gate_passed'] else 2)
