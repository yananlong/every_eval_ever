"""Export per-draw signed discrepancies and plot benchmark boundary residuals."""

import os
from pathlib import Path

os.environ.setdefault('MPLCONFIGDIR', str(Path('eci_work/boundary_ppc/boundary_ppc_mplcache').resolve()))

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

import boundary_ppc as bp


def main():
    for arm in bp.SEEDS:
        path = bp.ROOT / f'boundary_ppc_raw_{arm}_draws.npz'
        with np.load(path) as a:
            e0, e1 = a['expected_zero'], a['expected_one']
            n0, n1 = a['replicated_zero'], a['replicated_one']
            f0, f1 = e0.mean(0), e1.mean(0)
            r0, r1 = n0 - f0, n1 - f1
            t6 = r0*r0/(f0+1) + r1*r1/(f1+1)
            np.savez_compressed(bp.ROOT / f'boundary_ppc_raw_{arm}_discrepancies.npz',
                replicated_T6_fixed=t6, replicated_signed_zero_fixed=r0,
                replicated_signed_one_fixed=r1, replicated_signed_total_fixed=r0+r1,
                replicated_signed_zero_per_draw=n0-e0, replicated_signed_one_per_draw=n1-e1,
                group_axis=a['group_axis'], group_name=a['group_name'])
    allrows = []
    for arm in ('L0', 'L3'):
        x = pd.read_csv(bp.ROOT / f'boundary_ppc_raw_{arm}_summary.csv')
        allrows.append(x[(x.axis == 'benchmark') & (x.metric == 'zero')])
    data = pd.concat(allrows)
    pivot = data.pivot(index='group', columns='arm', values='residual_zero')
    order = pivot.abs().max(axis=1).sort_values(ascending=True).index
    fig, axes = plt.subplots(1, 2, figsize=(13, 18), sharey=True)
    for ax, arm in zip(axes, ('L0', 'L3')):
        subset = data[data.arm == arm].set_index('group').loc[order]
        pos = np.arange(len(order))
        ax.barh(pos, subset.residual_zero, color=np.where(subset.residual_zero >= 0, '#b8583a', '#416d92'))
        ax.axvline(0, color='black', lw=.8)
        ax.set_title(f'{arm}: observed zeros minus expected zeros')
        ax.set_xlabel('Count residual')
        ax.grid(axis='x', alpha=.25)
    axes[0].set_yticks(np.arange(len(order)), order, fontsize=7)
    fig.suptitle('Boundary residuals by benchmark: raw in-sample posterior predictive expectations', fontsize=12)
    fig.tight_layout()
    fig.savefig(bp.ROOT / 'boundary_ppc_raw_benchmark_residuals.png', dpi=160)


if __name__ == '__main__':
    main()
