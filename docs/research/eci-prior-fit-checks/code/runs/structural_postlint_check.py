"""Recheck frozen null identities after formatting the validation helpers."""

import json
from pathlib import Path

import numpyro as npy
from repair_pilot import load_panel
from structural_connected import connected_indices
from structural_fit import ARCHIVE
from structural_validate import validate_identity


def main():
    npy.enable_x64()
    frame, eligible, folds = load_panel(ARCHIVE)
    indices = connected_indices(frame, eligible, folds, 'full')
    identity = validate_identity(frame, eligible, indices)
    old = json.loads(Path('eci_work/structural_repairs/connected/validation/identity.json').read_text())
    for key in ('comparisons', 'prediction_comparisons', 'zero_curve_identity', 'zero_anchor'):
        assert identity[key] == old[key]
    path = Path('eci_work/structural_repairs/connected/validation/postlint_identity.json')
    path.write_text(json.dumps(identity, indent=2) + '\n')
    print('Null and nonzero prediction checks remain unchanged', flush=True)


if __name__ == '__main__':
    main()
