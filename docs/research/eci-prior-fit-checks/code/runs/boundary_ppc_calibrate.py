"""Summarize converged own-model refits and their failed attempts."""

import argparse
import json

import boundary_ppc as bp
import numpy as np
from lib import ppc_checks as ppc
from scipy import stats


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('arm', choices=['L0', 'L1', 'L3'])
    a = p.parse_args()
    observed_path = bp.ROOT / f'boundary_ppc_refit_{a.arm}_observed.json'
    observed = json.loads(observed_path.read_text())['T']
    completed, errors, missing = [], [], []
    generators = {}
    for r in range(199):
        prefix = f'boundary_ppc_refit_{a.arm}_{r:03d}'
        path = bp.ROOT / f'{prefix}.json'
        gen_path = bp.ROOT / f'{prefix}_generator.json'
        if gen_path.exists():
            generators[r] = json.loads(gen_path.read_text())['generator']
        if not path.exists():
            missing.append(r)
        else:
            item = json.loads(path.read_text())
            (completed if item['status'] == 'complete' else errors).append(item)
    converged = [x for x in completed if x['converged']]
    failed = [x for x in completed if not x['converged']] + errors
    out = dict(arm=a.arm, target=199, completed=len(completed), errors=len(errors),
               converged=len(converged), nonconverged=len(completed)-len(converged),
               missing=missing, failed_indices=[x['r'] for x in failed],
               interim=len(converged) < 150, observed=observed,
               note='Own-model simulations refitted to the same dataset; screening is interim below 150 converged. Failure selection tests are exploratory and unadjusted. Nominal binomial intervals assume independent replicates; posterior-draw selection can create dependence.')
    if len(converged) >= 2:
        vals = [x['T'] for x in converged]
        out['max_t'] = ppc.max_t(observed, vals)
        out['statistics'] = {}
        for k in ppc.TNAMES:
            vec = np.array([x[k] for x in vals])
            q = np.quantile(vec, [.025, .05, .5, .95, .975])
            pval = out['max_t'][k]
            unadjusted_n = int(round(pval['p_unadjusted'] * (len(vec)+1) - 1))
            adjusted_n = int(round(pval['p_adjusted'] * (len(vec)+1) - 1))
            cp0 = stats.binomtest(unadjusted_n, len(vec)).proportion_ci(.95, 'exact')
            cp1 = stats.binomtest(adjusted_n, len(vec)).proportion_ci(.95, 'exact')
            out['statistics'][k] = dict(q025=float(q[0]), q05=float(q[1]), q50=float(q[2]),
                                        q95=float(q[3]), q975=float(q[4]),
                                        effect_sd=float((observed[k]-vec.mean())/vec.std(ddof=1)) if vec.std(ddof=1) else None,
                                        unadjusted_nominal_binomial95=[cp0.low, cp0.high],
                                        adjusted_nominal_binomial95=[cp1.low, cp1.high])
    tested = {}
    for k in ('expected_zero', 'expected_one', 'simulated_zero', 'simulated_one',
              'simulated_mean', 'mean_mu', 'max_kappa', 'shift0_mean', 'shift1_mean', 'position'):
        good = [generators[x['r']][k] for x in converged if x['r'] in generators]
        bad = [generators[x['r']][k] for x in failed if x['r'] in generators]
        if len(good) >= 3 and len(bad) >= 3:
            # L0 and L1 fix both shifts at zero, leaving no ranks to compare.
            constant = min(good + bad) == max(good + bad)
            p_value = None if constant else float(
                stats.mannwhitneyu(good, bad, alternative='two-sided').pvalue
            )
            tested[k] = dict(converged_n=len(good), failed_n=len(bad),
                             converged_median=float(np.median(good)), failed_median=float(np.median(bad)),
                             constant=constant, mann_whitney_p=p_value)
    out['failure_selection_exploratory'] = tested
    out['failure_selection_available'] = bool(tested)
    path = bp.ROOT / f'boundary_ppc_refit_{a.arm}_calibration.json'
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(out, indent=2, allow_nan=False) + '\n')
    tmp.replace(path)
    print(json.dumps(out, indent=2), flush=True)


if __name__ == '__main__':
    main()
