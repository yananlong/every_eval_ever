"""Describe model-cluster uncertainty in frozen-control signed residual pairs."""

import json
from pathlib import Path

import numpy as np
import pandas as pd
from repair_pilot import load_panel
from structural_fit import ARCHIVE, SELECTED


def main():
    frame, eligible, folds = load_panel(ARCHIVE)
    control = pd.read_csv(SELECTED / 'rows_L3_full.csv')
    pairs = pd.read_csv(SELECTED / 'ppc_pairs_L3_full.csv')
    assert np.array_equal(control.row, np.arange(len(frame)))
    residual = (control.clipped_y - control.predictive_mean).to_numpy() / np.sqrt(control.predictive_variance)
    draws = 1000
    rng = np.random.default_rng(27122701)
    weights = rng.multinomial(eligible.M, np.full(eligible.M, 1 / eligible.M), size=draws)
    rs = np.full((draws, len(pairs)), np.nan)
    qs = np.full_like(rs, np.nan)
    for j, (a, b, ra, rb) in enumerate(eligible.pairs):
        assert pairs.benchmark_a.iloc[j] == eligible.bench_names[a]
        assert pairs.benchmark_b.iloc[j] == eligible.bench_names[b]
        assert np.array_equal(eligible.mi[ra], eligible.mi[rb])
        w = weights[:, eligible.mi[ra]]
        n = w.sum(axis=1)
        x, y = np.asarray(residual[ra]), np.asarray(residual[rb])
        wx, wy = (w * x).sum(axis=1), (w * y).sum(axis=1)
        with np.errstate(invalid='ignore', divide='ignore'):
            sxx = (w * x*x).sum(axis=1) - wx*wx/n
            syy = (w * y*y).sum(axis=1) - wy*wy/n
            sxy = (w * x*y).sum(axis=1) - wx*wy/n
            r = sxy / np.sqrt(sxx * syy)
        valid = (n > 3) & (sxx > 0) & (syy > 0) & np.isfinite(r)
        r = np.clip(r[valid], -.999, .999)
        rs[valid, j] = r
        qs[valid, j] = (n[valid] - 3) * np.arctanh(r)**2
    pair_output = pairs.copy()
    pair_output['bootstrap_valid'] = np.isfinite(rs).sum(axis=0)
    pair_output['bootstrap_r025'] = np.nanquantile(rs, .025, axis=0)
    pair_output['bootstrap_r975'] = np.nanquantile(rs, .975, axis=0)
    positive = np.where(np.isfinite(rs), rs > 0, np.nan)
    pair_output['bootstrap_fraction_positive'] = np.nanmean(positive, axis=0)
    result = []
    for category, group in pairs.groupby('category'):
        ix = group.index.to_numpy()
        metrics = dict(mean_q=np.nanmean(qs[:, ix], axis=1),
                       mean_r=np.nanmean(rs[:, ix], axis=1),
                       positive_share=np.nanmean(positive[:, ix], axis=1))
        for name, values in metrics.items():
            result.append(dict(category=category, measure=name, n_pairs=len(ix),
                               n_bootstrap=draws, q025=float(np.quantile(values, .025)),
                               median=float(np.median(values)), q975=float(np.quantile(values, .975))))
    out = Path('eci_work/structural_repairs/diagnosis')
    pair_output.to_csv(out / 'bootstrap_pairs.csv', index=False)
    table = pd.DataFrame(result)
    table.to_csv(out / 'bootstrap_strata.csv', index=False)
    (out / 'bootstrap_metadata.json').write_text(json.dumps(dict(
        seed=27122701, replicates=draws, resampling='model cluster, multinomial',
        caveat='Fitted residuals are fixed and no model is refit; intervals are descriptive, not calibrated tests.'
    ), indent=2) + '\n')
    print(table.to_string(index=False), flush=True)


if __name__ == '__main__':
    main()
