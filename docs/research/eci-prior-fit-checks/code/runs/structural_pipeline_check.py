"""Exercise the structural scoring pipeline on a small frozen-control subset."""

from pathlib import Path

import numpy as np
import pandas as pd
from repair_pilot import load_panel
from structural_fit import ARCHIVE, SELECTED, score
from structural_model import indices_for


def main():
    frame, elig, folds = load_panel(ARCHIVE)
    indices = indices_for(frame, elig)
    manifest = pd.read_csv(SELECTED / 'selection_manifest.csv', dtype={'fold': str})
    out = Path('eci_work/structural_repairs/validation')
    for fold in ('full', '0'):
        item = manifest[(manifest.arm == 'L3') & (manifest.fold == fold)].iloc[0]
        source = Path(item.posterior)
        with np.load(source) as a:
            samples = {k: a[k][:, ::100] for k in a.files}
        samples['curve_even'] = np.zeros((4, 20, elig.K))
        samples['curve_odd'] = np.zeros((4, 20, elig.K))
        folder = out / f'pipeline_{fold}'
        folder.mkdir(parents=True, exist_ok=True)
        result = score(samples, 'curve', fold, frame, elig, folds, indices, folder,
                       {'test': True, 'note': 'Subset, no convergence claim',
                        'hashes': {str(ARCHIVE): 'subset'}}, source)
        expected = folder / f'rows_curve_{fold}.csv'
        rows = pd.read_csv(expected)
        assert len(rows) == (len(frame) if fold == 'full' else np.sum(folds == 0))
        assert np.isfinite(rows.predictive_mean).all() and np.isfinite(rows.predictive_variance).all()
        if fold == 'full':
            ppc = pd.read_csv(folder / 'ppc_curve_full.csv')
            assert np.isfinite(ppc.filter(regex='^T[1-7]$').to_numpy()).all()
        else:
            assert np.isfinite(rows.log_score).all() and rows.covered90.notna().all()
        print(f'pipeline {fold}: {len(rows)} rows, diagnostic coordinates {result["coordinates"]}', flush=True)


if __name__ == '__main__':
    main()
