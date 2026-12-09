# Experiment checkpoint policy

Commit and push each completed checkpoint, including rejected or inconclusive experimental results. Keep changes on the experimental branch unless explicitly approved for promotion. Before marking a checkpoint complete:

1. Run the relevant acceptance gates, record results and limitations, and verify file hashes.
2. Record reproducible scripts, tests, input provenance, artifact checksums, and the engineering decision. Keep full native design bundles outside Git unless explicitly approved for publication. Never publish restricted vendor geometry or its derived artifacts.
3. Commit only intended changes with a concise lowercase conventional commit message. Use a non-force push and verify the remote branch head.
4. Record the commit, branch, test status and any remaining blockers. After human placement approval, continue through routing checkpoints without stopping to report or request routine stage approvals. Include checkpoint summaries in the consolidated completed-board report; escalate only material placement/requirement changes or genuine blockers. A failed acceptance gate must not be described as a passed checkpoint.

D1: double-sided local optimization. D2-local: front-side comparison; rejected by the full single-sided assembly gate. D3: double-sided paired ablation; no added benefit from catalog placement prior. E1–E3 are frozen exploratory electrical screening, with no full-board qualification. F1 is a rejected compact-radio transfer trial. Continue with catalog-informed agent-guided routing using [the routing plan](../generalization/ROUTE-PLANNING.md). Post-layout electrical verification remains separate.
