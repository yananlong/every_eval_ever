"""Check summary joins using explicitly provisional control-subset predictions."""

import json
import shutil
from pathlib import Path

import pandas as pd
import structural_summarize as summarize
from repair_pilot import load_panel
from structural_fit import ARCHIVE


def main():
    root = Path('eci_work/structural_repairs/validation/summary_check')
    base = Path('eci_work/structural_repairs/validation')
    frame, _, _ = load_panel(ARCHIVE)
    for fold in ('full', '0'):
        src = base / f'pipeline_{fold}'
        dest = root / 'fits/curve' / fold
        dest.mkdir(parents=True, exist_ok=True)
        names = [f'rows_curve_{fold}.csv', f'derived_curve_{fold}.npz', f'source_curve_{fold}.json']
        if fold == 'full':
            names.extend(['ppc_curve_full.csv', 'ppc_benchmarks_curve_full.csv',
                          'ppc_pairs_curve_full.csv'])
        for name in names:
            shutil.copyfile(src / name, dest / name)
        source = dest / f'source_curve_{fold}.json'
        info = json.loads(source.read_text())
        info['fit_metadata']['model_labels'] = frame.drop_duplicates('model_id').Model.to_list()
        source.write_text(json.dumps(info))
        (dest / 'status.json').write_text(json.dumps(dict(arm='curve', fold=fold,
                                                           status='complete', passed=False)))
    summarize.ROOT = root
    summarize.main()
    paired = pd.read_csv(root / 'summary/cv_paired.csv')
    overview = paired[(paired.scope == 'all_available') & (paired.group == 'all')]
    assert len(overview) == 1 and overview.n.iloc[0] == 636
    assert overview.status.iloc[0] == 'provisional'
    proxy = pd.read_csv(root / 'summary/score_proxy_paired.csv')
    assert len(proxy) == 1745 and (proxy.status == 'provisional_failed_gate').all()
    print('Provisional CV and observed-support score-proxy joins verified', flush=True)


if __name__ == '__main__':
    main()
