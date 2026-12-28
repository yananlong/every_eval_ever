"""Write a machine-readable description of the frozen exploratory screen."""

import json
from pathlib import Path

import pandas as pd
from repair_pilot import TAX, W4, digest, load_panel
from structural_fit import ARCHIVE, SELECTED
from structural_model import (
    CURVE_BOUND,
    CURVE_RAW_SD,
    LOADING_SD,
    TESTLET_SD,
    indices_for,
)


def main():
    frame, eligible, folds = load_panel(ARCHIVE)
    groups = indices_for(frame, eligible)['declared_groups']
    selected = pd.read_csv(SELECTED / 'selection_manifest.csv', dtype={'fold': str})
    selected = selected[selected.arm == 'L3']
    record = dict(
        panel_rows=len(frame), archive_sha256=digest(ARCHIVE),
        taxonomy_sha256=digest(TAX), fold_mask_sha256=digest(W4 / 'folds.csv'),
        selected_control_manifest_sha256=digest(SELECTED / 'selection_manifest.csv'),
        selected_controls=selected[['fold', 'posterior', 'posterior_sha256']].to_dict('records'),
        observation='Exact L3 hierarchical signed endpoint-adjusted censored beta, clipping 0.001/0.999',
        base_structure='Common domain, developer, benchmark and capability priors from frozen L3',
        curve=dict(derivative='1 + 0.45*tanh(even_raw)*tanh(x/2) + 0.45*tanh(odd_raw)*tanh(x/2)^2',
                   coefficient_bound=CURVE_BOUND, raw_prior_sd=CURVE_RAW_SD,
                   minimum_derivative=1 - 2*CURVE_BOUND, anchored_value_and_slope='f(0)=0 and f\'(0)=1'),
        testlet=dict(groups=[dict(anchor=g[0], other_benchmarks=list(g[1:])) for g in groups],
                     common_factor_scale_prior=f'HalfNormal({TESTLET_SD})',
                     nonanchor_loading_prior=f'Normal(0,{LOADING_SD})',
                     factor_prior='independent standard normal per model and declared group',
                     caveat='First loading fixes orientation and common scale; weak overlap and '
                            'tradeoffs with domain effects can leave coefficients poorly identified.'),
        fitting=dict(chains=4, warmup=750, retained_draws_per_chain=2000,
                     target_acceptance=.99, max_tree_depth=12, fixed_control_posterior_metric=True,
                     covariance_shrinkage=.01,
                     gates='rank Rhat <=1.01, bulk and 5% tail ESS >=400, finite diagnostics, '
                           'zero divergences and depth hits, for sampled, effective and predictive coordinates'),
        caveats=[
            'The same panel informed the exploratory repair and W4 interpolation folds; no independent confirmation.',
            'T1-T7 values are descriptive; no candidate-specific refitted reference or recovery calibration is provided.',
            'Naive pair-correlation intervals ignore fitted-residual uncertainty, dependence and multiplicity.',
            'T6 reports aggregate clipped endpoint mass only; it does not establish endpoint calibration.',
            'Score proxies average expected scores over observed model/domain support and are not portfolio scores.',
            'The curve and one-factor testlet cannot represent every possible residual shape or signed correlation matrix.',
            'Full precision fold draws are used for diagnostics and predictions, streamed to volatile host RAM; only thinned fold samples persist.'
        ])
    path = Path('eci_work/structural_repairs/provenance.json')
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(record, indent=2) + '\n')
    print('Wrote', path)


if __name__ == '__main__':
    main()
