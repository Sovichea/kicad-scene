"""Hard assembly-side constraints for candidate pose maps and reference hints.
The engineering agent supplies the policy; the catalog never supplies permission.
"""
import json, sys
from pathlib import Path

def violations(baseline, candidate, policy):
    mode=policy["mode"]
    if mode not in ("single-sided", "double-sided", "mixed", "fixed"):
        raise ValueError("unknown assembly mode")
    if mode in ("single-sided","mixed") and policy.get("side") not in ("F.Cu","B.Cu"):
        raise ValueError("explicit assembly side required")
    if set(candidate)!=set(baseline):
        raise ValueError("candidate reference set differs from baseline")
    exceptions=set(policy.get("exceptions",[]))
    if mode!="mixed" and exceptions: raise ValueError("exceptions require mixed policy")
    if exceptions-set(candidate): raise ValueError("unknown exception")
    errors=[]
    for ref, pose in sorted(candidate.items()):
        side=pose["layer"]
        if side not in ("F.Cu","B.Cu"): raise ValueError(f"{ref}: invalid side")
        allowed=(side==baseline[ref]["layer"] if mode=="fixed" else
                 side==policy["side"] or (mode=="mixed" and ref in exceptions) if mode in ("single-sided","mixed") else True)
        if not allowed:errors.append({"reference":ref,"side":side,"reason":mode})
    return errors

def compatible_hints(hints, allowed_side, value_fragment):
    if allowed_side not in ("F","B"):raise ValueError("explicit target side required")
    return [h for h in hints if h["inspect_side"]==allowed_side and value_fragment in h["source_value"]]

if __name__=="__main__":
    b,c,p=map(lambda x:json.loads(Path(x).read_text()),sys.argv[1:4])
    e=violations(b,c,p)
    print(json.dumps({"status":"fail" if e else "pass","violations":e},indent=2))
    sys.exit(bool(e))
