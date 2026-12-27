# Consolidated evidence index for Eval Cards

> Status: exploratory research/design proposal. This document intentionally preserves minute detail for critique and pruning. It does **not** modify the EEE schema, adapters, validators, datastore semantics, or Eval Cards production behavior.

The [literature review and reading ledger](consolidated-evidence-index-literature.md), updated on 2026-10-07, grounds the proposal in source-level methodology, numerical results and visually inspected figures. The Performance / Evidence / Robustness decomposition remains the leading product hypothesis, with estimator choice, evidence calibration and temporal comparability subject to the research gates below.

## Motivation

Eval Cards currently expose many heterogeneous benchmark results per model. This is valuable for transparency, but it leaves a recurring interpretation problem: users can inspect dozens or hundreds of scores without an obvious higher-level answer to questions such as:

- What does the total body of available evaluation evidence suggest about a model's capability in a declared domain?
- How much direct and independent evidence supports that conclusion?
- How much do repeated reports disagree?
- How sensitive is the apparent conclusion to reasonable choices about benchmark inclusion, normalization, and aggregation?
- How should a displayed summary evolve as benchmarks saturate and new benchmarks appear, without silently erasing historical comparability?

EEE is a sparse, hierarchical archive of reported performance claims whose metric semantics, evaluation configurations, benchmark families and provenance vary across observations, so a useful summary must explain both the capability represented by the aggregate and the evidence supporting that representation. The proposed **higher-dimensional consolidated evaluation field** therefore accompanies a central capability estimate with direct coverage, repeated-report disagreement and sensitivity to defensible construction choices, preserving access to the benchmark-level results that make the summary interpretable.

## Product constraint

The output must be suitable for display as a field on an Eval Card. That constrains the research direction heavily.

A successful design should:

1. produce a compact model x capability summary;
2. preserve drill-down to underlying evidence;
3. not conflate low capability with weak evidence;
4. not hide substantial source disagreement;
5. not imply precision unsupported by EEE's data structure;
6. remain interpretable to users who do not know the statistical machinery;
7. degrade gracefully when evidence is sparse;
8. avoid requiring arbitrary "trust scores" for organizations;
9. avoid silently imputing unobserved benchmark results;
10. avoid presenting one ranking as uniquely correct when plausible aggregation choices materially change model ordering.

A UI sketch could eventually resemble:

```text
Reasoning Index 74.2
95% confidence interval for the declared mean: 71.8-76.9
Evidence: support assessment pending
9 benchmark families | 4 reporting organizations
Cross-source disagreement: moderate
Within 2 reference-scale points of the baseline in 88% of weighted specifications
```

The underlying field should retain all primitive quantities used to render labels such as "strong" or "moderate."

## Core design principle

**Capability and evidential support must be different variables.**

A weakly documented high score provides limited support for a capability conclusion, with the reported value retained and the documentation gap represented in the evidence layer.

Likewise:

- multiple independent, concordant reports should generally increase precision;
- multiple credible but conflicting reports should generally increase heterogeneity or uncertainty;
- missing configuration information should usually weaken evidential support or increase uncertainty rather than mechanically subtracting capability points;
- an unevaluated benchmark should not be silently treated as a zero;
- a benchmark appearing many times through slices, composites, aliases, or repeated reporting should not automatically count as many independent pieces of evidence.

## Candidate set after adversarial filtering

Three ideas survive current critique. The first two are the preferred near-term project. The third is a higher-risk temporal extension.

### Candidate 1: Evidence-Calibrated Capability Index

For model `m` and declared capability `c`, define a vector-valued result:

```text
ECCI_mc = [
    theta_hat_mc,
    uncertainty_mc,
    direct_coverage_mc,
    replication_independence_mc,
    heterogeneity_mc,
    capability_coverage_mc
]
```

Where:

- `theta_hat_mc`: consolidated capability estimate;
- `uncertainty_mc`: statistical uncertainty around the estimate;
- `direct_coverage_mc`: how much of the current capability representation is supported by directly observed evaluations on the model;
- `replication_independence_mc`: how much repeated support comes from meaningfully distinct reporters / runs / evidence paths;
- `heterogeneity_mc`: degree of disagreement among nominally comparable observations;
- `capability_coverage_mc`: breadth of the declared capability represented by the contributing benchmark families.

#### Why this is preferable to trust-weighted averaging

A tempting approach is:

```text
consolidated_score = sum(score_i * trust_i) / sum(trust_i)
```

This should not be the default.

A scalar trust weight is difficult to interpret and validate because:

- source reputation is not identical to measurement reliability;
- a source can be strong on one benchmark family and weak on another;
- source selection is non-random;
- incomplete documentation and actual measurement error are different phenomena;
- the same organization may produce multiple reports that share infrastructure or assumptions;
- trust weights can mechanically suppress a real score rather than represent uncertainty about it.

A better abstraction is a measurement model over repeated observations.

A minimal conceptual form is:

```text
z_mbr = theta_mb + alpha_source(r),b + gamma_setup(r),b + epsilon_mbr
```

Where:

- `z_mbr` is a normalized observation for model `m`, benchmark `b`, report `r`;
- `theta_mb` is latent model-benchmark performance;
- `alpha_source(r),b` captures source-specific deviations where overlap permits estimation;
- `gamma_setup(r),b` captures identifiable evaluation-setup effects;
- `epsilon_mbr` captures residual variation.

This is only a conceptual starting point. The actual estimator should be selected after EDA establishes the observation grain, target and identifiable contrasts.

The estimator must first define the performance target: a fixed portfolio under a declared evaluation protocol, a mean across specified report conditions, or another explicitly bounded quantity. Source and setup effects require location constraints, an identifiable design and sufficient crossed observations, with graph connectivity serving as an initial diagnostic. A source that evaluates a distinctive subset of models or uses a distinctive setup can remain confounded with model selection or protocol effects even in a connected graph, and a fitted source effect consequently describes a conditional deviation rather than organizational accuracy or trustworthiness.

Uncertainty about the pooled mean and uncertainty when predicting another report have different targets, because a new report can add between-run or between-setup variation and its own measurement error. The [evidence-synthesis reading ledger](literature/evidence-synthesis.md) supports this distinction, while transferring random-effects methods to EEE requires defensible sampling variances, comparable outcomes and a dependency model. Version 0 should expose observed dispersion and support counts when those requirements cannot be established, with any inferential interval labelled by its target and assumptions.

#### Critical identifiability threat

The above model can fail if most model-benchmark-metric cells have only one observation, or if reporter overlap is too sparse.

If the data cannot identify source or setup effects, the system should fall back to simpler transparent quantities rather than overfit a hierarchical model.

A valid fallback may be:

- robust central tendency where repeated reports exist;
- explicit number of reports;
- explicit number of distinct reporting organizations;
- explicit direct benchmark-family coverage;
- explicit disagreement statistic where comparable repetitions exist;
- a low-support label or withheld inferential interval when the evidence cannot identify the requested uncertainty target.

#### Validation target

Learned evidence labels and source-aware adjustments must earn their interpretation through prediction and calibration, while descriptive support fields remain auditable properties of the observed archive.

A core test:

> Among model-benchmark cells with multiple reports, does evidence-aware synthesis improve prediction of a held-out reporter or later-arriving report relative to mean, median, first-report, or source-naive baselines?

If not, the complex evidence model should be simplified or rejected.

Successful prediction of later published reports supports the specified observed reporting population. Claims about unreported cells or the whole capability portfolio require explicit selection assumptions or additional evidence.

---

### Candidate 2: Stability-Aware Composite Index

Even perfectly measured benchmark scores do not determine a uniquely correct aggregate capability score.

There are defensible choices about:

