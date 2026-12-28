"""Describe frozen L3 residual shape and signed dependence on declared groups."""

from pathlib import Path

import numpy as np
import pandas as pd
from repair_pilot import TAX, digest, index_groups, load_panel

ROOT = Path('eci_work/structural_repairs')
SELECTED = Path('eci_work/likelihood_pilot_retries/metric_v1/selected')
ARCHIVE = Path('eci_work/v11/ext/epoch_zip/benchmark_data.zip')


def main():
    out = ROOT / 'diagnosis'
    out.mkdir(parents=True, exist_ok=True)
    manifest = pd.read_csv(SELECTED / 'selection_manifest.csv')
    selected = manifest[(manifest.arm == 'L3') & (manifest.fold == 'full')].iloc[0]
    posterior = Path(selected.posterior)
    if digest(posterior) != selected.posterior_sha256:
        raise ValueError('Selected control checksum mismatch')
    frame, eligible, folds = load_panel(ARCHIVE)
    indices = index_groups(frame, eligible)
    control = pd.read_csv(SELECTED / 'rows_L3_full.csv')
    if not np.array_equal(control.row, np.arange(len(frame))):
        raise ValueError('Control row order mismatch')
    with np.load(posterior) as draws:
        general = draws['general'].mean(axis=(0, 1))
        domain = (draws['domain'] * draws['domain_sd'][:, :, None]).mean(axis=(0, 1))
    ability = general[eligible.mi] + np.append(domain, 0)[indices['domain']]
    z = (control.clipped_y - control.predictive_mean).to_numpy() / np.sqrt(
        control.predictive_variance.to_numpy()
    )
    bins, contrasts = [], []
    for order_name, x in [('general', general[eligible.mi]), ('domain', ability)]:
        for b in eligible.t1_bench:
            ix = eligible.rows_of_bench[b]
            ix = ix[np.argsort(x[ix], kind='stable')]
            means, ns = [], []
            for i, block in enumerate(np.array_split(ix, 4)):
                n, mu = len(block), float(z[block].mean())
                means.append(mu)
                ns.append(n)
                bins.append(dict(order=order_name, benchmark=eligible.bench_names[b],
                                 bin=i + 1, n=n, mean_z=mu,
                                 low_ability=float(x[block].min()),
                                 high_ability=float(x[block].max())))
            contrasts.append(dict(order=order_name, benchmark=eligible.bench_names[b],
                                  n=len(ix), q=float(np.dot(ns, np.square(means))),
                                  quadratic=(means[0] - means[1] - means[2] + means[3]) / 2,
                                  cubic=(-means[0] + 3*means[1] - 3*means[2] + means[3]) / 6,
                                  **{f'z{i+1}': val for i, val in enumerate(means)}))
    pd.DataFrame(bins).to_csv(out / 'shape_bins.csv', index=False)
    pd.DataFrame(contrasts).sort_values('q', ascending=False).to_csv(
        out / 'shape_contrasts.csv', index=False
    )
    pairs = pd.read_csv(SELECTED / 'ppc_pairs_L3_full.csv')
    tax = pd.read_csv(TAX).set_index('benchmark').primary_domain
    pairs['domain_a'] = pairs.benchmark_a.map(tax)
    pairs['domain_b'] = pairs.benchmark_b.map(tax)
    fisher = np.arctanh(np.clip(pairs.signed_r, -.999, .999))
    radius = 1.96 / np.sqrt(pairs.n_shared - 3)
    pairs['r_lower_95_naive'] = np.tanh(fisher - radius)
    pairs['r_upper_95_naive'] = np.tanh(fisher + radius)
    pairs.to_csv(out / 'signed_pairs.csv', index=False)
    strata = pairs.groupby('category', sort=True).agg(
        n_pairs=('q', 'size'), mean_q=('q', 'mean'), median_r=('signed_r', 'median'),
        mean_r=('signed_r', 'mean'), n_positive=('signed_r', lambda a: int((a > 0).sum())),
        n_negative=('signed_r', lambda a: int((a < 0).sum())),
        n_interval_positive=('r_lower_95_naive', lambda a: int((a > 0).sum())),
        n_interval_negative=('r_upper_95_naive', lambda a: int((a < 0).sum()))
    ).reset_index()
    strata.to_csv(out / 'signed_strata.csv', index=False)
    domain_ok = ~pairs.domain_a.str.startswith(('Unclassified', 'No specific subject'))
    pairs['eligible_same_domain'] = domain_ok & (pairs.domain_a == pairs.domain_b)
    crossed = pairs.groupby(['category', 'eligible_same_domain'], sort=True).agg(
        n_pairs=('q', 'size'), mean_q=('q', 'mean'), mean_r=('signed_r', 'mean'),
        n_positive=('signed_r', lambda a: int((a > 0).sum())),
        n_negative=('signed_r', lambda a: int((a < 0).sum()))
    ).reset_index()
    crossed.to_csv(out / 'testlet_domain_strata.csv', index=False)
    same_domain = pairs[pairs.eligible_same_domain].groupby('domain_a').agg(
        n_pairs=('q', 'size'), mean_q=('q', 'mean'), mean_r=('signed_r', 'mean'),
        n_positive=('signed_r', lambda a: int((a > 0).sum())),
        n_negative=('signed_r', lambda a: int((a < 0).sum()))
    ).reset_index().sort_values('n_pairs', ascending=False)
    same_domain.to_csv(out / 'within_domain_strata.csv', index=False)
    pd.DataFrame([dict(posterior=str(posterior), sha256=selected.posterior_sha256,
                       n_rows=len(frame), n_eligible_benchmarks=len(eligible.t1_bench),
                       n_pairs=len(pairs), n_testlet_pairs=int((pairs.category == 'same_testlet').sum()))]
                 ).to_json(out / 'manifest.json', orient='records', indent=2)
    print(strata.to_string(index=False), flush=True)
    print('\nCrossed testlet/domain strata:', flush=True)
    print(crossed.to_string(index=False), flush=True)
    print('\nLargest same-testlet residual correlations:', flush=True)
    print(pairs[pairs.category == 'same_testlet'].sort_values('q', ascending=False)
          [['benchmark_a','benchmark_b','n_shared','signed_r','r_lower_95_naive',
            'r_upper_95_naive','q']].to_string(index=False), flush=True)
    print('\nLargest T1 benchmark shapes, general ordering:', flush=True)
    result = pd.DataFrame(contrasts)
    print(result[result.order == 'general'].nlargest(12, 'q').to_string(index=False), flush=True)


if __name__ == '__main__':
    main()
