# routing negotiation

## Engineering practice

Try legal paths on permitted layers with configurable costs. Use one reviewed checkpoint at a time: compare actual candidate geometry, via access and remaining ratsnest vectors; revise from the unchanged parent when needed. A legal route is not automatically an engineering-approved route. Preserve a checkpoint history and do not choose the next connection until review is complete. For the current four-layer experiment, outer costs are equal, In2 higher and In1 protected. On blockage, identify candidate obstacles, authorize specific local spur or two-terminal-net rebuilds, work on a copy, reroute the target then restore displaced copper. Evaluate bounded alternatives and roll back failed candidates. Never remove an entire shared net casually. Current V9 has explicit trial lists, not automatic blocker discovery, generic branching repair or global optimization.

## Inspection and acceptance

Record the relevant intent, baseline, actual trial geometry, measured constraints and independent checks. Reject undeclared scope changes or missing required evidence; mark blocked cases explicitly.

## Limits

Project-specific engineering requirements and actual tool capabilities govern acceptance. This reference describes geometric workflow, not a normative electrical specification.

## References

- [Optimizer workflow](../../SKILL.md)
- [Agent Skills specification](https://agentskills.io/specification)

## V10 refinement and stopping

When the optional V10 adapter is available, inspect `refinement_intent.json` and `V10.md`. Authorize exact two-terminal front-SMD nets, width, terminal identities, crop, layer permissions, baseline digest and bounded cost alternatives. Every unlisted net stays protected. Compare candidates using the same scoring policy rather than whichever search weight produced them; require explicit agent approval for any metric regression. The implemented strict dominance policy permits no increase in length, via count or bends. It is a provisional policy, not a universal electrical constraint. Independently audit geometry and connectivity, retain baseline if a search fails, and report the search budget and rejected alternatives. A previous V10 trial produced only 0.10 mm of improvement in 24 trials. Stop that tuning loop and prioritize generality and native verification. Never infer electrical, EMC or fabrication acceptance from this score.
