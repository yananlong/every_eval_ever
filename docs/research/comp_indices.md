# Composite capability indices: research status and next experiments

**Updated 28 December 2026.** This report covers the EEE composite-index work on pinned snapshots. The latest inventory in this report is from 19 December; the current fit and calibration status snapshot below was read at 20:34 UTC on 28 December. Results are exploratory unless explicitly stated otherwise.

**Main finding.** More observed scores improved reconstruction of Epoch’s index in the nested pilot. In the converged endpoint-likelihood pilot, 24 selected fits covered all five folds; benchmark-specific adjustment (L3) led each fold and gained 27.85 ELPD over L1. The new boundary refits give L0 a max-T adjusted T6 p-value of 0.033 at 180 converged refits, while L1 and L3 remain interim at 72 and 111 of 199. A flexible-curve arm adds a provisional 80.64 ELPD over L3, but one fold misses the sampling gate. These results support follow-up observation models, not a validated composite index. Neither domain study found enough comparable measurements for its proposed ranking. The next decision is whether a refreshed EEE crosswalk can support a fair comparison of a simple family-balanced average, a latent scalar and a capability profile.

## Goal and research questions

Build an open, reproducible composite capability index using Every Eval Ever (EEE): a useful **scalar summary and a multidimensional capability profile**, each accompanied by its evidence coverage, uncertainty and sensitivity to modeling choices. Epoch's Capabilities Index (ECI), Artificial Analysis and the frontier labs' indices are important comparators, not the project destination. A credible contribution must show when an EEE-based index improves decisions or measurement and when available data warrant a qualified result or abstention.

Five questions guide the work.

1. **Construct and coverage:** What capabilities can the available benchmark evidence actually support, and when does a scalar hide important differences between domains or tasks?
2. **Evidence quality and dependence:** How do provenance, protocols, overlapping benchmark versions, copied reports and repeated items affect an index? Can these effects be estimated from the available overlaps?
3. **Benchmark selection and change over time:** How do index values, comparisons and conclusions change under defensible benchmark choices, saturation treatment, weights and anchor or bridge choices?
4. **Missing evidence:** How do index estimates and predictions change as a controlled fraction of observed benchmark scores is revealed? Does independent EEE evidence or additional response information improve them, relative to methods with the same information?
5. **Practical value:** Are the resulting profiles, uncertainty and sensitivity reports calibrated and useful for real comparison or evidence-acquisition decisions?

