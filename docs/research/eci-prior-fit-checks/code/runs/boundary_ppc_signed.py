"""Summarize signed boundary-count residuals and their predictive intervals."""

import pandas as pd

import boundary_ppc as bp


def main():
    for arm in bp.SEEDS:
        table = pd.read_csv(bp.ROOT / f'boundary_ppc_raw_{arm}_summary.csv')
        table = table[table.metric.isin(['zero', 'one', 'total'])].copy()
        table['expected'] = table.expected_zero.where(table.metric == 'zero', table.expected_one)
        total = table.metric == 'total'
        table.loc[total, 'expected'] = table.loc[total, 'expected_zero'] + table.loc[total, 'expected_one']
        table['observed_residual'] = table.observed - table.expected
        for q in ('q025', 'q05', 'q50', 'q95', 'q975'):
            table[f'signed_{q}'] = table[q] - table.expected
        columns = ['arm', 'axis', 'group', 'n_rows', 'metric', 'observed', 'expected',
                   'observed_residual', 'signed_q025', 'signed_q05', 'signed_q50',
                   'signed_q95', 'signed_q975', 'ge_p', 'ge_mcse_batch100',
                   'ge_binomial_iid_95_low', 'ge_binomial_iid_95_high']
        table[columns].to_csv(bp.ROOT / f'boundary_ppc_raw_{arm}_signed_summary.csv', index=False)


if __name__ == '__main__':
    main()
