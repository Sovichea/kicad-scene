"""Submit one candidate to the coordinator-owned, fixed native-verifier mailbox."""
import argparse, hashlib, json, os, tempfile, time
from pathlib import Path

p=argparse.ArgumentParser(description=__doc__)
p.add_argument("candidate",type=Path)
p.add_argument("--inbox",type=Path,required=True)
p.add_argument("--reports",type=Path,required=True)
p.add_argument("--id",type=int,choices=range(1,17),required=True)
p.add_argument("--timeout",type=int,choices=range(1,121),default=50)
a=p.parse_args()
ticket=f"r{a.id:03}"
if a.candidate.stat().st_size > 12*1024*1024:
    p.error("candidate exceeds the verifier size limit")
b=a.candidate.read_bytes()
h=hashlib.sha256(b).hexdigest()
r=a.reports/(ticket+".json")
q=a.inbox/(ticket+".kicad_pcb")
if q.exists() or r.exists():
    p.error("ticket already used")
fd,n=tempfile.mkstemp(prefix=".request-",dir=a.inbox)
try:
    with os.fdopen(fd,"wb") as f:
        f.write(b)
    os.replace(n,q)
finally:
    if os.path.exists(n):
        os.unlink(n)
until=time.monotonic()+a.timeout
while time.monotonic()<until:
    try:
        e=json.loads(r.read_bytes())
    except FileNotFoundError:
        time.sleep(.2)
        continue
    if e.get("kind")!="rejected" and e.get("input_board_sha256")!=h:
        raise SystemExit("native evidence refers to a different board")
    compact={k:e[k] for k in ("kind","reason","input_board_sha256","unchanged_fixture",
                              "authored_objects","before","candidate","new_violations",
                              "mandatory_native_gate_pass") if k in e}
    compact["report"]=str(r)
    print(json.dumps(compact))
    raise SystemExit(2 if e.get("kind")=="rejected" else 0)
raise SystemExit("native verifier did not respond; do not claim native DRC passed")
