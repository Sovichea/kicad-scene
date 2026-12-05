# acceptance and rollback

## Engineering practice

Fingerprint baseline and candidates; independently audit per-net connectivity, copper, hole/edge/keepout and placement checks, preserve unrelated objects, record known baseline defects separately. Compare immutable mechanical anchor poses, footprint identities, pad/drill positions and keepouts against the approved manual baseline. Reject unapproved changes even if all nets connect. Check declared objective without silently lowering hard constraints. Report failed/blocked trials, finite search limits and rollback. Use native ERC/DRC/parity after native edits; the experimental extracted geometry is not a native export. The engineering agent owns SI, PI, EMC, thermal and fabrication decisions.

## Inspection and acceptance

Record the relevant intent, baseline, actual trial geometry, measured constraints and independent checks. Reject undeclared scope changes or missing required evidence; mark blocked cases explicitly.

## Limits

Project-specific engineering requirements and actual tool capabilities govern acceptance. This reference describes geometric workflow, not a normative electrical specification.

## References

- [Optimizer workflow](../../SKILL.md)
- [Agent Skills specification](https://agentskills.io/specification)
