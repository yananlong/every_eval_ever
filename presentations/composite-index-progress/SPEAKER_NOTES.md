# Presenter notes (5:00)

## 1. Introduction — 0:20

This update concerns the composite index project and an audit of the Epoch Capabilities Index (ECI). The question is what one index can reliably summarise, and what the current modelling work has improved.

## 2. ECI and the audit — 0:45

ECI fits a Bayesian item-response model to benchmark scores, estimating one latent capability for each model and benchmark-specific difficulty, slope and noise. The pinned 13 November 2026 snapshot contains 2,879 scores, 256 models and 57 benchmarks. Five-fold cross-validation gave 89.8% coverage of 2,704 held-out scores within nominal 90% predictive intervals. This is a useful pooled predictive check, not a demonstration that the model's single latent factor captures all structure.

## 3. Structured residuals — 1:00

The baseline posterior-predictive figure compares observed discrepancy statistics with simulations from the fitted model. The observed correlation, curve-shape and lab-by-benchmark statistics fall outside the 187 converged simulated replicates, with an adjusted tail probability of 0.0053. The tests diagnose the joint model, so they do not prove that the number of latent dimensions alone caused the misfit. The W3/G1 interpretation gate records limited diagnostic power and convergence failures among simulations; the checks should be presented as a bounded stress test.

## 4. Prior sensitivity — 0:55

The blue and orange points compare the flat capability prior with, respectively, a normal prior and a hierarchical normal prior. Among the 42 models below ECI 100, their average shifts are +14.0 and +17.2 points; the largest P9 shift is +28.9. The 20 frontier models move at most 1.68 points across those priors. The right panel has its own vertical scale. The full planned sensitivity grid is not fully resolved, including a timed-out P3 arm. These results do not prove that a published score is wrong.

## 5. Tested model improvement — 1:00

The experimental F2 extension adds partially pooled developer-by-benchmark offsets. The recorded five-fold comparison gives a held-out expected log predictive density improvement of +167.1 over the baseline, with standard error 20.1; all five F2 folds converged. The blog's F2-specific simulation figure shows the lab-by-benchmark check passing, while shape and correlation remain flagged. The draft reports 115 of 120 F2 simulated fits converged, but the wider W6 comparison and replay are incomplete and a formal adoption or simulation-calibration gate is not established. Treat F2 as an improved experimental candidate, not an adequate replacement.

## 6. Progress and next step — 1:00

The work has reproduced the baseline, added posterior-predictive and sensitivity diagnostics, and tested an offset extension. The EEE composite remains a proposal. Next, define domain profiles and the evidence supporting each result, then evaluate candidate models on held-out and genuinely independent reports, including uncertainty and sensitivity to benchmark choices. A single scalar should be used only when validation supports it, with sparse evidence and untested assumptions visible.

## Source record

- [ECI blog draft, pinned revision](https://github.com/yananlong/evaleval.github.io/blob/07ca7cd14d0e242de77c9ac1404c0aa0f7733a72/_posts/2026-12-14-eci-prior-fit-checks.md), including the original interactive Figures 2 and 4.
- [Research study, pinned revision](https://github.com/yananlong/every_eval_ever/tree/8e236ee7ee70097e41fd15ed8a1710f9744b1cb5/docs/research/eci-prior-fit-checks), including `results/W/W6/interim_cmp.json` and the interpretation gates.