- benchmark inclusion;
- benchmark-family balancing;
- treatment of benchmark slices;
- treatment of composites;
- normalization;
- score directionality;
- bounded versus unbounded metrics;
- duplicate / near-duplicate handling;
- redundancy adjustment;
- minimum-support thresholds;
- source aggregation;
- temporal inclusion windows;
- treatment of saturated benchmarks.

These choices can change rankings.

Instead of hiding this, define an admissible family of index constructions:

```text
A = {A_1, A_2, ..., A_K}
```

For each model-capability pair, report quantities such as:

```text
SACI_mc = [
    central_estimate,
    lower_specification_quantile,
    upper_specification_quantile,
    top_k_specification_share,
    specification_rank_range,
    specification_stability
]
```

This distinguishes:

1. **measurement uncertainty**: uncertainty in the observed evaluation evidence;
2. **evidence sparsity**: limited direct / independent support;
3. **aggregation ambiguity**: reasonable index-construction choices yield different conclusions.

These should not be collapsed into one undifferentiated error bar.

A specification share is the weighted fraction of the declared construction set that supports a stated outcome, such as top-k membership within a fixed model cohort. Calling that share a probability requires a separate probability model over specifications or sampling outcomes, so the default display should identify the construction set, its weights, the comparison cohort and the treatment of ties. Likewise, specification quantiles describe construction sensitivity, whereas confidence, credible and prediction intervals require their own inferential definitions. The composite-index and multiverse literature provides direct precedents for this separation ([CO01–CO03](literature/composite-methods.md)).

#### Admissible specification space

The major failure mode is an arbitrary multiverse.

The admissible set must be constrained before looking at which specification favors which model.

Reasonable axes may include:

- family-equal versus benchmark-equal weighting;
- with versus without redundancy shrinkage;
- robust location versus mean location for repeated reports;
- strict versus moderate benchmark inclusion thresholds;
- alternative defensible normalizations for metrics with known semantics;
- omission of one major family at a time.

Source-level and benchmark-family resampling belong in a separately declared sampling analysis, whose target population and dependency structure determine the resampling unit. Crossed source/family dependence, copied reports and small cluster counts can invalidate a simple bootstrap, while repeated computation on the observed archive alone cannot establish nominal coverage. Every construction should retain its exclusion decisions, failed fits and effective support, preventing a numerical summary from silently conditioning on successful specifications.

Unreasonable specifications should not be included merely to inflate a robustness analysis.

#### Validation target

A useful stability metric should anticipate real future movement.

A core test:

> Does a model-capability summary labelled "high stability" move less when genuinely new evaluation evidence arrives than a summary labelled "low stability"?

This is a predictive hypothesis about future updates, separate from the descriptive value of exposing present construction sensitivity. A failed backtest should remove the future-movement interpretation, while retaining the sensitivity view when the view helps users assess materially different conclusions. Multiverse and specification-curve methods motivate that disclosure without promising stability under future evidence ([CO02–CO03](literature/composite-methods.md)).

---

### Candidate 3: Dynamically Linked Capability Index

This candidate addresses continuity as benchmark portfolios evolve.

Suppose a capability index at time `t` is represented by:

```text
B_t = {b1, b2, b3, b4}
```

and later by:

```text
B_t+1 = {b3, b4, b5, b6}
```

A naive system either:

- freezes old benchmarks forever, preserving continuity while losing measurement quality; or
- replaces benchmarks aggressively, preserving contemporary relevance while breaking historical continuity.

A possible middle path is **dynamic scale linking** using models evaluated on both old and new benchmark portfolios as bridge observations.

This should be described as linking, not automatically as psychometric equating.

The resulting field might contain:

```text
DLCI_mct = [
    theta_hat_mct,
    linkage_uncertainty_mct,
    direct_fraction_mct,
    linked_fraction_mct,
    linkage_distance_mct
]
```

Example UI:

```text
Reasoning 67
Current-scale support: 62% direct / 38% linked
95% interval for the linked mean: 62.3-71.7 reference-scale points
```

#### Major threat: construct drift

Shared models do not imply that two benchmark portfolios measure the same construct.

A new benchmark can reorder models because it emphasizes a genuinely different capability, not merely because it is a harder measurement instrument.

Therefore the correct research question is:

> For which capability domains, if any, does EEE support stable longitudinal linking across changing benchmark portfolios?

A negative answer for some domains is acceptable and scientifically informative.

#### Gating condition

This candidate should not become the main implementation effort until linkability EDA shows:

- enough bridge models;
- enough ability-range coverage among bridge models;
- sufficient monotonicity / invariance of benchmark relationships;
- sufficient graph connectivity;
- acceptable drift under multi-link backtests.

---

## Preferred synthesis

The leading design is **Candidate 1 + Candidate 2**, with Candidate 3 treated as a later extension.

The user-facing field can be conceptualized as:

```text
ConsolidatedEvidenceIndex_mc = (
    Performance,
    Evidence,
    Robustness
)
```

With:

```text
Performance = (
    central_estimate,
    interval
)
```

```text
Evidence = (
    direct_coverage,
    reporting_organizations,
    provenance_clusters,
    dependency_assessment,
    repeated_support,
    heterogeneity,
    capability_coverage
)
```

```text
Robustness = (
    specification_stability,
    rank_stability,
    leave_family_out_sensitivity
)
```

The field should not necessarily expose every primitive number in the compact card. The backend should preserve them, while the UI can progressively disclose detail.

## Candidate data contract

This is illustrative only and must not be treated as a schema proposal yet.

```json
{
  "capability_id": "reasoning",
  "performance": {
    "estimate": 74.2,
    "interval": {
      "target": "mean under the declared portfolio and evaluation protocol",
      "kind": "confidence",
      "level": 0.95,
      "lower": 71.8,
      "upper": 76.9
    },
    "scale": {
      "name": "capability_index_v0",
      "min": 0,
      "max": 100
    }
  },
  "evidence": {
    "direct_benchmark_count": 14,
    "benchmark_family_count": 9,
    "reporting_organization_count": 4,
    "provenance_cluster_count": null,
    "dependency_assessment": "unassessed",
    "repeated_cell_count": 6,
    "direct_coverage": 0.79,
    "capability_coverage": 0.71,
    "heterogeneity": {
      "value": 0.18,
      "statistic": "TODO: select a comparable-cell dispersion statistic",
      "label_thresholds_version": "TODO",
      "interpretation": "moderate"
    },
    "documentation_support": {
      "value": 0.54,
      "note": "kept separate from performance"
    }
  },
  "robustness": {
    "construction_set_version": "TODO",
    "construction_weighting": "TODO: declare normalized specification weights",
    "comparison_cohort_version": "TODO",
    "specification_stability": 0.88,
    "stability_criterion": {
      "reference": "declared baseline on the common reference scale",
      "absolute_score_tolerance": 2.0
    },
    "specification_rank_range": [5, 11],
    "top_10_specification_share": 0.91,
    "leave_family_out_max_delta": 4.6
  },
  "linkage": {
    "enabled": false,
    "direct_fraction": 1.0,
    "linked_fraction": 0.0,
    "linkage_uncertainty": null
  },
  "provenance": {
    "snapshot_id": "TODO",
    "method_version": "exploratory-v0",
    "benchmark_set_version": "TODO",
    "generated_at": "TODO"
  }
}
```

Again, this is a research object sketch, not a request to modify the EEE schema.

All numerical examples in this document are illustrative, with no fitted EEE estimate behind the example scores, interval endpoints or labels. The prototype contract separates organization counts from assessed provenance clusters and labels the rank range and top-k share as descriptive specification outputs. A later inferential contract may add explicitly typed confidence, credible or prediction intervals after validation, while preserving the specification distribution separately.

