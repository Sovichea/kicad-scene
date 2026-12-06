import json,sys
from pathlib import Path
r=json.loads(Path(sys.argv[1]).read_text())
print(json.dumps(r,indent=2))
if r["joined_links"]!=r["required_links"] or r["findings"] or r["baseline_pad_findings"] or r["fixed_overlap"]:
    raise SystemExit("PCB geometry acceptance failed")
