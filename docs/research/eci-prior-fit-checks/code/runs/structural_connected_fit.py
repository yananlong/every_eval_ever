"""Fit L3 structural arms with training-only connected testlet orientations."""

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

import structural_fit as driver
from repair_pilot import W4, digest
from structural_connected import MIN_SHARED, connected_indices


def main():
    if len(sys.argv) < 3:
        raise SystemExit('Expected arm and fold')
    arm, fold = sys.argv[1:3]
    driver.OUT = Path('eci_work/structural_repairs/connected')
    source = Path(__file__).with_name('structural_connected.py')
    wrapper_sha, index_sha = digest(__file__), digest(source)
    if '--resume-stream' in sys.argv:
        status = driver.OUT / 'fits' / arm / fold / 'status.json'
        record = json.loads(status.read_text())
        if record.get('connected_wrapper_sha256') != wrapper_sha or record.get('connected_index_sha256') != index_sha:
            raise RuntimeError('Connected model source changed since sampling')
    state = {}
    def supported(frame, eligibility):
        split = pd.read_csv(W4 / 'folds.csv')
        if not split[['model_id', 'benchmark_id']].equals(frame[['model_id', 'benchmark_id']]):
            raise ValueError('W4 key mismatch')
        indices = connected_indices(frame, eligibility, split.fold.to_numpy(), fold)
        state.update(connected_components=indices['connected_components'],
                     excluded_singletons=indices['excluded_singletons'],
                     free_signed_loading_names=indices['signed_loading_names'],
                     model_component_factors=int(np.max(indices['testlet']) + 1))
        return indices
    atomic = driver.atomic_json
    def record(path, data):
        data.update(connected_wrapper_sha256=wrapper_sha, connected_index_sha256=index_sha,
                    overlap_edge_min_training_models=MIN_SHARED,
                    orientation='one fixed +1 loading per connected component; omit singletons',
                    **state)
        return atomic(path, data)
    driver.indices_for = supported
    driver.atomic_json = record
    driver.main()


if __name__ == '__main__':
    main()
