"""Describe declared testlet overlap on each frozen training mask."""

from pathlib import Path

import numpy as np
import pandas as pd
from repair_pilot import load_panel
from structural_fit import ARCHIVE
from structural_model import indices_for


def main():
    frame, eligible, folds = load_panel(ARCHIVE)
    groups = indices_for(frame, eligible)['declared_groups']
    outputs, pairs = [], []
    for fold in ('full', '0', '1', '2', '3', '4'):
        train = np.ones(len(frame), bool) if fold == 'full' else folds != int(fold)
        part = frame.loc[train]
        for group, names in enumerate(groups):
            sub = part[part.benchmark.isin(names)]
            by_model = sub.groupby('model_id').benchmark.nunique()
            outputs.append(dict(fold=fold, group=group, anchor=names[0],
                                n_benchmarks=len(names), n_rows=len(sub), n_models=len(by_model),
                                models_with_multiple=int((by_model >= 2).sum()),
                                models_with_all=int((by_model == len(names)).sum())))
            anchor_models = set(sub[sub.benchmark == names[0]].model_id)
            for name in names[1:]:
                other_models = set(sub[sub.benchmark == name].model_id)
                pairs.append(dict(fold=fold, group=group, anchor=names[0], benchmark=name,
                                  anchor_models=len(anchor_models), benchmark_models=len(other_models),
                                  shared_models=len(anchor_models & other_models)))
    out = Path('eci_work/structural_repairs/diagnosis')
    out.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(outputs).to_csv(out / 'testlet_support_groups.csv', index=False)
    pd.DataFrame(pairs).to_csv(out / 'testlet_support_anchor_pairs.csv', index=False)
    print(pd.DataFrame(outputs).query("fold == 'full'").to_string(index=False), flush=True)
    print('\nMinimum train-fold anchor overlap by group:', flush=True)
    print(pd.DataFrame(pairs).query("fold != 'full'").groupby('group').shared_models.min().to_string(), flush=True)


if __name__ == '__main__':
    main()