## Benchmark inclusion protocol

"Which benchmarks belong in the index?" should be treated primarily as an eligibility and measurement problem, not as a novelty claim.

A benchmark should enter a capability aggregate only if it passes explicit checks such as:

1. **semantic relevance**: benchmark content plausibly measures the declared capability;
2. **metric interpretability**: metric direction and transformation are known;
3. **identity resolution**: the benchmark is not an unresolved alias or accidental duplicate;
4. **hierarchical placement**: slices and composites are not double counted as independent evidence;
5. **minimum support**: enough models / reports exist for the intended estimator;
6. **non-degenerate variation**: benchmark is not completely saturated or otherwise uninformative in the relevant model population;
7. **incremental information**: benchmark contributes information not fully duplicated by existing members;
8. **comparability diagnostics**: where repeated variants exist, setup instability is understood;
9. **temporal status**: benchmark age and saturation are recorded rather than silently ignored;
10. **capability taxonomy assignment**: benchmark-family membership is explicit and reviewable.

Eligibility and weight should remain separate.

Eligibility should connect the declared capability to the evaluated content, population, response format and scorer. Reproducibility across comparable reports supports that measurement, while external criterion checks address its relevance to the intended use. The [benchmark-validity ledger](literature/benchmark-validity.md) documents why stable scoring and broad rank correlation alone cannot establish construct validity.

The [construct-landscape review](literature/construct-landscape.md) organizes this claim chain as phenomenon, task, metric and interpretation. Its coding reliability varies sharply across fields, so construct rationale should remain separate from reporting provenance and should not immediately become a precise validity weight. Any new EEE classification protocol needs explicit definitions, independent double coding and a documented adjudication procedure before its labels support quantitative decisions.

A benchmark can be eligible but receive limited effective contribution because it is redundant, highly saturated, or weakly connected.

## Metric normalization

EEE contains heterogeneous metric semantics. A valid consolidated index cannot treat every numeric value as a percentage or apply one global transformation blindly.

Normalization should use metric metadata where available:

- directionality;
- minimum / maximum;
- canonical score representation;
- metric units;
- bounded versus unbounded scale;
- chance or reference baselines where defensible;
- benchmark-specific score semantics.

Possible transformations to compare experimentally include:

1. min-max normalization using defensible semantic bounds;
2. distance above a reference baseline;
3. empirical percentile transformation within an explicit comparison population;
4. robust z-scoring within benchmark;
5. rank transformation;
6. latent-variable transformation where identifiability is sufficient.

No single normalization should be selected before stress-testing rank and scale sensitivity.

Every empirical normalization also requires a pinned comparison population and reference distribution, because adding models can change percentiles, z-scores and empirical bounds even when an existing model's reported scores remain constant. Weighting and redundancy diagnostics should use the same declared population and matched support, with a separate audit of effective influence because equal coefficients can produce unequal aggregate emphasis when indicator variances and correlations differ ([CO04](literature/composite-methods.md)).

Out-of-range values must be treated as a data/semantics diagnostic, not silently clipped.

## Hierarchy and multiplicity

Raw result count is not independent evidence count.

Potential multiplicity sources include:

- benchmark composites;
- sub-benchmarks;
- slices;
- alternate benchmark names / aliases;
- multiple metrics on the same task;
- repeated reporting of the same underlying run;
- multiple sources copying the same original report;
- benchmark versions;
- model aliases;
- duplicated model deployments;
- leaderboard snapshots.

The aggregate should define a canonical leaf unit before weighting.

A preliminary conceptual weight factorization is:

```text
W_mb =
    W_family,b
  * W_redundancy,b
  * W_measurement,b
  * W_evidence,mb
```

Where:

- `W_family,b` prevents families with many leaves from dominating;
- `W_redundancy,b` represents marginal information rather than naive benchmark count;
- `W_measurement,b` reflects discrimination / saturation diagnostics;
- `W_evidence,mb` is model-benchmark specific and depends on support / uncertainty, not source prestige.

This factorization is exploratory. It may be rejected if it becomes too arbitrary or statistically unstable.

For a capability estimate tied to a fixed portfolio, the target benchmark-family weights should be common across models, with evidence support displayed alongside the estimate. Model-specific evidence weighting changes which benchmarks determine each model's score and can therefore change the measured target, even when the weights are described as precision adjustments. Such weighting requires an explicit estimator model and a sensitivity comparison against common target weights, while missing-score renormalization must identify the resulting observed-portfolio target and restrict comparisons when models have materially different coverage.

## Missingness

EEE's reporting process plausibly creates selected coverage, with the mechanism to be investigated against a pinned snapshot.

Potential drivers of which model–benchmark cells become observable include:

- age;
- visibility;
- cost;
- API availability;
- benchmark relevance;
- organizational incentives;
- source preferences;
- expected competitiveness;
- benchmark release date.

Therefore:

- absent scores must not be interpreted as zero;
- matrix completion must not silently populate production index values;
- model-based prediction can be used diagnostically or for sensitivity analysis, but imputed values must be visually and statistically distinguishable from direct observations;
- published aggregates should preferably condition on observed support or propagate explicit prediction uncertainty.

A missingness model may itself become useful for sensitivity analysis.

The eligible cell population must distinguish inapplicable evaluations and structural absence from genuinely absent or potentially undisclosed scores before any reporting-propensity analysis is fitted.

An observed reporting-propensity model can characterize associations between coverage and recorded metadata, while dependence on an unobserved score remains an assumption requiring sensitivity analysis. A directly observed subset can still be selectively favorable, so directness and unbiasedness must be assessed separately, with matched-portfolio comparisons and explicit reporting-selection scenarios preceding any claim that an observed-subset aggregate represents the whole capability portfolio.

## Evidence dimensions

The evidence layer should avoid becoming one arbitrary second composite.

Primitive dimensions should remain available.

### Directness

How much of the displayed estimate is based on direct observations of the model on benchmarks currently contributing to the capability representation?

### Independence

How much support comes from evidence paths that are meaningfully distinct?

Potential dependence sources:

- same organization;
- same evaluation harness;
- same model endpoint;
- same original leaderboard copied by multiple downstream sources;
- same underlying run;
- same benchmark family.

A simple count of URLs is not an independence measure.

Distinct organizations should initially be counted as organizations, and provenance should group copied results and shared runs into identifiable evidence clusters. Dependence from common prompts, harnesses, model endpoints or benchmark items can remain across those clusters, so any effective-independent-support quantity requires a documented covariance or resampling model. Where dependence cannot be estimated, the card should report provenance diversity and unresolved dependency rather than label the organization count independent evidence.

### Replication

How many model-benchmark-metric cells contain repeated observations?

Repeated support can increase confidence only if repetitions are sufficiently independent and comparable.

### Heterogeneity

How much do comparable observations disagree?

Heterogeneity should be displayed rather than averaged away.

Start with descriptive disagreement in interpretable score units within comparable cells, and estimate model-based heterogeneity only when outcome comparability, variances and dependence permit it. Sparse repeats may leave a disagreement label unavailable even when a fitted variance is zero.

Potential measures:

- robust within-cell range;
- median absolute deviation;
- random-effects tau;
- posterior predictive dispersion;
- fraction exceeding benchmark-specific comparability threshold.

### Coverage

Coverage should be explicitly defined at multiple grains:

- benchmark count;
- benchmark-family count;
- capability taxonomy coverage;
- direct weight mass observed;
- source coverage.

A model with 50 scores from one narrow benchmark family should not appear more broadly supported than a model with 10 well-distributed families.

### Documentation support

Current completeness/reproducibility signals can inform evidence interpretation, but they should not directly become capability penalties.

