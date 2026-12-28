"""Exercise connected testlet predictions on full and held-out row masks."""

from pathlib import Path

import numpy as np
import pandas as pd
from repair_pilot import load_panel
from structural_connected import connected_indices
from structural_fit import ARCHIVE, SELECTED, score


def main():
    frame, eligible, folds = load_panel(ARCHIVE)
    manifest = pd.read_csv(SELECTED / 'selection_manifest.csv', dtype={'fold': str})
    rng = np.random.default_rng(27122702)
    for fold in ('full', '0'):
        item = manifest[(manifest.arm == 'L3') & (manifest.fold == fold)].iloc[0]
        source = Path(item.posterior)
        with np.load(source) as a:
            samples = {k: a[k][:, ::100] for k in a.files}
        indices = connected_indices(frame, eligible, folds, fold)
        samples['testlet_sd'] = np.full((4, 20), .2)
        samples['testlet'] = rng.normal(size=(4, 20, int(indices['testlet'].max()) + 1))
        samples['testlet_loading'] = rng.normal(0, .7, size=(4, 20, len(indices['signed_loading_names'])))
        out = Path('eci_work/structural_repairs/connected/validation') / f'pipeline_{fold}'
        out.mkdir(parents=True, exist_ok=True)
        result = score(samples, 'testlet', fold, frame, eligible, folds, indices, out,
                       {'test': True, 'note': 'Synthetic effects, no convergence claim',
                        'hashes': {str(ARCHIVE): 'subset'}}, source)
        rows = pd.read_csv(out / f'rows_testlet_{fold}.csv')
        control = pd.read_csv(SELECTED / f'rows_L3_{fold}.csv')
        assert np.array_equal(rows.row, control.row)
        assert np.isfinite(rows.predictive_mean).all() and np.isfinite(rows.predictive_variance).all()
        if fold != 'full':
            assert np.isfinite(rows.log_score).all() and rows.covered90.notna().all()
        print(f'Connected pipeline {fold}: {len(rows)} matching rows, '
              f'{result["coordinates"]} predictive coordinates', flush=True)


if __name__ == '__main__':
    main()
