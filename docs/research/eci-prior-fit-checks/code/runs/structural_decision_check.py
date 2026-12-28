"""Check the exploratory combined-arm selection rule on synthetic summaries."""

import json
from pathlib import Path

import pandas as pd
import structural_decide as decision


def main():
    root = Path('eci_work/structural_repairs/validation/decision_check')
    for arm in ('curve', 'testlet'):
        for fold in ('full', '0', '1', '2', '3', '4'):
            path = root / 'fits' / arm / fold
            path.mkdir(parents=True, exist_ok=True)
            (path / 'status.json').write_text(json.dumps(dict(status='complete', passed=True)))
    smoke = root / 'smoke/combined/full'
    smoke.mkdir(parents=True, exist_ok=True)
    (smoke / 'status.json').write_text(json.dumps(dict(status='smoke_complete')))
    out = root / 'summary'
    out.mkdir(parents=True, exist_ok=True)
    ppc = pd.DataFrame([dict(arm='L3', T1=3., T2=2., T2_same_testlet=6.),
                        dict(arm='curve', T1=2., T2=2., T2_same_testlet=6.),
                        dict(arm='testlet', T1=3., T2=1., T2_same_testlet=4.)])
    ppc.to_csv(out / 'ppc.csv', index=False)
    paired = pd.DataFrame([dict(arm_a=arm, scope='all_available', group='all',
                                delta_elpd=5., model_cluster_se=3.) for arm in ('curve', 'testlet')])
    paired.to_csv(out / 'cv_paired.csv', index=False)
    decision.ROOT = root
    assert decision.main() == 0
    failed = root / 'fits/testlet/3/status.json'
    failed.write_text(json.dumps(dict(status='complete', passed=False)))
    assert decision.main() == 3
    failed.write_text(json.dumps(dict(status='complete', passed=True)))
    ppc.loc[ppc.arm == 'testlet', 'T2_same_testlet'] = 7.
    ppc.to_csv(out / 'ppc.csv', index=False)
    assert decision.main() == 3
    print('Combined selection requires all strict gates and both targeted improvements', flush=True)


if __name__ == '__main__':
    main()