Documentation support may affect:

- confidence;
- usability;
- ability to compare setups;
- strength of claims about reproducibility.

## Robustness dimensions

The robustness layer should quantify how sensitive conclusions are to defensible design choices.

Candidate perturbations:

- leave one benchmark out;
- leave one benchmark family out;
- leave one reporting source out;
- resample benchmark families where a declared sampling analysis justifies the cluster structure;
- resample provenance clusters where a declared sampling analysis justifies the dependency model;
- alternate family weighting;
- alternate metric normalization;
- include / exclude high-saturation benchmarks;
- include / exclude low-documentation reports;
- robust versus mean pooling for repeated reports;
- alternative redundancy shrinkage;
- alternative minimum-overlap thresholds.

Potential outputs:

- median score across specifications;
- 5th/95th percentile score;
- specification rank range;
- top-k specification share;
- pairwise specification share;
- maximum leave-family-out shift;
- share of specifications reversing a comparison against nearby competitors.

Score quantiles should be calculated only across constructions with a common score meaning or an explicitly justified mapping, because different normalizations can change the unit and target. For differently scaled specifications, compare ranks or pairwise orderings within a fixed cohort and retain the underlying scores separately. A score tolerance, tie rule and comparison target must accompany any claim of specification stability, and statistical resampling results should remain distinguishable from these construction summaries.

## Dynamic linking extension

If later pursued, temporal linking should explicitly represent indirectness.

A linked estimate should be expressed on one declared reference scale, with direct and linked support retained as provenance attributes and linking uncertainty propagated into that scale. The direct and linked fractions describe the declared support accounting, with an additive score decomposition used only when an explicit estimator defines components and weights that reconstruct the estimate.

Longer link chains require uncertainty propagation and drift diagnostics, with multiple paths providing useful consistency checks when their shared calibration errors are accounted for. Path count alone cannot establish independent information, and bridge models require pinned model identities, evaluation protocols and coverage of the relevant ability range. The [scale-linking reading ledger](literature/scale-linking.md) distinguishes shared-model linking, psychometric equating and item-level anchor calibration, whose data requirements differ materially.

When a bridge fails the declared subgroup, range or temporal checks, retain the version-specific direct scores and withhold the affected linked comparison.

Possible diagnostic graph:

- nodes: benchmark portfolio versions;
- edges: bridge-model overlap sufficient for linking;
- edge attributes: sample size, ability-range coverage, transformation stability, invariance diagnostics;
- path uncertainty: propagated over links.

A future "calibration panel" could deliberately evaluate a stable set of models across newly introduced benchmarks to maintain stronger links, but this would be an operational extension beyond passive EEE aggregation.

## Highest-priority EDA

The next scientific step is not to implement a production formula. It is to determine whether the candidate quantities are identifiable in current EEE data.

### 1. Grain reconciliation

Quantify counts at:

- atomic fact row;
- model x benchmark x metric;
- model x benchmark x metric x source;
- composite;
- family;
- slice;
- canonical benchmark;
- displayed result.

Goal: prove exactly what "one observation" means.

### 2. Repeated-observation structure

For each canonical model-benchmark-metric cell:

- number of reports;
- number of distinct organizations;
- number of distinct source URLs;
- number of distinct configurations;
- number of distinct evaluation timestamps;
- first-party / third-party composition.

Primary question: is source-aware synthesis statistically estimable?

### 3. Cross-source overlap graph

Construct bipartite / multipartite graphs linking:

- sources;
- models;
- benchmarks;
- benchmark families.

Analyze:

- connected components;
- articulation nodes;
- degree distribution;
- source concentration;
- overlap sufficient for source-effect estimation.

Include evaluation-setup identities and provenance clusters in these diagnostics. For every proposed source or setup contrast, inspect design rank and overlap under the chosen reference constraints, then test leverage and sensitivity to influential bridge sources.

Primary question: can source effects be separated from source selection?

### 4. Within-cell versus between-model variation

For benchmark-metric cells with repetition:

- within-model repeated-report variance;
- between-model variance;
- source-specific residuals;
- setup-specific residuals.

Primary question: does repeated-result disagreement materially affect conclusions?

### 5. Missingness topology

Model the probability of a reported score conditional on:

- model developer;
- model release period;
- benchmark;
- benchmark family;
- reporting organization;
- model popularity / evaluation density;
- first-party versus third-party status.

Primary question: how selected is the observed matrix?

### 6. Metric semantics audit

Quantify:

- unit frequencies;
- direction metadata coverage;
- bound metadata coverage;
- canonical-score coverage;
- out-of-bound values;
- incompatible metric groups;
- percentage-looking values outside [0, 100].

Primary question: which metrics can be safely normalized together?

### 7. Hierarchy / identity audit

Quantify:

- composite-to-leaf relations;
- benchmark aliases;
- naming near-duplicates;
- slice multiplicity;
- metric duplicates;
- model aliases.

Primary question: how much naive double counting exists?

### 8. Redundancy analysis

On matched model intersections only and with minimum sample-size thresholds:

- Pearson correlation where scale assumptions are defensible;
- Spearman correlation;
- rank agreement;
- residual correlation after capability-family effects;
- clustering;
- effective dimensionality.

Primary question: how much independent measurement information do nominally different benchmarks add?

### 9. Saturation / discrimination

For each benchmark:

- score spread;
- ceiling / floor mass;
- frontier-model spread;
- temporal trend;
- pairwise separability;
- discrimination around relevant model ranges.

Primary question: which benchmarks remain informative?

### 10. Aggregation sensitivity

Compare simple baselines first:

- unweighted normalized mean;
- family-balanced mean;
- median;
- rank average / Borda-style baseline;
- PCA / factor diagnostic;
- simple Bayesian / random-effects model if justified.

Perturb:

- normalization;
- family weighting;
- source choice;
- benchmark dropout;
- redundancy treatment.

Primary question: how unstable are model conclusions before adding sophisticated machinery?

### 11. Evidence calibration

Where later observations or repeated reports are available:

- fit on earlier / partial evidence;
- predict held-out / later evidence;
- evaluate interval coverage;
- evaluate error as a function of proposed evidence support.

Primary question: does "strong evidence" actually predict lower future error?

### 12. Temporal linkability

For Candidate 3:

- benchmark-pair model overlap matrix;
- temporal benchmark-overlap graph;
- bridge-model sample size;
- ability-range coverage;
- transformation monotonicity;
- subgroup invariance;
- single-chain versus multi-link drift;
- hold-new-benchmark-out prediction.

Primary question: can any capability sustain longitudinal linking?

## Baselines

Any method should be compared with deliberately simple baselines.

Minimum baselines:

1. equal-weight normalized mean;
2. family-balanced normalized mean;
3. median of normalized benchmark scores;
4. rank aggregation;
5. best-supported-only aggregation;
6. first-report (earliest available report per cell);
7. source-naive pooling of repeated reports;
8. no consolidation: raw Eval Cards presentation.

Optional diagnostics:

9. PCA / factor scores;
10. IRT / latent trait model on coherent subsets;
11. Bradley-Terry / pairwise model on co-observed models;
12. matrix completion used only as sensitivity analysis.

## Candidate evaluation criteria

The preferred method should be judged on more than rank correlation.

### Predictive validity

Can the index predict held-out:

- benchmark results;
- reporters;
- future reports;
- benchmark families?

### Calibration

Do uncertainty intervals achieve nominal coverage?

