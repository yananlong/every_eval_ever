"""Check exported discrepancies, strict gates, and max-T calibration."""

import numpy as np
import pandas as pd

import boundary_ppc as bp
import boundary_ppc_refit as refit
from lib import ppc_checks as ppc


def main():
    for arm in bp.SEEDS:
        with np.load(bp.ROOT / f'boundary_ppc_raw_{arm}_draws.npz') as a, np.load(
                bp.ROOT / f'boundary_ppc_raw_{arm}_discrepancies.npz') as b:
            e0, e1 = a['expected_zero'].mean(0), a['expected_one'].mean(0)
            r0, r1 = a['replicated_zero'] - e0, a['replicated_one'] - e1
            np.testing.assert_allclose(b['replicated_T6_fixed'], r0*r0/(1+e0) + r1*r1/(1+e1))
            obs = (a['observed_zero']-e0)**2/(1+e0) + (a['observed_one']-e1)**2/(1+e1)
            table = pd.read_csv(bp.ROOT / f'boundary_ppc_raw_{arm}_summary.csv', float_precision='round_trip')
            table = table[table.metric == 'T6_fixed']
            np.testing.assert_allclose(table.observed, obs, rtol=0, atol=0)
            np.testing.assert_allclose(table.ge_p, (b['replicated_T6_fixed'] >= obs).mean(0), rtol=0, atol=0)
        print(arm, 'per-draw T6 and inclusive tails passed', flush=True)
    good = dict(chain_counts='[4]', failed_coordinates=0, nonfinite_coordinates=0, metric_errors='')
    assert refit.gate_ok(good)
    for key, val in [('chain_counts', '[3]'), ('failed_coordinates', 1),
                     ('nonfinite_coordinates', 1), ('metric_errors', 'error')]:
        assert not refit.gate_ok({**good, key: val})
    observed = {k: 100. for k in ppc.TNAMES}
    null = [{k: float(i+1) for k in ppc.TNAMES} for i in range(5)]
    result = ppc.max_t(observed, null)
    assert all(result[k]['p_adjusted'] == result[k]['p_unadjusted'] == 1/6 for k in ppc.TNAMES)
    print('strict gates and max-T reference passed', flush=True)


if __name__ == '__main__':
    main()
