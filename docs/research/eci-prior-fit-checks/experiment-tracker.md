# Experiment Tracker

This tracker covers the registered W1–W6 and B4–B6 work and the later exploratory BSEL analysis. The original rules remain in [experiment-plan.md](experiment-plan.md), [decision-gates.md](decision-gates.md) and the JSON files. Links point to results on this branch. Some later artifacts and large posterior draws remain local, so a linked summary is not a complete public replay package.

| Run ID | Block ID | Gate ID | Purpose | Priority | Status | Owner | Dependency | Output artifact | Notes | Kind |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| R001 | W | G2 | W1 prior predictive checks | must-run | analyzed | analyst | | [prior predictive](results/W/W1/prior_predictive.json) | Completed; W1 sets no gate. | planned |
| R002 | W | G0 | W2 reproduction and equivalence | must-run | analyzed | analyst | | [reproduction](results/W/W2/reproduction.json) | Completed; full traces for all reported seeds are not on this branch. | planned |
| R003 | W | G1 | W3 simulation recovery and check power | must-run | analyzed | analyst | R002 | [calibration](results/W/W3/calibration.json) | 187 of 199 null fits converged; G1's interpretation check failed. W3 is not formal posterior SBC (M13). | planned |
| R004 | W | G3 | W4 predictive and structural checks | must-run | analyzed | analyst | R002, R003 | [C2 verdict](results/W/W4/verdict_C2.json) | Held-out observed-cell coverage coexists with structural misfit; G1's limitations qualify interpretation. | planned |
| R005 | W | G2 | W5 prior sensitivity | must-run | analyzed | analyst | R001, R002, R003 | [branch snapshot](results/W/W5/sensitivity.json) | Completed locally; the branch snapshot and [original verdict](results/W/W5/verdict_C1.json) precede a later local P3 retry. | planned |
| R006 | W | G7 | W6 model expansion | must-run | inconclusive | analyst | R001–R005 | [F5 fold 0](results/W/W6/F5_fold0.json) | Partially assessed; fold 0 did not converge and the complete five-fold F5 comparison is unresolved. Final summary and all draws are not on this branch. | planned |
| R007 | B4 | G4 | B4 cross-source coverage | must-run | analyzed | analyst | R002 | local transfer output | Assessed locally; transfer output and pair-level audit are not on this branch. Different sources can relay the same upstream result. | planned |
| R008 | B5 | G5 | B5 EEE-only refit | nice-to-have | blocked | analyst | R007 | planned refit | EEE-only matched data did not satisfy the original inclusion and anchor preconditions. | planned |
| R009 | B6 | G6 | B6 data-handling sensitivity | nice-to-have | planned | analyst | R005 | planned sweep | The sweep has not been completed. | planned |
| R010 | BSEL | | Public ECI benchmark deletion | nice-to-have | analyzed | analyst | R005 | [design](results/W/BSEL/design.json), [summary](results/W/BSEL/summary.md) | Exploratory: 57 single deletions, five targeted groups, 20 random baskets; two original-seed failures needed recorded new-seed retries. Eligibility changes complicate comparisons. | unplanned |

The [EEE benchmark-drop pilot](../consolidated-evidence-index.md#stage-d-robustness-model) is a separate planned study. Freeze a supported portfolio, model cohort, overlap map and decision rules before fitting; no EEE pilot result is claimed.