Observed-report holdouts directly assess intervals for observed reports under the specified reporting process, using splits that hold out entire provenance clusters, model families or time windows as appropriate. Coverage of a mean parameter or latent outcome requires a defensible reference target, such as controlled simulations with known parameters or independently supported repeated measurements that account for reference uncertainty. Report interval width and the validation population alongside coverage. Close-model comparisons should also be checked for practical and statistical separation, because high whole-cohort rank correlation can coexist with unreliable local orderings.

Normalization reference distributions, eligibility thresholds, latent dimensionality, imputation, anchor selection and estimator tuning must be fitted or selected using training information. Ability profiles require out-of-family tests before a fitted low-dimensional structure is transferred to newly arriving models.

### Robustness

How much do scores / ranks change under defensible perturbations?

### Data efficiency

How quickly does uncertainty shrink as evidence accumulates?

### Interpretability

Can a user understand why a displayed score has high or low support?

### Provenance fidelity

Can every displayed component be traced to contributing observations?

### Graceful degradation

Does the field remain honest when:

- only one benchmark is available;
- only one reporting organization is available;
- metrics are incomparable;
- benchmark taxonomy is uncertain;
- repeated reports disagree strongly?

### External validity

Where appropriate, compare against external preference / capability indicators, but do not assume one external leaderboard is ground truth.

## Kill criteria

The project should be simplified or stopped if any of the following hold.

### Kill complex source modelling if

- reporter overlap is too sparse to estimate source effects;
- held-out prediction does not improve over robust averaging;
- source-effect estimates are dominated by source/model selection confounding;
- posterior / interval calibration remains poor.

### Kill elaborate evidence scoring if

- evidence labels do not predict future error or uncertainty;
- support dimensions collapse to raw benchmark count;
- results are highly sensitive to arbitrary evidence-weight choices.

### Simplify the robustness display if

- admissible specification definitions cannot be made outcome-independent;
- robustness summaries are less interpretable than direct sensitivity plots.

Remove a predictive stability label if H4 fails, preserving a descriptive sensitivity view when the current conclusions depend materially on construction choices. The choice between a compact robustness label and a direct sensitivity plot should follow user interpretation tests and decision value.

### Kill dynamic linking if

- temporal overlap graph is too sparse;
- bridge models cover only a narrow frontier range;
- benchmark relationships exhibit strong non-invariance;
- linking uncertainty grows too rapidly;
- capability construct drift dominates scale drift.

### Kill universal capability aggregation if

- within-capability benchmarks fail to support a coherent common construct;
- reasonable taxonomies imply incompatible rankings;
- one scalar consistently obscures decision-relevant tradeoffs.

## Novelty positioning

The project should **not** claim novelty for:

- generic composite indices;
- benchmark health scoring;
- benchmark subset selection;
- rank aggregation;
- IRT;
- Bradley-Terry models;
- random-effects meta-analysis;
- generic sensitivity analysis;
- benchmark redundancy detection.

Those areas have substantial existing literature.

The reviewed [AI aggregation sources](literature/ai-aggregation.md) already provide latent capability profiles and task-subset recovery. In *From Benchmarks to Skills*, the factor-score mean has Spearman correlation .73 with Arena for 13 overlapping models, while a simple task average reaches about .86, so a more structured representation does not automatically yield a better scalar summary. The [scale-linking sources](literature/scale-linking.md) also provide close comparators: *A Rosetta Stone for AI Benchmarks* estimates a shared latent scale from aggregate scores on overlapping models, whereas *Growing Pains* extends an item-response scale through fixed item parameters and new anchor responses. The proposed analysis must distinguish aggregate-score inputs from the response-level data required by item calibration. Compatible instance-level records could support a separate experiment, with item identity, shared protocols and calibration overlap checked explicitly.

The published [general-scales study](literature/general-scales.md) adds explicit demand annotations, individual-model ability profiles and prediction across held-out benchmarks. Its demand-based random forest achieves weighted AUROC/ECE .747/.038 on that benchmark-held-out split, while fitted ability curves extend beyond observed demand levels through a heavily weighted artificial anchor. The supplement also acknowledges battery dependence in dominant slicing. These results motivate interpretable capability scales while leaving population transport, calibrated scale spacing and stability under future battery changes to separate tests.

The [HELM and construct-validity readings](literature/helm-and-construct.md) further constrain interpretation. HELM's OPT HellaSwag accuracies of 79.1%, 54.8% and 30.2% come from different adaptation protocols that also vary zero-shot/five-shot prompting, so the contrast supports protocol-aware comparison rather than an isolated answer-layout effect. Kearns's exploratory thesis reports lower transformed-score test MSE for a structured factor model than its PCA comparator, but the difference is nonsignificant under its reported test. A capability label should consequently state the measurement and validation supporting its interpretation, with descriptive factor structure kept distinct from construct validity.

The [adaptive-benchmarking readings](literature/adaptive-benchmarking.md) distinguish two further targets. *Fluid Language Model Benchmarking* changes the administered question subset while reporting benchmark-specific IRT ability; *Active Evaluation Acquisition* reconstructs a fixed dataset-balanced score from acquired and predicted outcomes. Neither target is the future-report target proposed for ECCI. Fluid's attempted single scale across six benchmarks obscured one model's declining TruthfulQA accuracy, reinforcing the need to inspect domain-specific failures before accepting a universal factor summary.

The current integration target is:

> A provenance-aware, evidence-calibrated composite evaluation field for a heterogeneous live AI evaluation repository, separating model capability estimates from evidential support and aggregation robustness.

A stronger temporal extension is:

> Dynamic scale linking across evolving benchmark portfolios with explicit direct-versus-linked support and propagated linkage uncertainty.

The temporal claim should remain secondary until linkability EDA supports it. Existing work already covers latent skill profiles, sparse benchmark-score prediction and extensible benchmark calibration, and aggregate shared-model scale estimation is particularly close to DLCI, so the three provisional method names organize design alternatives without establishing novelty. The [literature synthesis](consolidated-evidence-index-literature.md) maps those overlaps and confines any prospective contribution to demonstrated provenance-aware inference and useful uncertainty disclosure on EEE's actual observation structure.

## Main research hypotheses

All hypotheses are currently exploratory.

### H1: Evidence-aware aggregation improves predictive validity

For model-benchmark cells with repeated observations, an evidence-aware estimator will improve held-out-report prediction and interval calibration relative to mean / median aggregation.

### H2: Evidence support is empirically calibrated

Models / capability estimates with higher measured evidence support will show lower subsequent prediction error and more reliable uncertainty intervals.

### H3: Aggregation ambiguity is substantial

A non-trivial fraction of model rank differences will reverse under defensible benchmark-family, normalization, and source-aggregation choices.

### H4: Robustness metrics predict future movement

Indices labelled more stable under the admissible specification set will move less when new real evaluation evidence is added.

### H5: Dynamic linking is domain-dependent

Some capability domains will admit stable longitudinal linking across benchmark generations, while others will fail because of construct drift or inadequate bridge structure.

## Possible method versions

### Version 0: transparent deterministic baseline

No learned source effects.

For each capability:

1. canonicalize benchmark / model / metric identities;
2. select eligible benchmark leaves;
3. normalize scores using metric semantics;
4. pool repeated comparable observations with robust location;
5. family-balance benchmark contributions;
6. output central aggregate;
7. output direct evidence counts / coverage;
8. output observed heterogeneity;
9. evaluate a declared construction set for sensitivity, adding cluster resampling only where the sampling target and dependency structure justify inference.

This version is likely implementable fastest and is the required baseline for all more complex models.

### Version 1: hierarchical repeated-report model

Add:

- source random effects where overlap supports them;
- configuration effects where identifiable;
- benchmark-level residual heterogeneity;
- posterior uncertainty propagation into capability aggregate.

### Version 2: redundancy-aware capability model

Add:

