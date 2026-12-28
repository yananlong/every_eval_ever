"""Verify full-panel clipped predictive moments against the frozen scorer."""

import json
import sys

import numpy as np
import pandas as pd

import boundary_ppc as bp
import likelihood_score as scorer


def main():
    arm = sys.argv[1]
    frame, el, indices, _ = bp.frozen()
    samples, row = bp.selected(arm)
    rows = np.arange(len(frame))
    sums = np.zeros((2, len(frame)))
    per_draw_mean = np.empty((4, 2000))
    for c in range(4):
        for first in range(0, 2000, 40):
            stop = min(first + 40, 2000)
            s = {key: val[c, first:stop] for key, val in samples.items()}
            mu, kap, d0, d1 = scorer.predict(s, el, indices, rows, arm)
            v = scorer.conditional(mu, kap, d0, d1)
            sums[0] += v['mean'].sum(0)
            sums[1] += v['second'].sum(0)
            per_draw_mean[c, first:stop] = v['mean'].mean(1)
        print(arm, 'chain', c+1, flush=True)
    mean = sums[0] / 8000
    var = np.maximum(sums[1] / 8000 - mean*mean, np.finfo(float).tiny)
    table = pd.read_csv(bp.SELECTED / f'rows_{arm}_full.csv')
    with np.load(bp.SELECTED / f'derived_{arm}_full.npz') as derived:
        saved_draw_mean = derived['expected_score_mean']
    np.testing.assert_allclose(mean, table.predictive_mean, atol=2e-12, rtol=1e-11)
    np.testing.assert_allclose(var, table.predictive_variance, atol=2e-12, rtol=1e-10)
    np.testing.assert_allclose(per_draw_mean, saved_draw_mean, atol=2e-12, rtol=1e-11)
    result = dict(arm=arm, posterior_sha256=row.posterior_sha256, rows=len(rows), draws=8000,
                  max_row_mean_abs_error=float(np.max(np.abs(mean - table.predictive_mean))),
                  max_row_variance_abs_error=float(np.max(np.abs(var - table.predictive_variance))),
                  max_draw_mean_abs_error=float(np.max(np.abs(per_draw_mean - saved_draw_mean))),
                  verification='pass')
    (bp.ROOT / f'boundary_ppc_verify_{arm}.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result), flush=True)


if __name__ == '__main__':
    main()
