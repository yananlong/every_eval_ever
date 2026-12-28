"""Simulate boundary checks on the selected frozen-panel posteriors."""

import argparse
import json
import os
import time
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import special, stats

import likelihood_score as scorer
from lib import ppc_checks as ppc
from repair_pilot import digest, index_groups, load_panel

ROOT = Path('eci_work/boundary_ppc')
SELECTED = Path('eci_work/likelihood_pilot_retries/metric_v1/selected')
ARCHIVE = Path('eci_work/v11/ext/epoch_zip/benchmark_data.zip')
AUDIT = Path('eci_work/likelihood_pilot/counts/panel_eligibility.csv')
SEEDS = {'L0': 9626001, 'L1': 9626002, 'L2': 9626003, 'L3': 9626004}


def frozen():
    frame, eligibility, _ = load_panel(ARCHIVE)
    audit = pd.read_csv(AUDIT)
    if (not np.array_equal(audit.row, np.arange(len(frame)))
            or not audit[['model_id', 'benchmark_id']].equals(frame[['model_id', 'benchmark_id']])
            or not np.allclose(audit.processed_score, frame.performance, rtol=1e-12, atol=1e-12)
            or audit.random_baseline.isna().any()):
        raise ValueError('Frozen source audit disagrees with panel')
    return frame, eligibility, index_groups(frame, eligibility), audit


def selected(arm):
    manifest = pd.read_csv(SELECTED / 'selection_manifest.csv')
    row = manifest[(manifest.arm == arm) & (manifest.fold == 'full')]
    if len(row) != 1:
        raise ValueError('Selected posterior must be unique')
    row = row.iloc[0]
    path = Path(row.posterior)
    if digest(path) != row.posterior_sha256:
        raise ValueError('Selected posterior hash mismatch')
    with np.load(path, allow_pickle=False) as src:
        arrays = {k: src[k] for k in src.files}
    shape = arrays['general'].shape[:2]
    if shape != (4, 2000) or any(x.shape[:2] != shape for x in arrays.values()):
        raise ValueError('Unexpected selected posterior chain/draw shape')
    return arrays, row


def sample_observations(mu, kap, d0, d1, rng):
    """Sample endpoint atoms and the unweighted truncated beta interior."""
    v = scorer.conditional(mu, kap, d0, d1, moments=False)
    u = rng.random(mu.shape)
    zero = u < v['p0']
    one = (~zero) & (u < v['p0'] + v['p1'])
    interior = ~(zero | one)
    y = np.empty(mu.shape)
    y[zero], y[one] = ppc.EPS, 1 - ppc.EPS
    j = np.flatnonzero(interior)
    if j.size:
        a, b = v['a'].flat[j], v['b'].flat[j]
        q0, q1, qi = (np.exp(v[key].flat[j]) for key in ('l0', 'l1', 'li'))
        u2 = rng.random(j.size)
        lower = q0 + u2 * qi
        upper = q1 + (1 - u2) * qi
        left = lower <= upper
        x = np.empty(j.size)
        x[left] = special.betaincinv(a[left], b[left], lower[left])
        x[~left] = 1 - special.betaincinv(b[~left], a[~left], upper[~left])
        if not np.isfinite(x).all():
            raise ArithmeticError('Nonfinite truncated beta inverse')
        low, high = np.nextafter(ppc.EPS, 1.0), np.nextafter(1 - ppc.EPS, 0.0)
        corrected = int(((x <= ppc.EPS) | (x >= 1 - ppc.EPS)).sum())
        y.flat[j] = np.clip(x, low, high)
    else:
        corrected = 0
    return y, v, corrected


def batch_mcse(flags):
    """Batch-means Monte Carlo SE over four correlated posterior chains."""
    x = np.asarray(flags, dtype=float).reshape(4, -1)
    size = 100
    n = x.shape[1] // size
    if n < 2:
        return float('nan')
    batches = x[:, :n * size].reshape(-1, size).mean(axis=1)
    return float(batches.std(ddof=1) / np.sqrt(len(batches)))


