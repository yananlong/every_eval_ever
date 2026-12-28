"""Exercise full-precision checkpoint restoration with a provisional subset."""

import io
import json
import shutil
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import structural_fit as driver
from repair_pilot import digest, load_panel


def main():
    root = Path('eci_work/structural_repairs/validation/resume_check')
    (root / 'validation').mkdir(parents=True, exist_ok=True)
    shutil.copyfile('eci_work/structural_repairs/validation/identity.json', root / 'validation/identity.json')
    directory = root / 'fits/curve/full'
    directory.mkdir(parents=True, exist_ok=True)
    manifest = pd.read_csv(driver.SELECTED / 'selection_manifest.csv')
    selected = manifest[(manifest.arm == 'L3') & (manifest.fold == 'full')].iloc[0]
    with np.load(selected.posterior) as a:
        samples = {k: a[k][:, ::100] for k in a.files}
    frame, eligible, _ = load_panel(driver.ARCHIVE)
    samples['curve_even'] = np.zeros((4, 20, eligible.K))
    samples['curve_odd'] = np.zeros((4, 20, eligible.K))
    with (directory / 'posterior.npz').open('wb') as dest:
        np.savez(dest, **samples)
    meta = dict(arm='curve', fold='full', status='sampled',
                driver_sha256=digest(driver.__file__), control_sha256=selected.posterior_sha256,
                full_draw_arrays_sha256=driver.array_hash(samples), divergences=0, depth_hits=0,
                hashes={str(driver.ARCHIVE): digest(driver.ARCHIVE)},
                model_labels=frame.drop_duplicates('model_id').Model.to_list(),
                note='Provisional 80-draw control subset for resume validation only')
    (directory / 'status.json').write_text(json.dumps(meta))
    stream = io.BytesIO()
    np.savez(stream, **samples)
    stream.seek(0)
    old_args, old_in, old_root = sys.argv, sys.stdin, driver.OUT
    try:
        driver.OUT = root
        sys.argv = ['structural_fit.py', 'curve', 'full', '--resume-stream']
        sys.stdin = io.TextIOWrapper(stream)
        driver.main()
    finally:
        sys.argv, sys.stdin, driver.OUT = old_args, old_in, old_root
    final = json.loads((directory / 'status.json').read_text())
    assert final['status'] == 'complete' and not final['passed']
    rows = pd.read_csv(directory / 'rows_curve_full.csv')
    assert len(rows) == len(frame) and np.isfinite(rows.predictive_mean).all()
    print('Full-precision checkpoint restoration, scoring and conservative gate verified', flush=True)


if __name__ == '__main__':
    main()