- benchmark redundancy shrinkage;
- effective information mass;
- latent structure diagnostic.

### Version 3: dynamic linked scale

Add:

- versioned benchmark portfolios;
- bridge models;
- link uncertainty;
- direct-versus-linked support.

Each estimator extension should justify its complexity against the simpler version on the declared prediction and calibration targets, while descriptive evidence and sensitivity fields should also be evaluated for auditability and user decision value.

## Proposed staged research plan

### Stage A: EDA and identifiability

Pin the EEE/Eval Cards snapshot and build a protocol-compatible panel for a provisional overall score and domain profile. Reconcile exact model versions and deployments, benchmark releases and slices, metrics and evaluation settings. Trace each report to the underlying run and flag copies, independent reports and unresolved provenance. The November ECI panel is the diagnostic reference for Stage C. The EEE panel needs its own support assessment.

Deliverables

- grain map;
- repeated-result distributions;
- source-overlap graph;
- missingness map;
- metric-semantics audit;
- hierarchy / alias audit;
- redundancy analysis;
- saturation analysis;
- baseline aggregation sensitivity;
- temporal linkability graph.

Freeze the eligible domains, benchmark families, comparison cohort and primary comparison before viewing rankings. Measure connectivity, directly observed target weight, support by performance band and the overlap that could distinguish capability, developer, lineage and protocol effects. Record exclusions and unsupported cells at the same grain as the score target. These checks determine which baselines can be reported and which effects can be estimated.

### Stage B: baseline composite

Implement Version 0 for supported EEE domains and the declared overall portfolio. Let $p_{mb}$ denote the expected performance proportion for model $m$ on benchmark $b$ under its specified evaluation protocol. Use scores on a common, interpretable proportion scale. Let $B_{df}$ be the eligible benchmark set in family $f$ within domain $d$, $F_d$ the families in the domain, and $D$ the declared domains. Freeze family assignments and weights.

$$
P_{md} = \frac{100}{|F_d|} \sum_{f\in F_d} \frac{1}{|B_{df}|} \sum_{b\in B_{df}} p_{mb},
\qquad P_m = \frac{1}{|D|} \sum_{d\in D} P_{md}.
$$

The domain and overall scores give expected protocol performance on a 0–100 scale for the named portfolios, with equal weight across families within domains and equal weight across domains overall. Use eligible directly measured scores for the baseline. For incomplete portfolios, report observed target weight and defensible bounds or abstain. Additional observed-only summaries require the retained portfolio and weights to be shown explicitly. For a supported model-based challenger, calculate the same targets in each joint posterior draw and expose the weight supported by modeling assumptions.

Deliverables

- supported overall and domain estimates, with evidence beside each estimate;
- evidence primitive fields;
- construction sensitivity and, where justified, separately labelled cluster-resampling inference;
- validation suite;
- card rendering mock.

Use Version 0 as the comparison point for the measurement repairs. Retain raw report access and explicit support and abstention rules for each score.

### Stage C: measurement and evidence model

The ECI audit found persistent curve-shape and residual-dependence failures after adding developer or family offsets and a boundary-mass component. Good marginal held-out coverage can coexist with those failures. Prior sensitivity concentrated at the low end and also appeared in the sparse-mask pilot. Benchmark deletions or a two-model scale moved some comparisons, and the ceiling and clipping audit exposed uneven benchmark screening. Use these findings to set the order of model and score checks. [ECI experiment plan and recorded deviations](eci-prior-fit-checks/experiment-plan.md) · [Research report](comp_indices.md)

#### Structural repair screen

Run the five-arm exploratory screen on the same pinned November ECI panel and W4 folds. Use the same processed November scores and observation clipping for every arm. Each arm uses the screen's regularized control and the same eligible developer-by-benchmark offsets. Compare with published Epoch and earlier W7 fits only as historical context for the screen. [Screen implementation](eci-prior-fit-checks/code/runs/repair_pilot.py)

For model $m$ and benchmark $b$, let $g_m\sim N(0,1)$ be general capability and $h_{m,d(b)}$ a partially pooled offset for an eligible taxonomy domain. The term $u_{j(m),b}$ is the offset for an eligible developer-by-benchmark cell, and $v_{m,t(b)}$ is a partially pooled effect for a model and its benchmark's declared testlet. The benchmark intercept is $\alpha_b$, its slope is $\exp(\beta_b)>0$, and $\kappa_b>0$ is its Beta concentration. Offset terms outside their eligible sets are zero. The likelihood uses a sigmoid mean clipped to $[10^{-6},1-10^{-6}]$ for numerical stability.

$$
x_{mb}=g_m+h_{m,d(b)},\qquad
\eta_{mb}=\alpha_b+\exp(\beta_b) f_b(x_{mb})+u_{j(m),b}+\lambda_b v_{m,t(b)},
$$

$$
\mu_{mb}=\operatorname{clip}\bigl(\operatorname{logit}^{-1}(\eta_{mb}),10^{-6},1-10^{-6}\bigr),\qquad
y_{mb}\sim\operatorname{Beta}\bigl(\mu_{mb}\kappa_b,(1-\mu_{mb})\kappa_b\bigr).
$$

The scalar arm sets both domain and testlet effects to zero and uses $f_b(x)=x$. The domain arm adds $h$. The testlet and curved arms each extend the domain arm, adding the testlet term or the monotone curve, respectively. The combined arm uses both additions. Testlet pairs use unit loadings and larger groups fix the first loading at $+1$, with signed loadings for the remaining benchmarks. The curve smooths changes between four positive slopes at $-1,0,1$, with geometric mean slope one and $f_b(0)=0$. These choices set orientation and regularize the fit. Use recovery to establish which domain and testlet effects the panel can distinguish.

Compare pointwise held-out log predictive score, score error, predictive interval coverage and width on matched W4 rows. Report differences with uncertainty, calibration by benchmark and performance stratum, all fold failures and the keys that supported each comparison. Estimate preprocessing or tuning choices inside training data whenever they depend on outcomes. W4 tests interpolation by withholding 2,704 cells from models with at least six rows on the same panel used for diagnosis. Follow it with whole-family or lineage holdouts where a training-only calibration route exists.

#### Fit and recovery