def tail(flags):
    flags = np.asarray(flags, dtype=bool)
    n, k = flags.size, int(flags.sum())
    p, se = k / n, batch_mcse(flags)
    lo, hi = stats.binomtest(k, n).proportion_ci(confidence_level=.95, method='exact')
    return {'p': p, 'mcse_batch100': se, 'binomial_iid_95_low': lo,
            'binomial_iid_95_high': hi, 'exceedances': k}


def quant(values):
    return dict(zip(('q025', 'q05', 'q50', 'q95', 'q975'),
                    map(float, np.quantile(values, [.025, .05, .5, .95, .975]))))


def raw(arm, batch):
    started = time.monotonic()
    frame, el, indices, audit = frozen()
    samples, manifest = selected(arm)
    n, nd = len(frame), 8000
    rows = np.arange(n)
    y = np.clip(frame.performance.to_numpy(), ppc.EPS, 1 - ppc.EPS)
    observed0, observed1 = y <= ppc.EPS, y >= 1 - ppc.EPS
    rng = np.random.default_rng(SEEDS[arm])
    by_b = [np.flatnonzero(el.bi == b) for b in range(el.K)]
    groups = [np.arange(n), np.flatnonzero(audit.random_baseline.to_numpy() > 0),
              np.flatnonzero(audit.random_baseline.to_numpy() <= 0), *by_b]
    labels = [('all', 'all'), ('chance_baseline', 'positive'),
              ('chance_baseline', 'nonpositive'), *[('benchmark', x) for x in el.bench_names]]
    ng = len(groups)
    e0 = np.empty((nd, ng)); e1 = np.empty_like(e0)
    n0 = np.empty((nd, ng), dtype=np.int16); n1 = np.empty_like(n0)
    sum0, sum1 = np.zeros(n), np.zeros(n)
    norm_error = 0.0
    for c in range(4):
        for first in range(0, 2000, batch):
            stop = min(first + batch, 2000)
            s = {k: v[c, first:stop] for k, v in samples.items()}
            mu, kap, d0, d1 = scorer.predict(s, el, indices, rows, arm)
            p = scorer.conditional(mu, kap, d0, d1, moments=False)
            norm_error = max(norm_error, float(np.max(np.abs(p['p0'] + p['pi'] + p['p1'] - 1))))
            u = rng.random(mu.shape)
            z = u < p['p0']
            o = (~z) & (u < p['p0'] + p['p1'])
            sl = slice(c * 2000 + first, c * 2000 + stop)
            for g, ix in enumerate(groups):
                e0[sl, g], e1[sl, g] = p['p0'][:, ix].sum(1), p['p1'][:, ix].sum(1)
                n0[sl, g], n1[sl, g] = z[:, ix].sum(1), o[:, ix].sum(1)
            sum0 += p['p0'].sum(0); sum1 += p['p1'].sum(0)
        print(f'{arm}: chain {c + 1}/4', flush=True)
    p0, p1 = sum0 / nd, sum1 / nd
    saved = pd.read_csv(SELECTED / f'rows_{arm}_full.csv')
    if not np.array_equal(saved.row, rows):
        raise ValueError('Scorer row order mismatch')
    np.testing.assert_allclose(p0, saved.prob_zero, atol=5e-13, rtol=1e-10)
    np.testing.assert_allclose(p1, saved.prob_one, atol=5e-13, rtol=1e-10)
    with np.load(SELECTED / f'derived_{arm}_full.npz') as ds:
        np.testing.assert_allclose(e0[:, 0], ds['expected_zero_total'].reshape(-1), rtol=1e-11, atol=1e-11)
        np.testing.assert_allclose(e1[:, 0], ds['expected_one_total'].reshape(-1), rtol=1e-11, atol=1e-11)
    fixed0, fixed1 = e0.mean(0), e1.mean(0)
    nobs0 = np.array([observed0[ix].sum() for ix in groups])
    nobs1 = np.array([observed1[ix].sum() for ix in groups])
    t_obs = (nobs0 - fixed0)**2 / (fixed0 + 1) + (nobs1 - fixed1)**2 / (fixed1 + 1)
    t_rep = (n0 - fixed0)**2 / (fixed0 + 1) + (n1 - fixed1)**2 / (fixed1 + 1)
    original = pd.read_csv(SELECTED / 'ppc_summary.csv').set_index('arm').loc[arm]
    np.testing.assert_allclose([fixed0[0], fixed1[0], t_obs[0]],
                               [original.expected_zero, original.expected_one, original.T6], atol=2e-10)
    records = []
    for g, ((axis, name), ix) in enumerate(zip(labels, groups)):
        base = dict(arm=arm, axis=axis, group=name, n_rows=len(ix),
                    observed_zero=int(nobs0[g]), observed_one=int(nobs1[g]),
                    expected_zero=float(fixed0[g]), expected_one=float(fixed1[g]),
                    residual_zero=float(nobs0[g]-fixed0[g]), residual_one=float(nobs1[g]-fixed1[g]),
                    standardized_zero=float((nobs0[g]-fixed0[g])/np.sqrt(fixed0[g]+1)),
                    standardized_one=float((nobs1[g]-fixed1[g])/np.sqrt(fixed1[g]+1)))
        for metric, values, obs in [('zero', n0[:, g], nobs0[g]), ('one', n1[:, g], nobs1[g]),
                                    ('total', n0[:, g] + n1[:, g], nobs0[g] + nobs1[g]),
                                    ('T6_fixed', t_rep[:, g], t_obs[g]),
                                    ('expected_zero', e0[:, g], fixed0[g]),
                                    ('expected_one', e1[:, g], fixed1[g]),
                                    ('expected_total', e0[:, g] + e1[:, g], fixed0[g] + fixed1[g])]:
            rec = {**base, 'metric': metric, 'observed': float(obs), **quant(values)}
            if not metric.startswith('expected_'):
                for direction, flags in [('ge', values >= obs), ('le', values <= obs)]:
                    rec.update({direction + '_' + k: v for k, v in tail(flags).items()})
            records.append(rec)
    ROOT.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(records).to_csv(ROOT / f'boundary_ppc_raw_{arm}_summary.csv', index=False)
    row_out = saved[['row', 'model_id', 'benchmark_id', 'benchmark', 'observed', 'clipped_y',
                     'predictive_mean', 'predictive_variance', 'prob_zero', 'prob_one']].copy()
    row_out['random_baseline'] = audit.random_baseline
    row_out['zero_residual'] = observed0 - p0
    row_out['one_residual'] = observed1 - p1
    row_out['score_residual'] = (y - saved.predictive_mean) / np.sqrt(saved.predictive_variance)
    row_out.to_csv(ROOT / f'boundary_ppc_raw_{arm}_residuals.csv', index=False)
    np.savez_compressed(ROOT / f'boundary_ppc_raw_{arm}_draws.npz',
                        expected_zero=e0, expected_one=e1, replicated_zero=n0, replicated_one=n1,
                        group_axis=np.array([x[0] for x in labels]), group_name=np.array([x[1] for x in labels]),
                        observed_zero=nobs0, observed_one=nobs1)
    meta = dict(arm=arm, seed=SEEDS[arm], draws=nd, chains=4, rows=n, seconds=time.monotonic()-started,
                posterior=str(manifest.posterior), posterior_sha256=manifest.posterior_sha256,
                source_audit_sha256=digest(AUDIT), archive_sha256=digest(ARCHIVE),
                normalization_max_error=norm_error, verified_scorer_expected_counts_and_T6=True,
                raw_in_sample=True, refitted_reference=False,
                note='T6 and signed count residuals use fixed posterior-integrated expectations. Tail areas are raw in-sample PPC, not refit-calibrated p-values. Batch MCSE accounts for within-chain dependence approximately; exact binomial intervals assume independent draws and can be optimistic.')
    (ROOT / f'boundary_ppc_raw_{arm}_meta.json').write_text(json.dumps(meta, indent=2) + '\n')
    print(json.dumps(meta), flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('arm', choices=list(SEEDS))
    p.add_argument('--batch', type=int, default=40)
    a = p.parse_args()
    raw(a.arm, a.batch)


if __name__ == '__main__':
    main()
