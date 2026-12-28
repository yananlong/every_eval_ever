"""Plot raw benchmark endpoint residuals and predictive intervals."""

import os
from pathlib import Path

os.environ.setdefault(
    'MPLCONFIGDIR', str(Path('eci_work/boundary_ppc/boundary_ppc_mplcache').resolve())
)

import matplotlib
import numpy as np
import pandas as pd

matplotlib.use('Agg')
import matplotlib.pyplot as plt

import boundary_ppc as bp


def main():
    data = pd.concat([
        pd.read_csv(bp.ROOT / f'boundary_ppc_raw_{arm}_signed_summary.csv')
        for arm in bp.SEEDS
    ])
    data = data[data.axis == 'benchmark']
    fig, axes = plt.subplots(2, 4, figsize=(17, 13), sharey='row', constrained_layout=True)
    for row, side in enumerate(('zero', 'one')):
        subset = data[data.metric == side]
        order = (subset.groupby('group').observed_residual.apply(lambda x: x.abs().max())
                 .nlargest(18).sort_values().index)
        wanted = subset[subset.group.isin(order)]
        lo = min(float(wanted.signed_q05.min()), float(wanted.observed_residual.min()), 0.)
        hi = max(float(wanted.signed_q95.max()), float(wanted.observed_residual.max()), 0.)
        margin = max((hi-lo)*.06, .1)
        for col, arm in enumerate(bp.SEEDS):
            ax = axes[row, col]
            values = subset[subset.arm == arm].set_index('group').loc[order]
            pos = np.arange(len(order))
            ax.axvline(0, color='#8a8a8a', lw=.8, zorder=0)
            ax.hlines(pos, values.signed_q05, values.signed_q95, color='#7a99b2', lw=3)
            ax.scatter(values.observed_residual, pos, s=17, color='#aa5137', zorder=3)
            ax.set_xlim(lo-margin, hi+margin)
            ax.set_title(f'{arm}: {side} count', fontsize=11)
            ax.grid(axis='x', alpha=.18)
            ax.set_xlabel('Count minus expected count')
        axes[row, 0].set_yticks(np.arange(len(order)), order, fontsize=8)
    fig.suptitle('Benchmark boundary residuals and 90% predictive intervals\n'
                 'Dots: observed residual; bars: raw in-sample replicated residual', fontsize=14)
    fig.savefig(bp.ROOT / 'boundary_ppc_raw_residuals_compared.png', dpi=150)


if __name__ == '__main__':
    main()