The [mathematical specification](#mathematical-specification-and-interpretation) gives the likelihood, estimands, sampling calculations, screening rules and forecasting procedures. The existing [composite-index proposal](consolidated-evidence-index.md), [literature evidence map](consolidated-evidence-index-literature.md), and [ECI experiment plan](eci-prior-fit-checks/experiment-plan.md) retain their detailed protocols and primary-source references. This report is the current synthesis; if a historical statement elsewhere conflicts with the status below, check the dated artifacts and analysis population before reusing it.

## Current data and what has been analyzed

| Dataset or artifact | Pinned state | What the state supports |
| --- | --- | --- |
| Epoch research panel | November 2026 archive: 2,879 processed scores, 256 model groups and 57 benchmark versions; SHA-256 `9d728f9f8635069812530a157aef7a6cec935fffc93f33d3031bad5c6888b1d5` | The ECI fit, benchmark-drop, evidence-budget, PKPS and feasibility results below use this selected panel unless another snapshot is named. |
| Epoch refresh | Downloaded 16 December: 3,123 scores, 271 models and 58 active benchmarks; SHA-256 `2a27e85b68ccf71e7ea4a15419e8c897a129acde71dafcb9340cbbe2f88dd5a7` | The saturation/eligibility screen and ceiling audit below use this snapshot. |
| Latest Epoch inventory | Downloaded 19 December: 3,179 scores, 273 models and 59 active benchmarks; SHA-256 `cff363ddb2e2299be452f805e0d875b316a47d4217964417bfa5d1fc6f111df3` | The processed panel adds 56 model–benchmark name pairs and one benchmark, MazeBench, relative to the 16 December download. Existing fits and saturation counts have **not** been rerun on it. |
| EEE datastore | Public `main` revision [`1b7145887a18384f65c609436b6177a0bc466995`](https://huggingface.co/datasets/evaleval/EEE_datastore/tree/1b7145887a18384f65c609436b6177a0bc466995), observed 19 December; its 06:09 UTC [flat manifest](https://huggingface.co/datasets/evaleval/EEE_datastore/blob/1b7145887a18384f65c609436b6177a0bc466995/flat/latest_manifest.json) reports 178,267 aggregate files, 1,246 instance files and 175 benchmark indexes | An inventory count, not a count of protocol-compatible scores or independent observations. Earlier EEE crosswalks have **not** been refreshed to this revision. |
| Epoch implementation | Public [`eci-public` commit `e04929ab`](https://github.com/epoch-research/eci-public/tree/e04929ab751531e558b1a61e86f436487c710ef8), checked 19 December | The public Bayesian implementation inspected in the ceiling audit. The [ECI changelog](https://epoch.ai/data/eci-documentation/changelog) says the general ECI switched to Bayesian inference in November; its domain indices had not yet been refit with that method. |

The December 19 Epoch ZIP and EEE manifest are preserved locally in `eci_work/epoch_latest_20261219/`. The local `eci_work/` tree is excluded from Git, so these files and the other local artifacts identified below are not automatically available on a GitHub branch. The [Epoch download](https://epoch.ai/data/benchmark_data.zip) changes over time; use the recorded checksum to distinguish a later download. Counts of model groups are not counts of independently controlled deployments, and counts of benchmark keys are not automatically comparable benchmark families.

## What the ECI studies established

### Prediction, model fit and alternatives

On the 2,879-cell panel, the reproduced public Bayesian ECI achieved **89.83% coverage for nominal 90% held-out score intervals** over 2,704 eligible results. Nonetheless, refit-calibrated checks rejected the fitted one-dimensional model on curve shape, benchmark-pair residual dependence and developer-by-benchmark residual extremes. The last check highlights an Anthropic/GPQA cell, but by itself does not identify the cause. Good pooled score prediction is not proof that a one-dimensional construct or latent-capability intervals are adequate. The study's simulation power and failed fits also limit what non-rejected checks mean. See the [ECI result summaries](eci-prior-fit-checks/results/W/), particularly the tracked [baseline fit](eci-prior-fit-checks/results/W/W2/summary.md), and local `eci_work/v11/runs/W/W4/verdict_C2.json`.

Adding developer-by-benchmark offsets, **F2**, improved five-fold expected log predictive density by **167.1 (SE 20.1)** over the baseline, with five converged folds. It removed the particular developer-by-benchmark rejection but did not remove the curve-shape or residual-dependence rejections. A more elaborate developer-plus-family model, G3, also left those checks unresolved; its reported five-fold comparison includes a nonconverged fold, so the complete-fold subset should be read separately. The ceiling-asymptote candidate **F3** failed badly in its recorded fit; it is not a two-dimensional developer-offset model. For the per-model-noise candidate **F5**, fold 0 ended with seven divergences and only 29 of 30 planned simulation-based calibration replicates were available. Disregard the historical adoption flag. The four successful folds alone cannot establish the five-fold result. These are partial investigations, not a validated replacement index. Local evidence: `eci_work/v11/runs/W/W6/expansion.json`, `eci_work/v11/runs/W/W7/SUMMARY.md`, and `eci_work/team-luna/public-eci/f5_results_audit.md`.

The EEE substitution experiment replaced selected Epoch cells with crosswalked EEE values while retaining the rest of the Epoch panel. It is a **sensitivity analysis**, not an independent EEE-only replication: the source labels, version compatibility, score selection and shared upstream lineage are not fully resolved. In the original 688-cell substitution, the top-ten set remained the same; shifts were larger for some less-measured models. A later GPQA audit found important protocol and shared-item concerns, so the change in a developer-by-benchmark check cannot be attributed confidently to evaluator provenance. The tracked [EEE results](eci-prior-fit-checks/results/EEE/SUMMARY.md) preserve the original experiment; its earlier “independent” source classification should not be read as the later, stricter finding of independent, protocol-matched runs.

### December structural repair pilot on the November panel

The pilot tested five specifications on the frozen 2,879-cell November panel. Each shares a beta likelihood on clipped scores, benchmark-specific intercepts, positive slopes and precision, and a regularized developer-by-benchmark term. The **scalar** arm supplies the control for this experiment. The **domain** arm adds model-specific deviations by primary subject domain where at least two benchmarks share that domain. The **testlet** arm adds model-by-testlet residuals to the domain arm for nine draft benchmark groupings. Multi-benchmark testlets can have signed loadings. The **curved** arm instead gives each benchmark a flexible monotone link on the domain arm's ability scale. The **combined** arm includes both changes. Historical **F0** remains a reference and differs from the pilot control in priors, parameterization and developer offsets. See the [fit specification](eci-prior-fit-checks/code/runs/repair_pilot.py).

The full-panel summaries use 400 evenly thinned posterior draws and the original T1–T7 statistics. T1 measures binned residual structure after sorting models by general ability. The pilot also sorts by domain-adjusted ability. T2 aggregates residual correlations over 445 benchmark pairs with at least 15 shared models. Its three subgroups contain 16 pairs assigned to the same testlet, 41 other pairs that share an eligible domain and 388 remaining pairs. Using these statistics as rejection tests would require calibration by simulation and refitting under each new specification.

The predictive comparison uses each fold's own training posterior and the 2,704 original W4 held-out cells. Log density uses all draws in the beta mixture. Mean absolute error is against the clipped score. Coverage uses the mixture CDF and reported interval widths use Monte Carlo quantiles. The scorer reproduces all seven archived F0 statistics and the denominator and log density of every archived F0 held-out row. Its exact mixture coverage for F0 is 89.76%. The historical 89.83% used simulated beta draws to estimate coverage. These folds measure interpolation within the diagnosis panel. The pilot used this panel to choose the model variants and testlet groupings, so the comparisons cannot confirm a repair on independent evidence.

Each attempt used four NUTS chains with 1,000 warmup iterations and 1,000 retained draws per chain. The target acceptance probability was 0.95. The convergence audit required rank-normalized split $\widehat R\le1.01$, bulk and 5% tail effective sample sizes of at least 400, finite diagnostics, and zero divergences or maximum-depth hits. All 30 fits failed the gate, including all 25 fold fits. The curved full-panel fit had zero divergences and maximum-depth hits, while 169 coordinates failed the $\widehat R$ or ESS thresholds. The combined full-panel fit recorded four divergences and 66 coordinate failures. The estimates below describe retained draws from the attempted runs. Fit-, parameter- and coordinate-level diagnostics are under `eci_work/repair_pilot/diagnostics/`.

| Arm | Held-out cells | ELPD | Difference vs F0 on those cells | MAE | 90% coverage | Mean 90% width |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| F0 | 2,704 | 3,278.0 | — | 0.0677 | 89.76% | 0.2776 |
| Scalar | 2,704 | 3,397.0 | +119.0 | 0.0650 | 90.57% | 0.2756 |
| Domain | 2,704 | 3,513.0 | +235.0 | 0.0630 | 90.83% | 0.2703 |
| Testlet | 2,704 | 3,637.0 | +359.0 | 0.0608 | 90.79% | 0.2637 |
| Curved | 2,704 | 3,719.7 | +441.7 | 0.0591 | 90.98% | 0.2548 |
| Combined | 2,704 | 3,811.4 | +533.4 | 0.0573 | 90.75% | 0.2467 |

On the matched targets, domain gained 116.0 ELPD over scalar, testlet gained 124.1 over domain and curved gained 206.8 over domain. The corresponding descriptive model-cluster standard errors were 27.8, 26.7 and 22.3. Combined gained 174.4 ELPD over testlet and 91.7 over curved, with model-cluster SEs of 21.2 and 23.3.

The domain arm reduced overall T2 from 2.45 to 2.04 relative to scalar. Same-testlet T2 fell from 13.82 to 6.97, while other same-domain T2 rose from 1.17 to 3.18. Mean T1 was 3.07 using general ability and 3.41 using domain-adjusted ability. Adding testlets to the domain arm lowered overall T2 to 1.95 and raised same-testlet T2 to 13.91. The ARC-AGI and ARC-AGI-2 residual correlation went from −0.16 to −0.66, while GSM8K and HellaSwag moved from −0.47 to +0.12. The ARC pair's shared testlet term has equal positive loadings and cannot directly represent a negative association.

The curved arm's T1 fell to 1.69 with general ordering and 2.10 with domain ordering. Relative to the domain arm, its general-ordered benchmark statistic fell from 7.54 to 0.86 for GPQA diamond and from 14.70 to 9.73 for OTIS. Same-testlet T2 fell to 4.13 and other same-domain T2 stayed near 3.2. The combined arm further lowered T1 to 1.39 and 1.69, respectively. Its overall T2 of 1.98 exceeded both testlet (1.95) and curved (1.83). Its same-testlet T2 of 12.32 was closer to testlet (13.91) than curved (4.13). The ARC pair still had residual correlation −0.56 in the combined arm.

Boundary-mass discrepancy T6 was 11.56 in F0 and rose to 34.14, 39.84, 53.57, 88.35 and 91.19 across the scalar, domain, testlet, curved and combined arms. The highest held-out ELPD in the retained draws came with the largest boundary discrepancy. These estimates came from nonconverged pilot fits; the later own-model boundary calibration covers likelihood arms, not these five structural arms. Candidate-specific refit calibration and independently selected evaluation data are still needed to establish whether any structural change repairs the measurement model.

The [scoring runner](eci-prior-fit-checks/code/runs/repair_score.py) writes full-panel summaries, benchmark-level T1 values, signed correlations with benchmark names, fold summaries, paired ELPD differences, and row-level predictions under `eci_work/repair_pilot/score/`. The rerun below uses the local JAX environment, the archived F0 fits under `eci_work/v11/runs/W/`, and completed pilot fits under `eci_work/repair_pilot/`. Set `--fits` and `--out` for another fit directory and a separate set of results.

```bash
sudo -n docker exec -u 2001:2001 -w /home/every_eval_ever \
  -e JAX_PLATFORMS=cpu -e JAX_ENABLE_X64=1 -e OPENBLAS_NUM_THREADS=1 \
  -e OMP_NUM_THREADS=1 -e PYTHONDONTWRITEBYTECODE=1 tpu-jupyter \
  taskset -c 211-218 /home/yananlong/.local/bin/uv --no-cache run \
  --no-project --python /opt/venvs/jax/bin/python python \
  docs/research/eci-prior-fit-checks/code/runs/repair_score.py
```

### Controlled endpoint-likelihood experiment

The follow-up holds the domain structure, shared priors, November panel and W4 folds fixed while changing the likelihood; L2 and L3 also introduce priors for their added shift parameters: **L0** fits the clipped beta density; **L1** fits beta tail masses at the two clipping thresholds; **L2** adds global signed endpoint log-odds shifts; and **L3** partially pools benchmark-specific shifts. The zero and one global shifts independently use $N(0,0.35^2)$ priors; L3 adds benchmark deviations with independent standard-normal effects and half-normal scales of 0.5. Held-out scoring places every arm, including L0, on the same measure: tail probabilities at the endpoints and density in the interior. The adjusted interior density is renormalized along with the endpoint masses. The scorer integrates all retained draws and uses the model's clipped predictive mean and variance for the residual checks. [Scoring implementation](eci-prior-fit-checks/code/runs/likelihood_score.py)

A dry run on the earlier domain fit matched all 2,704 W4 keys and reproduced the previous log densities for the 2,623 interior cells to a maximum absolute difference of $1.0\times10^{-13}$. Scoring the 81 endpoints by probability mass lowered their combined score by 472.6 log units relative to the old density convention. All comparisons below use the common measure. Independent beta-density integration and likelihood checks passed.

**Five-fold results, 27 December 2026.** Benchmark-specific adjustment (L3) gave the highest held-out log predictive score in every fold across 2,704 matched cells from 217 model groups. The folds assess interpolation within the November panel. They leave other observations from the same benchmarks available for training. The estimates below do not establish performance on a new benchmark or subdomain.

| Likelihood | Held-out ELPD | Expected zeros (59 observed) | Expected ones (22 observed) | MAE | 90% coverage | Full-panel T6 |
|---|---:|---:|---:|---:|---:|---:|
| L0 clipped density | 3,037.06 | 27.33 | 14.00 | 0.06301 | 90.79% | 39.76 |
| L1 censored beta | 3,058.08 | 39.27 | 17.45 | 0.06248 | 91.27% | 9.51 |
| L2 global adjustment | 3,067.05 | 49.36 | 19.18 | 0.06264 | 91.31% | 1.92 |
| L3 hierarchical adjustment | 3,085.93 | 50.89 | 20.21 | 0.06257 | 91.42% | 0.79 |

All columns except T6 use held-out predictions. L3 gained 48.87 ELPD over L0 (model-clustered SE 11.56), 27.85 over L1 (SE 6.77) and 18.88 over L2 (SE 6.03). The corresponding Monte Carlo SEs were 1.57, 1.34 and 1.38. L1 had the lowest MAE. Relative to L1, L3 gained 24.84 log units on the 59 zeros, 2.39 on the 22 ones and 0.62 on the 2,623 interior observations. Relative to L0 it gained 65.59 at the endpoints and lost 16.72 in the interior. The benefit depends on the prediction target.

**Where the gain comes from.** The 32 scores clipped to zero below the chance floor contributed 17.02 of L3's 27.85 gain over L1. One additional score was clipped above a fixed ceiling. In a separate breakdown by reported value, 30 of the 81 processed endpoints had source values other than zero or one and contributed 16.86 of the same gain. These breakdowns overlap. The evidence supports adjusting the distribution of processed scores. It cannot identify a separate mechanism generating raw successes or failures.

On benchmarks with a positive random baseline, L3 predicted 25.71 zeros against 32 observed, up from 17.14 under L1. On other benchmarks L3 predicted 25.18 against 27 observed. Furniture Assembly still had 10 zeros against 6.75 expected and Mystery Game Puzzles had 14 against 12.55. The next test should hold out entire benchmark families to assess how much the improvement depends on learning shifts from the same benchmarks.

**Remaining discrepancies and implications for EEE.** In the full-panel fits, L3 expected 53.97 zeros and 19.40 ones. Its raw T6 was 0.79, while T1 with general-ability ordering was 2.96 and T2 was 2.00. The refit calibration below reduces the boundary concern for L3 in its current interim run, but still flags T1 and T2; the curve and signed-testlet arms also leave sampling or predictive checks unresolved. Carry L3 forward as a candidate for the observation model and evaluate residual structure separately.

For a descriptive score proxy, each model's observed benchmark cells receive equal weight within each observed primary domain, excluding unclassified and no-specific-subject domains. The retained domains then receive equal weight. Comparing L3 and L1 posterior means on a 0–100 scale, the median absolute change across 256 model proxies was 0.058 points (90th percentile 0.213, maximum 0.507). Across 1,489 model–domain proxies the corresponding values were 0.070, 0.289 and 4.148. Models have different observed support. Stage B requires a common EEE family portfolio before these changes can be interpreted as index shifts.

**Convergence and provenance.** Five initial fits passed both the sampled/effective and predictive diagnostics. The other 19 passed on the prespecified `metric_v1` retry, completing every full fit and all five folds for each likelihood. The 24 selected fits had zero divergences and zero maximum-depth hits, maximum R̂ of 1.00792 and minimum bulk or tail ESS above 702 across audited coordinates. The separate predictive simulation ESS used for interval estimates reached a minimum of 429 after rounding. Selection depended only on diagnostics. Failed draws were kept separate.

Each retry used its original training mask and likelihood. It initialized each chain at its own last draw and used the original draws from that fit to estimate a fixed covariance block with 1% diagonal shrinkage for general ability, intercepts, log slopes and the two structural standard deviations on their unconstrained scale. Other coordinates used a diagonal metric. Each of four chains had 750 new warmup iterations and 2,000 retained draws at target acceptance 0.99 and maximum depth 12. This is sampler tuning within a fit. The original attempts remain under `eci_work/likelihood_pilot/`. The selection manifest, five-fold predictions, paired comparisons, source breakdowns and proxy summaries are under `eci_work/likelihood_pilot_retries/metric_v1/selected/`. See the [retry driver](eci-prior-fit-checks/code/runs/likelihood_retry.py) and [diagnostic checks](eci-prior-fit-checks/code/runs/likelihood_diagnostics.py).

A raw-count audit found explicit success and attempt counts for 14 CadEval cells, of which eight have verified exact model names; the other six have unresolved deployment-version or effort matching. Each CadEval count has 50 scored attempts on 25 tasks with two replicates per task. A small, matched eight-cell experiment compares beta-binomial and discretized-beta predictive masses on the same integer support, fixed asymptotes and three historical fold labels: beta-binomial's total log score was 0.814 higher, and both covered six of eight observations with nominal 90% intervals. The sample is too small and task dependence and heterogeneous settings remain unresolved; this is not comparable to the processed-score experiment. No numerator or denominator was inferred from a rounded score, standard error or benchmark size. Among 328 locally inspected same-upstream or priority EEE crosswalk leads, no matched success-and-attempt pair was verified. Local audit, source data and predictions: `eci_work/likelihood_pilot/counts/`.

### Refit-calibrated boundary discrepancy checks

**Snapshot at 20:34 UTC, 28 December 2026.** The raw posterior predictive statistic uses 8,000 draws from each selected full-panel posterior. The observed statistic used for the refit calibration is computed from 400 evenly spaced joint draws across the four chains, so small differences between those two T6 columns are expected. The adjusted p-value uses the max-T reference across T1–T7 and only converged own-model refits.

| Arm | Raw T6 (tail exceedances / 8,000) | 400-draw observed T6 | Converged / 199 (completed) | Max-T adjusted p(T6) | Status |
| --- | ---: | ---: | ---: | ---: | --- |
| L0 | 39.762 (0 / 8,000) | 39.507 | 180 / 199 (199 completed) | 0.033 | Target reached; 19 refits did not converge |
| L1 | 9.510 (5 / 8,000) | 9.775 | 72 / 199 (79 completed) | 0.151 | Interim; below 150 converged |
| L3 | 0.792 (4,442 / 8,000) | 0.732 | 111 / 199 (130 completed) | 0.634 | Interim; below 150 converged |

L2 has a raw PPC summary but no refit-calibration run. The raw tail areas are in-sample PPC quantities, not the refit-calibrated p-values. L3’s interim max-T adjusted values for T1 and T2 are 0.018 and 0.009, so its reduced T6 alone does not clear the other residual checks. The queue status files showed L1 and L3 still running, with no recorded errors or orphan worker locks. Do not treat their current p-values as final. Calibration notes also warn that the failed-fit selection tests are exploratory and unadjusted, and that nominal binomial intervals assume independent replicates.

For L0, posterior predictive data are generated by drawing from the fitted beta distribution and applying the score clipping rule, which induces endpoint masses in the simulated observations. Its fitted likelihood remains the clipped beta density; this simulation step does not make L0 a censored-beta fit. The calibration exporter writes truly constant shift summaries as `constant: true` and `mann_whitney_p: null`, with non-finite JSON disallowed; the L0 and L1 snapshots confirm valid output for these fixed parameters.

The boundary outputs come from `boundary_ppc.py`, `boundary_ppc_refit.py` and `boundary_ppc_calibrate.py`; run them with the pinned JAX `uv run --no-project --python /opt/venvs/jax/bin/python python <script> ...` wrapper used above. The checked metadata links each raw summary and refit-observed statistic to the same selected-posterior hash, frozen panel archive SHA-256 `9d728f9f8635069812530a157aef7a6cec935fffc93f33d3031bad5c6888b1d5`, and source-audit hash. Raw per-replicate fits and draws remain local under `eci_work/`.

### Flexible curve and signed-testlet checks

The structural variants use the November panel and held-out folds from the selected L3 experiment. The curve arm completed its full-panel fit and folds 0, 1, 3 and 4 through both gates. All six predictive gates passed. Fold 2 missed only one sampled-coordinate R-hat threshold: `log_slope[47]` (FrontierSWE), R-hat 1.01037; its predictive gate passed. Across all 2,704 held-out cells, the curve arm gained 80.64 ELPD over L3 (model-clustered SE 9.74; Monte Carlo SE 1.59), but the aggregate comparison remains provisional because fold 2 did not pass the sampling gate. The full-panel general-ordering T1 moved from 2.96 under L3 to 2.21 under the curve arm. A separate curve-specific refit calibration is assigned; no calibrated curve verdict is reported here.

The signed connected-testlet alternative passed both gates for only fold 1 of its six full-plus-fold fits. The repeated failure is the benchmark precision coordinate for DTBench (`log_precision[9]`), with R-hat or effective-sample-size failures in the full fit and folds 0, 2, 3 and 4. In the full-panel retained draws, overall T2 was 1.83 versus 2.00 under L3, but same-testlet T2 rose from 6.57 to 11.47. The signed testlet result is therefore not a repair claim. The connected combined arm remains withheld pending a passing testlet fit.

The structural snapshots are summarized by `structural_connected_summarize.py` and recorded locally in `eci_work/structural_repairs/merged/summary/{jobs,ppc,cv_paired}.csv`; fit and source hashes are in the associated status records. These are within-panel interpolation and residual diagnostics, not an independent EEE replication or validation of a composite capability index.

### Benchmark and prior sensitivity

An exploratory benchmark-deletion study refit Epoch's model after removing benchmark results and reapplying its inclusion rule. Across 57 single-benchmark deletions, the top-ten **membership** stayed fixed, although 13 changed its order. Four of 20 random deletions of 11 benchmarks changed top-ten membership. One tested cluster removal left 103 of 256 original models ineligible. The range of mean shifts for initially below-100 models under the random deletions was approximately −14.8 to +15.4 points. Failed attempts and separately seeded retries are part of the record. These results depend on the selected panel, model, anchors and deletion design; they are not universal stability guarantees. See the [benchmark-drop report](eci-prior-fit-checks/results/W/BSEL/summary.md).

On the full panel, alternative prior specifications P8 and P9 changed low-end scores more than frontier scores. P8 changes **both** capability and benchmark-difficulty priors; P9 changes the capability hierarchy, so their effects cannot be attributed to one prior in isolation. Under one matched 50% sparse mask, P8 and P9 shifted 5/20 and 16/20 frontier models, respectively, by more than one quarter of the native fit's 90% interval width; the top-ten set and pooled held-out score coverage remained similar. The 50% result is one exploratory mask, not a general estimate of frontier sensitivity.

### Ceiling handling and saturation

In the 16 December data, six active ECI benchmarks have a fixed score ceiling below 1. Epoch normalizes using benchmark-specific floors and ceilings, clips to `[0, 1]`, and its beta likelihood clips boundary observations further to `[0.001, 0.999]`. The local audit reproduced all 3,123 shipped processed scores to numerical precision. There were 98 boundary cells, including one raw score above its fixed ceiling and 36 strictly below the stated chance baseline; the other boundary cases are not automatically errors. Uncertainty about the fixed ceilings is not propagated as a ceiling parameter in that fit. Whether this omission materially harms calibrated index decisions remains an empirical question. See local `eci_work/epoch_latest_20261216/critique_b_audit.json` and `audit_critique_b.py`.

Epoch's [December 14 comparison](https://epoch.ai/data-insights/naive-eci-frontier) changes **both** the benchmark roster and the six caps. It reports Fable 5.2 at 167.90 under the “naive” fit versus 172.43 under its published ECI, attributes roughly three quarters of that gap to ceilings, and reports divergences in about one third of attempted random seeds; the displayed result used a successful seed. This does not identify the correct value of an uncertain ceiling or validate either score as ground truth.

The separate 16 December saturation screen applied the [published top-five diagnostic](https://arxiv.org/abs/2602.16763) with `alpha = 0.5` and a chosen flag threshold of 0.7. It flagged **32 of 58** normalized benchmarks. Removing all 32 before reapplying ECI eligibility left **89 of 271** models and excluded the lower anchor; keeping flagged scores for models at or below a published ECI of 130 retained 172 and connected the anchors through one common benchmark (VPCT). This bridge uses existing index values to select evidence. This is an eligibility/connectivity calculation, **not** an index refit or demonstration that the bridge preserves ranks. A high flag can reflect close or noisy frontier scores well below a ceiling, rather than true ceiling saturation. On the older 57-benchmark panel, the primary choices flagged 29/57, but using `alpha = 1` flagged 2/57; test size was imputed for 26/57. Thresholds, reported standard errors, model coverage and ceiling normalization require sensitivity checks. The older local EEE screen's 276/493 candidate keys likewise do not establish 276 comparable, independent and useful replacement benchmarks. Local evidence: `eci_work/epoch_latest_20261216/dec16_saturation_filtering.json` and `eci_work/evalgap-saturation-diagnostics/summary.json`.

## How much observed ECI evidence is useful?

The evidence-budget experiments vary access to **underlying published benchmark scores**, not the weight given to an already-computed ECI. They ask two different questions: reconstruction of the full-panel fitted index, and prediction of held-out published scores. The full fitted ECI is an uncertain, shared-data reference, not true capability. The experiments do not estimate accuracy for arbitrary unreported model–benchmark cells.

The full reference is run W2. Each posterior draw maps Claude 3.5 Sonnet to 130 and GPT-5 to 150 by a linear transformation. Rank shifts compare rankings of posterior means. Rank intervals use the 5th and 95th percentiles of ranks recomputed within each joint draw. Mean absolute error (MAE) for held-out scores is measured on Epoch’s normalized 0–1 scale over supported targets.

The following native-prior Bayesian fits use one outer fold and nested, balanced masks with seed 73101. All 40 anchor observations count inside each budget, which is measured against the full 2,879-cell panel. ECI and rank comparisons use the same 221 supported non-anchor model groups. The last column instead counts predictions across the 569 held-out scores, including scores for groups outside that common roster.

| Full-panel scores available | Scores used | Mean absolute ECI difference from full fit | Mean absolute rank shift | Mean 90% rank-interval width | Held-out scores predicted / eligible; MAE |
| ---: | ---: | ---: | ---: | ---: | --- |
| 25% | 720 | 5.30 | 8.59 | 36.4 positions | 532/569; 0.0927 |
| 30% | 864 | 4.54 | 7.79 | 31.8 positions | 550/569; 0.0916 |
| 50% | 1,440 | 2.81 | 4.33 | 20.1 positions | 563/569; 0.0771 |

The full fit's mean rank width on this roster was 11.9 positions. At 25%, 33 of 254 non-anchor groups were not represented in that fit; unsupported models are not silently counted as accurate. A separate seed-73102 mask gave a converged 40% fit after a failed first attempt. On its 237-model common roster, the 40% and nested 50% fits differed from the full reference by 3.09 and 2.64 ECI points on average. That 40% mask is **not** nested with the 25/30/50 curve above. Separate targeted bridge allocations recovered all 254 non-anchor groups at 25%, but were devised after convergence problems and used the known published coordinate graph; they do not show that one quarter of an unknown population suffices. Some 25%, 40% and prior-sensitivity attempts diverged or timed out and are recorded in `eci_work/team-terra/eci-evidence-curves/eci/attempts.csv`.

In the separate allocation pilot (seeds 63001 and 63002), the two 25% bridge fits had mean absolute deviations of 4.16 and 3.45 points and reversed 26.0% and 23.7% of pairs within five full-reference points. Both initial 25% hybrid fits diverged. Of 38 attempts across budgets, 12 passed, six failed and 20 stopped early. See `eci_work/team-luna/eci-imputation/eci_evidence_fraction_design/lower/diagnostics.csv`.

The sparse pilot cannot settle the full-panel residual checks. No benchmark pair in the test fold met the 15-shared-model requirement. In the 25% balanced mask, just six benchmarks mixed coarse source classes. With model and benchmark controls, source indicators added three independent contrasts out of five needed. Unrestricted source effects remain unidentified under this classification.

Within the measured folds, more revealed scores generally improved reconstruction and score prediction, but the results do not establish a universal minimum or an EEE evidence saving. A useful next study repeats outcome-blind allocations, includes realistic costs and anchor/graph coverage, and evaluates report-family, benchmark-family and temporal holdouts.

## Prediction and imputation: ECI, low rank and PKPS

Five-fold random-cell interpolation targeted 2,158 historically unmatched published scores after excluding 32 anchor scores. Across three overlapping masks, score-only rank-2 low-rank matrix completion (LRMC) had mean MAE 0.1465 at 25% (2,152–2,156 supported targets) and 0.1097 at 50% (all 2,158); benchmark means gave 0.1950 and 0.1925. Those are selected held-out published results, not validation of truly unobserved cells. In a model-group cold-start test, rank-2 fell back to a two-way/benchmark prediction and provided no comparable gain over the benchmark mean. A literal-source-string holdout is only a provenance proxy, not a certified independent report-family holdout. Detailed predictions and denominator accounting are in `eci_work/team-terra/eci-evidence-curves/forecast/`.

In a separate two-way model, nominal 90% intervals calibrated on a reserved fifth of purchased non-anchor scores covered 88.2–90.3% of balanced 25% test targets across masks. Coverage on 167 OTIS targets was only 67.7–71.3%. Pooled calibration can conceal poor domain performance.

The PKPS predictor uses cached response-text distances to weight three to five donors with scores on the same benchmark. The same-mask comparison has one fold and a selected 432-cell historical-unmatched test stratum. At 25%, 30%, 40% and 50% full-panel budgets, PKPS supported respectively **6, 12, 20 and 22** cells; the Bayesian ECI fit supported 401, 416, 413 and 427, and rank-2 supported all 432. The 40% row uses a different mask seed. The respective three-way intersections contain **6, 11, 20 and 22** cells. On these small intersections, model comparisons are too selective to support a broad PKPS ranking. A wider, separate random-mask comparison found the tested PKPS neighbor predictor worse than both score-only rank-2 and simple same-neighbor controls on its supported cells. An exploratory text-geometry residual correction improved over a score-only residual control on a limited subset, but transductive cached responses, uncertain serving versions and unresolved target-item overlap prevent interpreting this as an isolated causal benefit of text. The numbers and common-support sets are in `eci_work/team-terra/eci-evidence-curves/forecast/incremental/three_method_common_support.csv` and `residual_correction_summary.csv`.

For example, at 50% under random allocation, mean MAE on PKPS-supported targets was 0.1730 for PKPS, 0.1659 for equal neighbor weights and 0.0899 for rank-2. Correcting rank-2 residuals using text distances yielded 0.0801 versus 0.0894 for a score-only residual correction on an average of 131 targets. Simpler donor averages performed similarly to distance weighting.

Of 14,592 possible grid coordinates, 11,713 were blank. The cached geometry covered 835 blanks, of which 331 had at least three geometry donors even with all published labels available. These are potential predictions with unknown applicability. The earlier W4 holdout covered 2,037 of 2,190 historically unmatched **published** targets and excluded 153 from sparsely measured groups.

Cached responses are additional information from existing model runs; the investigations did not require rerunning benchmark evaluations. But availability is uneven, and neither PKPS nor low-rank completion has been validated for every absent ECI/EEE coordinate. Historical EEE-unmatched targets are known Epoch scores selected for testing; blank cells in the rectangular matrix are a different population whose true scores, applicability and reporting mechanism may be unknown. Prediction intervals and abstention coverage must be reported by support tier.

Do not insert a model's own posterior-predicted missing scores as independent observations into a refit. Under the same coherent model, integrating its missing values yields the observed-data posterior; treating point predictions as extra labels manufactures precision. For a fixed basket, compute the desired function jointly within posterior draws, or use an explicitly modeled auxiliary predictor with shared uncertainty and a matched-information baseline. Model-based fills do not increase measured coverage.

## What EEE currently adds—and what remains unresolved

In the November historical crosswalk, 689 of 2,879 Epoch cells were matched and 2,190 were unmatched. A later scan of EEE's `epoch-ai-benchmarking` collection recovered exact Epoch source tuples for 1,109 of those 2,190; 500 had an exact version label and a matching score, 598 more had matching scores with unconfirmed versions and 11 had no matching score. Hold out all mirrors with their target. These are copies of the Epoch upstream lineage, not 1,109 independent extra measurements. Another 1,081 lacked an exact tuple in that **bounded collection scan**, which does not establish their absence from all EEE sources. The crosswalk was pinned to EEE revision `14425281bbd8692d7d729e4d72d3727fd5d2e01a` for the scan recorded on 12 December UTC. See `eci_work/team-luna/eci-imputation/newer_eee/crosswalk/epoch_collection_compatibility_summary.json` and its result-level CSVs.

At the random 25% budget, adding group-mapped EEE candidates changed rank-2 MAE from 0.1465 to 0.1408 on common support. This comparison allowed extra coordinates and unresolved lineage. EEE alone covered 472/2,158 targets with MAE 0.3090 versus 0.1680 for Epoch alone on those same targets. Neither experiment isolates the value of independent EEE measurements.

The stricter GPQA source audit found 24 Vals and six Arcadia exact-version-label candidates, but none qualified for the primary independent, protocol-matched cohort. Epoch and Vals use different documented prompts and answer parsers; Arcadia's full prompt/parser is unavailable; both use shared GPQA items, and the split rules remove most candidates. One Arcadia sidecar contains 788 rows for 197 item IDs, whereas its aggregate reports 792 samples and 198 IDs. The discrepancy remains unresolved. Local ledgers: `eci_work/team-terra/eci-evidence-curves/contract/gpqa_provenance_candidates.csv`, `gpqa_fold_exclusions.csv`, and `arcadia_gpqa_sidecar_audit.json`.

Two bounded domain studies illustrate the resulting limitation:

* A fixed four-family mathematics portfolio—GSM8K, MATH Level 5, OTIS Mock AIME and FrontierMath v2—had 387 observed group/family cells among 1,024 possible in the old ECI panel. Only one of 256 model groups had all four, below its prespecified minimum of five exact model versions from three developers. The sole candidate still needed a protocol audit; no portfolio ranking was produced.
* An academic-question profile using GSM8K, MMLU, BBH and GPQA found 24 hash-verified own-run candidate rows across 21 exact-version groups, but no group with more than two candidate families. It supports a provenance map, not a validated four-axis ranking.

Neither screen proves that the current EEE datastore lacks a viable domain portfolio. Both need a fresh exact-version, benchmark-release, metric, protocol and lineage search on the newer datastore. Local reproducibility tables are in `eci_work/team-terra/eci-evidence-curves/composite/` and `composite/profile/`.

## Proposed composite: taxonomy, dependence and evidence

The 17 December design proposal uses the **draft EvalGap combined taxonomy** as prior structure for both benchmark coverage and dependence. The October 6 EvalCards catalogue supplied the initial bottom-up categories; Vals, Epoch, Artificial Analysis and LLM Stats were used as crosswalks, not four independent coded datasets. The draft has 12 subject domains and 58 subthemes, 11 capability/risk properties, plus modality, interaction style and language facets. Tags can attach to slices and benchmarks; uncertainties about tags, slices and the taxonomy itself remain open.

A candidate hierarchical Bayesian model would:

1. Represent related domains and subthemes with soft, partially pooled capability relationships, allowing benchmarks to load on multiple facets where the metadata supports it.
2. Model shared lineage, items, evaluator, harness or protocol effects separately from capability where crossed overlap permits their identification. Exact mirrors should first be deduplicated; a covariance prior is not a substitute for knowing they are copies.
3. Define the profile and any scalar through an explicit target population or target weights over tasks/domains. Evaluate whether a common scalar captures the profile and display tradeoffs. Alternative taxonomy mappings and weighting choices are sensitivity analyses.
4. Report direct evidence coverage, sources and posterior or predictive uncertainty alongside each supported coordinate; retain unsupported domains as uncertain or abstain. Check whether priors are driving apparently precise estimates.

This is a **proposal**. The taxonomy prior, capability-versus-method decomposition, covariance construction and proposed index have not been fitted or validated on the current EEE data. Taxonomy labels do not by themselves identify capability, guarantee independent nuisance components, remove duplicates or guarantee wider intervals where evidence is sparse. Test positive semidefiniteness and identifiability of any kernel, sensitivity to uncertain tags and hyperpriors, and whether each added parameter is supported. If the richer model does not earn its complexity, retain the taxonomy for coverage and reporting while using a simpler model. The local issue draft remains unpublished. Its references to F3 as a two-dimensional developer-effects model conflict with the experiment record.

## Experiments needed next

The central deliverable remains a stronger composite index, not merely an audit of Epoch's index. Sequence the work so the evidence and methods can support that claim:

1. **Refresh and freeze inputs.** Pin current EEE and Epoch snapshots, exact model versions and deployment settings, benchmark releases/slices, metrics, score scales, source records and acquisition dates. Build the model–benchmark, time/anchor and source-overlap graphs. Separate direct measurements, copies, predictions and incompatible or unresolved candidates; preserve all exclusions. Do not infer compatibility from equal scores or label similarity.
2. **Establish comparable baselines and targets.** Choose one or more domain portfolios and a target scalar before examining rankings. Compare a transparent observed-score mean or family-balanced mean, a two-way model, low-rank completion, the public ECI model where applicable, and an explicit multidimensional profile. Evaluate direct coverage and source/benchmark-family balance for every method. Include a simple missingness/abstention baseline.
3. **Test taxonomy structure in stages.** Compare no-taxonomy, taxonomy for reporting/weights only, capability-prior only, provenance/dependence only, and combined alternatives using the same evidence and comparable complexity. Validate tag reliability, overlap and parameter identification; conduct prior sensitivity and simulations with known capability, dependency and selective missingness. A model that only fits better in sample does not establish a better construct.
4. **Run benchmark and lineage sensitivity with Bayesian refits.** Freeze admissible benchmark families and overlap groups, then run leave-one-benchmark, leave-one-family and leave-one-source analyses and random drops of about 20% of groups. Preserve target weights and anchors where meaningful, record disconnected fits and failed attempts, and compare model differences and rankings **within each joint posterior draw**. Show conditional posterior uncertainty separately from variation across benchmark selections; a selection distribution is not automatically a Bayesian posterior or a model-averaged probability. Cross-validation predicts held-out outcomes, while this analysis asks how conclusions depend on the evidence set.
5. **Repeat evidence-budget and imputation tests.** Predefine nested masks at 25–50% and additional budgets as needed; count anchor and auxiliary-data costs. Compare direct sparse fitting and imputation with the same information, plus a separately identified, vetted EEE augmentation arm. Hold out source/report families, related benchmark versions, model families and time blocks when support allows. Record common-support loss, overall prediction coverage, abstention, interval coverage and width, calibration by family, index shifts and decision-level errors. Do not call an unvalidated copy an independent EEE observation.
6. **Test the scalar and profile in use.** Evaluate whether the index predicts future, protocol-compatible held-out measurements or improves a prespecified comparison/acquisition decision over the simple baselines. Inspect domain-specific harms from an average, effective weights, close comparisons and changes in the available model roster. Use genuinely later or independently collected observations where feasible; existing-data experiments and simulations do not require new model evaluations.
7. **Make the conference claim falsifiable.** Prespecify the target population, contribution and primary comparison; report null results, all sampler attempts, uncertainty and limitations. Check close literature on aggregate IRT, latent skill profiles, missing-score prediction, composite indicators and provenance-aware evidence synthesis. Demonstrate a concrete improvement in calibration, prediction or decisions together with the conditions under which the method fails. Temporal linking and unrestricted source effects remain conditional on evidence-graph support.

The sensitivity design draws on disclosed frontier-lab practice: [Anthropic](https://assets.claude.com/27d60918d218125e7504bc7354c4b4626ec56b11.pdf#page=38) describes 100 refits dropping a random fifth of benchmarks and re-anchoring; [OpenAI](https://deploymentsafety.openai.com/gpt-6-2-astra-sol/internal-deployment-of-gpt-6.2-astra-and-gpt-6.2-sol) groups benchmark versions sharing tasks for weighting/resampling. Their private score matrices and incomplete fit disclosures prevent exact public reproduction, and their bootstrap intervals are not automatically posterior credible intervals. The [composite proposal's robustness plan](consolidated-evidence-index.md#stage-d-robustness-model) specifies the Bayesian adaptation and failure accounting in more detail.

## Publication and collaboration status

The narrowed ECI blog draft is open as a draft in [website PR #1](https://github.com/yananlong/evaleval.github.io/pull/1). The separate [EEE blog PR #16](https://github.com/yananlong/every_eval_ever/pull/16) is **closed**, although its branch contains later draft work. The [presentation PR #18](https://github.com/yananlong/every_eval_ever/pull/18) remains open as a draft; the newer 14-slide PDF and speaker notes are local uncommitted work in `eci_work/pr18_pdf/` and do not yet include the later taxonomy-prior proposal. Status checked on 19 December 2026.

## Mathematical specification and interpretation

These definitions distinguish the fitted models from the proposed experiments. The local implementation references below are relative to `eci_work/`. Let $m$ index model groups, $b$ benchmark versions, $P$ the published panel and $T\subseteq P$ the observed training keys. The November panel has $|P|=2{,}879$. No likelihood term represents an unreported grid cell.

### From a benchmark result to an anchored ECI

For a raw proportion $r_{mb}$, chance baseline $l_b$ and fixed ceiling $h_b>l_b$, write $C_{a,b}(x)=\min(b,\max(a,x))$. The score and beta observation differ at the boundaries.

$$
y_{mb}=C_{0,1}\left(\frac{r_{mb}-l_b}{h_b-l_b}\right),
\qquad y^*_{mb}=C_{0.001,0.999}(y_{mb}).
$$

With capability $c_m$, difficulty $d_b$, positive slope $a_b$ and benchmark noise $\sigma_b$, the native conditional model is

$$
\begin{aligned}
\mu_{mb}&=C_{10^{-6},1-10^{-6}}\left(\operatorname{logistic}(a_b(c_m-d_b))\right),\\
\kappa_b&=\frac{1}{4\sigma_b^2}-1,\qquad 0<\sigma_b<1/2,\\
y^*_{mb}\mid\theta&\sim\operatorname{Beta}(\mu_{mb}\kappa_b,(1-\mu_{mb})\kappa_b),\qquad (m,b)\in T.
\end{aligned}
$$

The conditional variance is $\mu_{mb}(1-\mu_{mb})/(1+\kappa_b)$, so $\sigma_b$ is the conditional standard deviation at $\mu_{mb}=1/2$. A draw of the mean represents a different quantity from a draw of a noisy future report.

The native priors are uniform for capabilities on $[-50,50]$ and for difficulties on the zero-sum slice of that box. Log slopes have a zero-sum normal prior with marginal standard deviation $\tau_a$. Both $\sum_b d_b=0$ and $\sum_b\log a_b=0$ apply over the **fitted** benchmarks. Removing benchmarks changes these constraints. The log noise has a normal prior centered at $\log s$ with standard deviation $\tau_\sigma$, truncated to enforce the noise bounds. The normal hyperpriors on $\log \tau_a,\log s,\log \tau_\sigma$ have means $\log 0.5,\log 0.1,\log 0.5$ respectively and standard deviation 0.5 each.

For the matched sparse prior check, P8 used normal capabilities with mean zero and standard deviation 3 and zero-sum normal difficulties with scale 3. P9 retained the native difficulty prior and used $c_m=\mu_c+s_c z_m$ with $z_m\sim N(0,1)$, $\mu_c\sim N(0,5^2)$ and $s_c\sim\operatorname{HalfNormal}(3)$. On the same 251 supported nonanchors at 50%, mean absolute shifts **from the sparse native fit** were 5.56 and 6.90 points respectively. Against W2 they were 5.40 and 6.64. These comparisons use a larger roster than the 221-model budget curve.

For each draw, let $L$ and $H$ denote the capabilities of Claude 3.5 Sonnet and GPT-5. Solving the two anchor constraints gives

$$
I_m=130+20\frac{c_m-L}{H-L}.
$$

The vendored implementation rejects spreads that fail $H-L>10^{-12}$. A small positive spread still amplifies uncertainty. Comparable estimates require both anchors and the model in one connected component of the observed model–benchmark graph. Outside it, report support and abstain from anchored comparisons. Keep fixed anchors out of evaluation.

The sparse pilots required maximum rank-normalized $\widehat R\le1.01$, minimum bulk effective sample size at least 400, no divergences or maximum-depth hits, and positive anchor gaps throughout. The lower-budget pilot used four chains, a 500-warmup/500-draw adaptation pilot and then 500 warmup and 1,600 retained draws per chain on the first schedule. Longer native retries retained 3,200. Only the first passing schedule per mask contributed.

One random-mask retry used $B-1$ free coordinates for $B$ difficulties. With the best-supported column indexed last,

$$
d_j=50\tanh(u_j/50)\quad(j<B),\qquad d_B=-\sum_{j<B}d_j,\qquad |d_B|\le50.
$$

The zero-sum embedding has Gram matrix $I+\mathbf{1}\mathbf{1}^\top$ with determinant $B$. Multiplying its volume factor by the coordinate derivatives gives the log Jacobian

$$
\log J=\tfrac{1}{2}\log B+\sum_{j<B}\log\bigl(\operatorname{sech}^2(u_j/50)\bigr).
$$

This reparameterization targeted the same distribution. The archived four-point density check and the retry diagnostics address implementation and sampling, respectively. Neither adds observations. See `v11/runs/vendor/eci-public/src/eci/bayesian.py`, `v11/runs/lib/variants.py` and `team-luna/eci-imputation/eci_evidence_fraction_design/lower/`.

### What the saturation screen computes

For the top $k$ scores $1\ge s_1\ge\cdots\ge s_k\ge0$ on one benchmark, the local implementation of the [saturation diagnostic](https://arxiv.org/abs/2602.16763) uses nominal test size $N$, default $k=5$ and $\alpha=0.5$. Fewer than $k$ scores leave the statistic undefined.

$$
\begin{aligned}
n_{\mathrm{eff}}&=N^\alpha,& e(s)&=\sqrt{s(1-s)/n_{\mathrm{eff}}},\\
\Delta&=s_1-s_k,& e_\Delta&=\sqrt{e(s_1)^2+e(s_k)^2},\\
R&=\begin{cases}\Delta/e_\Delta & e_\Delta>0,\\0 & e_\Delta=0,\end{cases}
& S&=\exp(-R^2).
\end{aligned}
$$

For positive $e_\Delta$, the heuristic $\Delta\le1.96e_\Delta$ corresponds to $S\ge e^{-1.96^2}\approx0.0215$. The screen used the much stricter $S\ge0.7$, or $R\le\sqrt{-\log0.7}\approx0.597$. Band boundaries were 0.01, 0.3, 0.7 and 0.9, with equality in the higher band. If both endpoint errors vanish, the code sets $S=1$ even for opposite endpoints. The equivalence with the spread test then fails. Shared items, selected extremes and estimated test sizes also preclude treating the heuristic as a calibrated significance test.

On the November panel, 12 sizes came from a reference table, four from metadata and 15 from the median of $p(1-p)/\mathrm{SE}^2$ over usable interior proportions. The other 26 used the median 284. The local EEE screen used a separate fallback of 2,224 and aggregated records by canonical model using medians with a preference for overall metrics. Those records can mix protocols. Since $e(s)\propto N^{-\alpha/2}$ at fixed $s$, the default error shrinks as $N^{-1/4}$.

| November variant, one change at a time | Flagged / scorable |
| --- | ---: |
| Default normalized scores | 29/57 |
| Cutoff 0.5 | 39/57 |
| Top three / top ten | 41/57 and 8/52 |
| $\alpha=1$ / directly reported errors | 2/57 and 2/21 |
| $e_\Delta=\sqrt{2}\sigma_b$ from W2 | 27/57 |
| Raw scores / EEE substitution / fallback size 1,000 | 33/57, 24/57 and 23/57 |

The fallback-size sensitivity replaces only the 26 imputed sizes. Applying the saved constant-size column to **all** 57 benchmarks instead flags 21/57. The default screen flagged 10 of the 16 benchmarks implicated by W4 and two of five in the legacy language cluster. Six of the 16 remained. A flag cannot substitute for a residual check. Eligibility after filtering required at least four distinct benchmarks and four normalized scores in $[0.1,0.9]$. In November, hard exclusion left 94/256 models. Retaining flagged observations for models with ECI at most 130 left 177/256 with two shared anchor benchmarks. The December figures above apply to a different panel.

A looser descriptive screen counted models with at least three active benchmark keys per domain. No ECI-only domain reached 50 models. With local EEE candidates, software, general/multi-subject and everyday life reached 102, 84 and 52 respectively. These counts do not establish comparable measurements or identified factors. A proposed testlet term $\gamma_{t(b),m}$ would allow model-specific residuals shared within a family $t(b)$, such as related FrontierMath releases. The groupings, variance and separation from domain ability require testing. See `evalgap-saturation-diagnostics/run_diagnostics.py`.

### Sampling, reconstruction and the value of extra evidence

Under a uniform draw without replacement of $k$ published cells from $n=|P|$, let $n_g$ be the number belonging to group $g$. Of the $\binom{n}{k}$ possible masks, $\binom{n-n_g}{k}$ avoid that group. Summing absence indicators gives

$$
\mathbb E[U_k]=\sum_g\frac{\binom{n-n_g}{k}}{\binom{n}{k}}.
$$

At $k=288,720,1440$ this yields 92.95, 25.25 and 2.65 expected unseen models, or 4.69, 0.60 and 0.018 unseen benchmarks when grouping by column. Reserving anchors or balancing support changes those probabilities.

The lower-budget hybrid allocation reserved all 40 anchor scores, brought each benchmark to seven rows by prioritizing thinly measured models, then prioritized the least-measured models. The 25% bridge variant first reserved one of each nonanchor’s three most widely measured available benchmarks. Both designs use the known publication graph. The 201-model intersection across the lower-budget masks includes masks whose fits failed when determining **membership**. Only successful fits supply estimates. This differs from both the available roster and the later 221-model intersection.

For a fixed common roster $M$, let $\bar I_m(T)$ be the posterior mean and $r_m(T)$ its descending rank. The reported deviations are

$$
D_I(T)=\frac{1}{|M|}\sum_{m\in M}|\bar I_m(T)-\bar I_m(P)|,\qquad
D_r(T)=\frac{1}{|M|}\sum_{m\in M}|r_m(T)-r_m(P)|.
$$

For a pair, define $\delta_{ij}(T)=\bar I_i(T)-\bar I_j(T)$. A strict reversal has $\delta_{ij}(T)\delta_{ij}(P)<0$. Close pairs satisfy $|\delta_{ij}(P)|\le5$. For posterior ordering probabilities, average $\mathbf{1}\{I_i^{(s)}>I_j^{(s)}\}$ over joint draws $s$. Rank widths use the 95th minus 5th percentiles of draw-wise ranks. Partial and full fits share observations, so independently subtracting their draws gives no calibrated sampling interval for reconstruction error.

The original **proposed** reconstruction grid used nested prefixes of size $\operatorname{round}(p|P|)$ for $p\in\{0,.05,.10,.25,.50,.75,.90,1\}$. The separate prediction design seals an outer fold $H$ and spends $\operatorname{round}(p|P\setminus H|)$ labels. At 100% of this pool roughly 80% of the full panel is available. The later shared forecast contract instead priced each mask against the full panel even while holding out $H$. Never pool posterior draws across these folds. Pool out-of-fold losses by key.

An independent EEE arm could allow audited remeasurements at hidden coordinates for reconstruction and separately exclude them in a strict sensitivity analysis. Prediction excludes those keys in every source. At zero Epoch labels, distinguish EEE-only evidence from prior-only inference or abstention. For a prespecified loss tolerance $\epsilon$ and coverage floor $q$, define the minimum **tested** cost for source choice $a$ as

$$
k_a^*=\min\{k:L_a(k)\le\epsilon,\ C_a(k)\ge q\}.
$$

If both minima exist, $k_{\mathrm{Epoch}}^*-k_{\mathrm{augmented}}^*$ measures saved Epoch labels at that criterion. Price auxiliary labels separately. This proposed contrast assumes no monotonicity and has no established estimate here.

### Why self-imputation cannot add evidence

Let $D$ be observed data, $Z$ the unknown basket outcomes and $\theta$ all model parameters. Under one coherent joint model, conditioning throughout on the same observation pattern,

$$
\int p(\theta\mid D,Z)\,p(Z\mid D)\,dZ
=\int p(\theta,Z\mid D)\,dZ=p(\theta\mid D).
$$

A point completion discards the between-completion term in

$$
\operatorname{Var}(\theta\mid D)=
\mathbb E_{Z\mid D}[\operatorname{Var}(\theta\mid D,Z)]
+\operatorname{Var}_{Z\mid D}[\mathbb E(\theta\mid D,Z)].
$$

For a fixed basket compute its functional inside joint draws. To test an imputer with disjoint auxiliary labels $A$, compare direct fitting on $D$, joint fitting on $D\cup A$ and completion using that same $D\cup A$. Only the latter two isolate the procedure at matched information. Selective reporting still needs an explicit assumption or sensitivity analysis.

### Two forecasting implementations

**Lower-budget pilot.** On the untransformed normalized score scale, fix the training mean $\bar y$ and minimize

$$
\sum_{(m,b)\in T}(y_{mb}-\bar y-u_m-v_b)^2+\sum_m u_m^2+0.25\sum_b v_b^2.
$$

The implementation alternated offsets 100 times, set unseen effects to zero and clipped predictions to $[0,1]$. The benchmark-mean baseline fell back to the grand mean. Five folds and ten nested orders (63001–63010) covered 2,190 historical targets. At 25/30/35/40% of the **training pool** (about 20/24/28/32% of the panel), random-mask MAE was 0.15311/0.14655/0.14049/0.13610. The benchmark mean won all four whole-model holdouts. A separate conditional arm paid for all 689 historical matches first and spent 1,127 labels at its nominal 25%. See `team-luna/eci-imputation/eci_evidence_fraction_design/curves.py`.

**Shared forecast contract.** All transforms are estimated on each mask. Write $t_{mb}=\operatorname{logit}(0.03+0.94y_{mb})$, with benchmark mean $\bar t_b$, training count $n_b$ and pooled training variance $V$ of $t$. The standardized response is

$$
s_b^2=\frac{\sum_{m:(m,b)\in T}(t_{mb}-\bar t_b)^2+5\max(V,0.01)}{n_b+5},
\qquad x_{mb}=(t_{mb}-\bar t_b)/s_b.
$$

Fit $g+u_m+v_b$ to $x$ with ridge penalties 5 on each set of offsets, updating the intercept and offsets for 25 iterations. Fit $U_m^\top V_b$ to the fixed residuals with two-dimensional factors, ridge 3 on each side, initialization seed 17429 and 50 alternating updates. With $z$ the fitted sum, omitting the interaction for the two-way predictor,

$$
\widehat y_{mb}=C_{0,1}\left(\frac{\operatorname{logistic}(\bar t_b+s_bz)-0.03}{0.94}\right).
$$

An unseen model gets zero model effects and factors. An unseen benchmark triggers abstention. For the two-way intervals, withhold 20% of purchased nonanchor labels for calibration. Let $q$ be the absolute residual of order $\min(n,\lceil0.9(n+1)\rceil)$ among $n\ge10$ finite calibration residuals. Intersect $[\widehat y-q,\widehat y+q]$ with $[0,1]$ using the **separate calibration-training fit** as center. With fewer than ten residuals no interval is issued.

**Response neighbors.** For the nearest at most five permitted donors on benchmark $b$ (minimum three), use $w_j=d_j^{-1}/\sum_i d_i^{-1}$ for positive distances. If any selected distances are zero, divide all weight equally among the zero-distance donors. Direct PKPS predicts $\sum_j w_j y_{jb}$. The residual variant uses three inner folds to obtain out-of-fold rank-2 donor residuals $e_{jb}$ and predicts

$$
C_{0,1}\left(\widehat y^{(2)}_{mb}+0.5\sum_j w_j e_{jb}\right).
$$

The score-only correction uses the benchmark-wide mean residual with at least three donors. Also compare equal weights on the same neighbors and the whole geometry donor pool. See `team-terra/eci-evidence-curves/forecast/run_forecast.py` and `incremental/run_incremental.py` within that forecast directory.

For eligible keys $H$ and supported subset $A$, coverage is $|A|/|H|$, MAE is the mean absolute residual on $A$ and RMSE is the square root of the mean squared residual there. Pair methods on their intersection and report abstentions separately. Macro scores first average within each represented model or benchmark. The earlier stress test on 166 common W4 keys found MAE 0.181781 for Epoch PKPS and 0.063463 for W4, with W4 interval coverage 89.16%. W4 point errors used unclipped panel values and interval checks used clipped observations. The earlier 169 model-holdout predictions for Epoch-only PKPS were reconstructed because the original rows were missing. These comparisons have different information sets and masks from the shared contract.

### Source identity and the two domain targets

The crosswalk required a unique benchmark source file, exact normalized dataset and evaluation aliases, metric ID equal to the evaluation name plus `.score`, and the exact score-column name. The subsequent release-date check matched all 1,572 result rows. Keep model-group and version identity separate. The 1,109 keys include 216 keys with both equal and differing scores. Of the 500 version-and-score matches, 498 version strings matched literally and two after trimming. Use result rows for release checks because the archived cell counter compared a Boolean with a string. Two additional disjoint Vals ProofBench keys share the cited upstream, leaving 1,079 unresolved **across both scans**. The historical Space sensitivity mixed raw and normalized values and admitted excluded-fold donors for some absent keys. Exclude it from claims about independent augmentation.

For the proposed mathematics portfolio let $x_{mf}$ be an eligible raw performance proportion for exact version $m$ in family $f$, and $a_{mf}$ indicate a directly observed, protocol-compatible result. The target and direct coverage are

$$
Q_m=\tfrac{1}{4}\sum_{f=1}^4 x_{mf},\qquad C_m=\tfrac{1}{4}\sum_{f=1}^4 a_{mf}.
$$

A directly measured $Q_m$ requires $C_m=1$. Averaging only observed families changes the target. The releases are GSM8K main test, MATH Level 5 test, OTIS Mock AIME 2024–2025 and FrontierMath Tiers 1–3 v2 private. OTIS used Epoch bounds $(0.001,1)$ and FrontierMath $(0,0.95)$, so their processed scores cannot stand in for raw accuracy. The 352 nonanchor historical forecast targets split 45/58/167/82 across those families. They exclude the 637 absent grid cells.

The academic target is the separate vector $(x_{\mathrm{GSM8K}},x_{\mathrm{MMLU}},x_{\mathrm{BBH}},x_{\mathrm{GPQA\ Diamond}})$ for one version, with unavailable axes left blank. The panel contained 360 of 1,024 group-family cells. Two groups covered all four families and only one had a common version label. The own-run candidate screen chose `gpt-4o-mini-2024-07-18` by coverage then lexical tie-break. Its GSM8K template used ten examples against eight in the cited report. GPQA’s four repeated rows per available ID do not establish independent attempts. Neither candidate cleared the protocol checks. Both domain comparisons required complete compatible measurements on at least five versions from three developers. No ranking was computed.

## Evidence and reproducibility notes

The tracked experiment plan and result summaries retain original protocols and failure histories. The `eci_work/` paths in this report are local research artifacts, including raw arrays, manifests, scripts, diagnostics and original input snapshots; they are not part of the Git-tracked branch. Reproducibility on another machine requires distributing or regenerating those artifacts, preserving their pinned versions and access conditions. They are research records, not new benchmark executions.

Key machine-readable starting points are `eci_work/team-terra/eci-evidence-curves/contract/manifest.json`, `eci_work/team-terra/eci-evidence-curves/eci/common_native_25_30_50.csv`, `eci_work/team-terra/eci-evidence-curves/forecast/incremental/three_method_common_support.csv`, `eci_work/epoch_latest_20261216/dec16_saturation_filtering.json`, and `eci_work/epoch_latest_20261219/eee_latest_manifest.json`. The tracked [literature map](consolidated-evidence-index-literature.md) has a stated October 2026 reading cutoff; later ECI and lab-method sources are linked above, rather than silently presented as part of that earlier review.


### Recovering historical reports locally

The nine generated `report.md` files are archived at `eci_work/comp_indices_sources_20261219.zip` (SHA-256 `afc7281ccb5d1af3a2709bbc45ac339918c36815366a65d1b9576cc625ac9f31`). They cover saturation, evidence design and lower budgets, sparse ECI fits, forecasts, the forecast stress test, the crosswalk and both domain screens. The archive preserves their original paths, detailed tables and historical commands. Its checksum checks byte consistency only.

Some frozen manifests hash those reports. The portfolio verifier reads them, and the crosswalk and budget generators can recreate them. For historical verification, restore the originals from the repository root in a copy of the local workspace. The extraction skips existing files.

```sh
sha256sum eci_work/comp_indices_sources_20261219.zip
unzip -n eci_work/comp_indices_sources_20261219.zip
uv run --no-project python eci_work/team-terra/eci-evidence-curves/composite/verify_outputs.py
```

**Known failure on 19 December.** Before consolidation and after a byte-for-byte restore, the portfolio verifier reached the same stale hash for `eci_work/v11/blog/eci/draft/2026-12-01-eci-prior-fit-checks.md`. All other files in its local-artifact and shared-input hash lists matched after restoration. Full verification requires the pinned blog draft. The original manifest remains unchanged.
