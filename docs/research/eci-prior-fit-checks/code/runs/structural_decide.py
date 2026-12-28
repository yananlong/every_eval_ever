"""Apply the fixed exploratory rule for carrying the combined arm forward."""

import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path('eci_work/structural_repairs')


def main():
    required = [(arm, fold) for arm in ('curve', 'testlet')
                for fold in ('full', '0', '1', '2', '3', '4')]
    statuses = []
    for arm, fold in required:
        path = ROOT / 'fits' / arm / fold / 'status.json'
        if not path.exists():
            print('WAIT missing', arm, fold)
            return 2
        record = json.loads(path.read_text())
        if record['status'] != 'complete':
            print('WAIT', arm, fold, record['status'])
            return 2
        statuses.append(record)
    smoke = ROOT / 'smoke/combined/full/status.json'
    if not smoke.exists() or json.loads(smoke.read_text()).get('status') != 'smoke_complete':
        print('WAIT combined smoke')
        return 2
    outcome = dict(rule='Both isolated arms must pass all six strict gates, improve '
                   'their targeted full-panel T statistic, and achieve a positive '
                   'total matched W4 ELPD difference; this is an exploratory '
                   'screen chosen before seeing these candidate fits.')
    outcome['all_12_gates_passed'] = all(x.get('passed', False) for x in statuses)
    if outcome['all_12_gates_passed']:
        ppc = pd.read_csv(ROOT / 'summary/ppc.csv').set_index('arm')
        paired = pd.read_csv(ROOT / 'summary/cv_paired.csv')
        overall = paired[(paired.scope == 'all_available') & (paired.group == 'all')].set_index('arm_a')
        outcome.update(curve_t1=float(ppc.loc['curve', 'T1']),
                       control_t1=float(ppc.loc['L3', 'T1']),
                       testlet_t2=float(ppc.loc['testlet', 'T2']),
                       control_t2=float(ppc.loc['L3', 'T2']),
                       testlet_same_group_t2=float(ppc.loc['testlet', 'T2_same_testlet']),
                       control_same_group_t2=float(ppc.loc['L3', 'T2_same_testlet']),
                       curve_delta_elpd=float(overall.loc['curve', 'delta_elpd']),
                       testlet_delta_elpd=float(overall.loc['testlet', 'delta_elpd']),
                       curve_elpd_cluster_se=float(overall.loc['curve', 'model_cluster_se']),
                       testlet_elpd_cluster_se=float(overall.loc['testlet', 'model_cluster_se']))
        supported = (outcome['curve_t1'] < outcome['control_t1']
                     and outcome['testlet_t2'] < outcome['control_t2']
                     and outcome['testlet_same_group_t2'] < outcome['control_same_group_t2']
                     and outcome['curve_delta_elpd'] > 0
                     and outcome['testlet_delta_elpd'] > 0)
    else:
        supported = False
    outcome['decision'] = 'start_combined' if supported else 'do_not_start_combined'
    path = ROOT / 'summary/combined_decision.json'
    path.write_text(json.dumps(outcome, indent=2) + '\n')
    print(outcome['decision'].upper(), json.dumps(outcome), flush=True)
    return 0 if supported else 3


if __name__ == '__main__':
    sys.exit(main())