For the control and each converged candidate carried forward, draw 199 datasets from that model's own fitted posterior predictive distribution on the frozen observation pattern. Refit that model to every replicate using its original preprocessing and convergence rules. Recompute the original checks for curve shape (T1), local dependence (T2), dispersion (T3), time drift (T4), developer-by-benchmark offsets (T5), boundary mass (T6) and per-model fit (T7). Use each model's own refitted reference and report max-T adjustment at the historical 0.01 screening level, effect sizes and residual graphics. Keep counts for caps, failed refits and exclusions, and test whether failures select particular draws or datasets. A reference with fewer than 150 converged refits is interim. [Original check definitions and calibration](eci-prior-fit-checks/experiment-plan.md#m5-check-statistics-t1-to-t7)

Inspect signed residual correlations and their uncertainties within and across declared testlets and domains. T2 uses squared Fisher-transformed correlations, so it loses the direction. Plant positive and negative dependencies, domain tradeoffs, developer or protocol offsets, nonlinear curves and endpoint effects under the actual overlap pattern. Test whether the fits recover the generating expected scores, pairwise gaps and effects, and whether the checks detect practically important misses. Where unit-loading pairs leave material negative dependence, evaluate an identifiable signed alternative on the same simulations and a fresh holdout. Use observed overlap and simulations to distinguish plausible capability structure from method effects. Fit explicit source and setup heterogeneity only where crossed independent runs support it.

Before calling a repair adequate, require credible refit diagnostics and recovery, acceptable held-out calibration and predictive performance, and residual discrepancies within prespecified tolerances. Assess the sensitivity of each check to the planted misses before interpreting a pass. After the raw-score experiment and robustness checks, test the frozen procedure on protocol-compatible independent EEE runs or a later snapshot with enough support. Report overlap losses and uncertainty at the domain, cohort and pair level.

#### Raw-score ceilings, saturation and quality

Make this a distinct experiment after the processed-score screen. Return to raw, protocol-verified values on a pinned panel. For verified success counts $k_{mb}$ out of $n_{mb}$, use a beta-binomial with mean proportion $p_{mb}$ and benchmark concentration $\phi_b$.

$$
 p_{mb}=L_b+(U_b-L_b)\operatorname{logit}^{-1}(\eta_{mb}),\qquad
 k_{mb}\sim\operatorname{BetaBinomial}\bigl(n_{mb},p_{mb}\phi_b,(1-p_{mb})\phi_b\bigr).
$$

Here $L_b<U_b$ are the mean curve's lower and upper asymptotes. For continuous aggregate proportions, use an interior likelihood with a mechanism for documented rounding or a point-mass component for genuine endpoints. Record endpoint semantics and denominator provenance. Use a count likelihood only for verified numerators and denominators.

Compare documented fixed asymptotes, uncertain asymptotes with regularizing priors informed by protocol and prior-predictive checks, and a reference using the valid metric range. Constrain uncertain asymptotes to that range and compare priors concentrated near documented limits with broader priors. Inspect how much the data distinguish asymptotes from slope and precision. Use matched raw-score outcomes to compare held-out prediction, boundary calibration and effects on score gaps. Apply the same candidate-specific checking principle as in the structural screen, with endpoint and dispersion checks appropriate to each likelihood.

Freeze review criteria for construct, protocol and scorer quality. Track unknown quality separately and audit eligibility near screening thresholds. Screen discrimination separately in declared frontier and legacy cohorts, accounting for tied scores, test size and shared items. Compare the effects of keeping, grouping or excluding flagged families, and measure lost direct weight and connectivity. Retain legacy evidence where it supports a declared lower-range target and clears that target's quality checks. Use screening to guide checks of actual held-out discrimination and residuals.

#### Low-end and score support

Refit under plausible weak, regularizing and partially pooled capability priors. Check prior and posterior predictions, shifts relative to interval widths, domain and overall score coverage and comparison changes for low-performing, sparse and frontier strata. Check how much legacy evidence is lost through screening. Treat unstable and prior-dominated coordinates as insufficiently supported. Keep the reported portfolio scale on expected protocol performance. If a linked latent scale is needed later, use a broadly supported reference cohort with overlap and invariance checks, and stress-test deletion of bridges and changes in reference composition.

### Stage D: robustness model

After the Stage A support preflight and Stage B baseline, test H3 on one declared EEE capability domain. Bring a Stage C challenger into the comparison once its measurement checks and the common support preflight permit it. The public ECI benchmark-selection study fitted 82 deletion scenarios. Its EEE mirror retains Epoch's matrix, and the EEE-only attempt lacked the original inclusion and anchor support. Use a new EEE portfolio with audited support. [Public ECI benchmark-selection study](eci-prior-fit-checks/experiment-plan.md#m11a-anchor-sensitivity-block-wa-exploratory-no-gate-revision-log-r28)

The design adapts two disclosed lab practices. [Anthropic](https://assets.claude.com/27d60918d218125e7504bc7354c4b4626ec56b11.pdf#page=38) drops a random fifth of benchmarks, refits and re-pins anchors, reporting absolute positions and local differences from previous releases. [OpenAI](https://deploymentsafety.openai.com/gpt-6-2-astra-sol/capabilities-on-tracked-categories) groups versions with shared tasks for weighting and resampling. [Google DeepMind](https://deepmind-media.storage.googleapis.com/gemini/gemini_4_safety_report.pdf#page=76) reports bootstrap refits for GCI v1 and uses the revised GCI v2 in a [material-capability-change assessment](https://storage.googleapis.com/deepmind-media/gemini/gemini_4_carbon_safety_report.pdf#page=13). Their private data, fit details and decision thresholds do not validate or calibrate an EEE index.

#### Target and support preflight

Freeze the domain, score snapshot and hashes, model configurations, metrics, evaluation settings, benchmark versions, source lineage, comparison cohort, common portfolio weights and primary model pair before examining pilot outcomes. Fix a decision-relevant gap margin, tie and abstention rules, minimum support and tolerable sensitivity; their numerical values are not yet chosen. Mark the study exploratory, including any comparison chosen after viewing ECI results.

For each intervention, the primary descriptive outcome is the number of sampled portfolios in which the posterior-median gap for the named pair reverses sign relative to the full portfolio. Report ties, unsupported cases, changes relative to the practical margin, and named family deletions separately. A reversal shows sensitivity under that perturbation; no reversal describes only the scenarios that could be evaluated. Before fitting, check that the groups can affect the comparison, both methods can be evaluated and can each plausibly win, and missing outcomes and abstentions are counted. If the test cannot discriminate, revise the panel or report a descriptive analysis without a robustness verdict.

Build an overlap map for shared items or templates, benchmark lineage, parent/slice relationships, evaluator or rubric, and copied upstream runs. Select one representative per near-duplicate cluster for the primary panel when feasible. Deduplicate retained evidence or specify a justified dependence or weighting model: dropping related versions together does not remove duplication from the retained likelihood. Prespecify alternative groupings for uncertain links. Check metric and protocol compatibility, effective independent counts, model-by-benchmark connectivity, anchor and bridge support, saturation and the directly measured target weight. If support is inadequate, report the gap and acquire crossed measurements before estimating a general score.

Analyze two interventions separately:

1. **Withdraw evidence for a fixed target.** Hide a group's observations from fitting but keep its tasks and weights in the portfolio target. Estimating the omitted contribution requires external calibration or a declared prediction model with joint uncertainty. Otherwise withhold the full-portfolio score or give justified bounds and report unsupported weight. A prediction is not a new independent observation.
2. **Change the portfolio.** Remove the group from the target and renormalize retained weights using a frozen rule. Report the new coverage and interpretation. Common units or anchors do not by themselves make the changed construct equivalent to the original.

#### Scenario design and analysis

Compare the family-balanced observed-score baseline with one identified Bayesian measurement model on the same panel and under the same information constraints. For fixed-target withdrawal, the observed baseline may yield bounds or abstain where removed values are needed. Label any Bayesian estimate of the missing contribution as model-based, and distinguish an ECI-like latent score from a weighted portfolio score.

For at least five overlap groups, let the drop size be `max(1, floor(0.20 * number_of_groups + 0.5))`. Draw up to 20 distinct group subsets uniformly without replacement from the possible subsets of that size; enumerate them all if fewer than 20 exist. Use separate seeds for scenario selection and fitting. Also prespecify a small set of whole-family deletions independently of the observed rankings. A family deletion removes any overlap group touching that family; record spillover into other families and its weight. If fewer than five groups are available, use named deletions and report random-drop sensitivity as unassessed. This pilot checks feasibility and cannot provide precise tail quantiles. Choose any larger scenario count from the decision's required precision and compute budget before scaling up.

Include targeted source-lineage and benchmark deletions where they can probe provenance and bridge sensitivity. Report resulting losses of coverage and common support alongside any movement in pairwise gaps or probabilities.

For the full panel and each retained basket, refit the same Bayesian likelihood, prior construction and preprocessing using observed evidence, re-estimating learned parameters unless external calibration is explicitly fixed. Check prior predictive behavior, posterior predictive residuals, divergences, effective sample sizes and convergence. Record direct target weight, connectivity, prior-dominated scores and extrapolation. The portfolio scale follows the target weights and protocol units in Stage B. If a separately reported latent scale is linked, use the same prespecified broad reference cohort and verify bridge support and measurement invariance in every relevant scenario.

For each evaluable basket, report each named model's posterior median and 90% credible interval, its paired gap to the fixed comparator computed within each joint draw, and the posterior probability that the gap exceeds the chosen margin. Show absolute positions and local gaps separately. Keep the model cohort and tie rules fixed; mark unsupported models instead of silently changing the comparison set.

Alongside the full-panel result, show targeted deletions and the range of basket-level posterior medians, gap summaries and decision changes. These ranges describe the specified deletion design; credible intervals remain conditional on one basket. Do not pool draws or pair independent refits to manufacture a posterior for the change across baskets without a justified joint model. Report scenario-selection Monte Carlo uncertainty separately from posterior sampling uncertainty when the scenario count supports it.

Save the input and overlap-map digests, scenario manifest, cohort and weights, priors, sampler configuration, per-attempt seeds, diagnostics, fit status, measured coverage and joint draws or reproducible equivalents. Count every planned scenario, including failures, caps, skips, disconnected graphs and prior-only comparisons; preserve original failures and technical retries. Time a representative fit and budget the pilot, retries and storage before scaling it up.

#### Decision and validation

Proceed with the Bayesian pilot when the baseline and challenger have a common supported panel and declared success, failure and abstention rules. Otherwise revise the panel or use the observed baseline with explicit missingness. Expose any material change and its evidence or portfolio intervention. A robustness claim requires the margin and acceptable reversal and missing-case rules to be fixed before the relevant outcomes; a stable score can still arise from a misspecified model.

For predictive claims, hide test outcomes from preprocessing, fitting, calibration and tuning, and test separately on held-out model families, source lineages or future observations appropriate to the claim. A wholly new benchmark needs a declared calibration or prediction route. A future-update stability label requires a separate backtest. Trend, acceleration and threshold applications additionally require versioned scales, release-date and model-selection rules, bridge and invariance checks, and validation against a relevant external outcome.

### Stage E: temporal linking

Only if Stage A linkability is favorable.

Deliverables:

- bridge graph;
- invariance tests;
- link transformations;
- uncertainty propagation;
- historical backtest.

Decision: whether historical continuity can be supported for any capability.

### Later evidence-budget pilot

Start once the measurement repairs support the 0–100 expected-performance targets in Stage B. Freeze a panel with at least three independent, protocol-compatible benchmark families per evaluated model-by-domain cell. In each cell, reveal zero, one and two families using nested, outcome-blind masks. Hold at least one additional family out at all three budgets for paired evaluation on common outcomes. With zero revealed families, the target model may still have evidence in its other domains and other training models may have evidence in the target domain. Run a separate whole-domain evidence withdrawal across the fitting cohort to assess transfer with fixed target weights. Prespecify the external calibration or metadata-based prediction route for that case and count abstentions where the route is unavailable.

Compare direct sparse fitting, PKPS and low-rank completion with matched information, including donor, reference and auxiliary-data costs. Include a separate arm for newly vetted independent EEE evidence. Nest tuning and donor selection inside training splits. Report common-support loss, prediction and interval coverage, score and decision errors, measured target weight and abstentions by budget. Keep predictions visibly identified and use independent EEE runs or later observations to confirm any claimed evidence saving.

## UI principles

The field should be understandable at three levels.

### Compact card

Example:

```text
Reasoning 74.2
Evidence: support assessment pending | Robustness: descriptive
```

### Expanded summary

Example:

```text
Reasoning 74.2
95% confidence interval for the declared mean: [71.8, 76.9]
9 benchmark families
4 reporting organizations
Moderate cross-source disagreement
88% of weighted specifications within 2 reference-scale points of baseline
```

### Full evidence view

Expose:

- contributing benchmarks;
- source counts;
- direct observations;
- normalization;
- benchmark weights;
- uncertainty decomposition;
- sensitivity analyses;
- exclusions and reasons;
- method version;
- snapshot / timestamp.

No summary label should be impossible to audit back to primitives.

## Terminology

Preferred provisional names:

- **Consolidated Evidence Index (CEI)**
- **Evidence-Calibrated Capability Index (ECCI)**
- **Stability-Aware Composite Index (SACI)**
- **Dynamically Linked Capability Index (DLCI)**

Current recommendation:

- user-facing umbrella: **Consolidated Evidence Index**;
- research method: **Evidence-Calibrated Capability Index**;
- robustness companion: **Stability-Aware Composite Index**;
- later temporal extension: **Dynamically Linked Capability Index**.

Avoid:

- "trust score";
- "truth score";
- "universal intelligence score";
- "benchmark quality score" as the main contribution;
- "equated score" unless psychometric equivalence assumptions are actually demonstrated.

## Open questions

1. What is the canonical capability taxonomy?
2. Who assigns benchmarks to capabilities, and how is disagreement handled?
3. What is the minimum model count for including a benchmark?
4. What is the minimum reporter overlap for learning source effects?
5. What constitutes an independent reporter when multiple sites copy one underlying source?
6. Should first-party and third-party evidence be modeled differently or only labelled?
7. How should model aliases / deployments be handled?
8. How should benchmark version changes be represented?
9. How should composite benchmarks and slices be prevented from double counting?
10. What normalization is defensible for unbounded metrics?
11. Should score scales be absolute, percentile-based, or latent?
12. How should saturation influence inclusion versus weight?
13. How should redundancy influence weight without over-penalizing legitimate convergent validity?
14. What minimum evidence is required to display an aggregate at all?
15. Should low-support capability scores be hidden, greyed out, or shown with warnings?
16. How should evidence support be binned into UI labels?
17. How often should the index be recomputed?
18. How are historical values versioned when methodology changes?
19. Which changes create a new index version?
20. Should the site expose current score and historical score snapshots?
21. Can future benchmark additions be used as pre-registered validation sets for support calibration?
22. How much product complexity is acceptable before the field becomes less useful than raw benchmark results?

## Non-goals

This proposal does not aim to:

- declare one globally correct AI ranking;
- replace benchmark-level Eval Cards;
- hide benchmark disagreement;
- infer missing results as facts;
- establish trustworthiness of organizations;
- certify model safety;
- collapse heterogeneous capabilities into one universal intelligence number;
- change EEE's core reporting principle of recording source data faithfully.

The consolidated index should remain an **interpretive layer over reported evidence**, not a mutation of the underlying EEE records.

## Immediate next decision

Freeze the EEE scoring panel and publish the supported overall and domain baselines with their coverage and abstentions. Use the pinned November screen to decide which structural candidates earn full refit checks, then run the separate raw-score ceiling and quality experiment. Decide whether a supported candidate improves measurement and preserves meaningful pairwise conclusions across prior choices and lineage or portfolio deletions. Where the panel or the repair falls short, report the affected score, comparison or missing support. Report the baseline wherever direct evidence supports it. Defer further imputation until the measurement repairs are credible on the intended targets.

## Review status

Current research assessment:

- Evidence-Calibrated Capability Index: strongest overall candidate.
- Stability-Aware Composite Index: strongest robustness companion.
- Dynamically Linked Capability Index: high-upside, high-risk temporal extension.
- Novelty status: an integration hypothesis narrowed by direct prior art, with no first-of-kind claim established.
- Evidence status: literature-grounded design constraints alongside exploratory EEE hypotheses, with a source-level methodology, numerical and figure-reading ledger dated 2026-10-07.
- Required next step is a supported EEE scoring baseline and diagnosis-led measurement repair, followed by independent confirmation and a matched evidence-budget pilot when the targets are credible.
