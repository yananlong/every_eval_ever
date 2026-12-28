"""Validate training-only testlet orientations and their null likelihood."""

import json
from pathlib import Path

import numpy as np
import numpyro as npy
import pandas as pd
from repair_pilot import load_panel
from structural_connected import MIN_SHARED, connected_indices
from structural_fit import ARCHIVE
from structural_validate import prior_predictive, validate_identity


def main():
    npy.enable_x64()
    frame, eligible, folds = load_panel(ARCHIVE)
    out = Path('eci_work/structural_repairs/connected/validation')
    out.mkdir(parents=True, exist_ok=True)
    components, edges, exclusions, summaries = [], [], [], []
    indices_full = None
    for fold in ('full', '0', '1', '2', '3', '4'):
        indices = connected_indices(frame, eligible, folds, fold)
        if fold == 'full':
            indices_full = indices
        heldout = np.zeros(len(frame), bool) if fold == 'full' else folds == int(fold)
        altered = frame.copy()
        altered.loc[heldout, 'performance'] = -1000
        again = connected_indices(altered, eligible, folds, fold)
        assert indices['connected_components'] == again['connected_components']
        for key in ('testlet', 'signed_loading'):
            assert np.array_equal(indices[key], again[key])
        for component in indices['connected_components']:
            names = component['benchmarks']
            links = [edge for edge in indices['support_edges'] if edge['connected']
                     and edge['benchmark_a'] in names and edge['benchmark_b'] in names]
            reached = {component['anchor']}
            while True:
                extended = reached | {edge['benchmark_b'] for edge in links if edge['benchmark_a'] in reached}
                extended |= {edge['benchmark_a'] for edge in links if edge['benchmark_b'] in reached}
                if extended == reached:
                    break
                reached = extended
            assert reached == set(names) and len(names) >= 2
            flat = dict(component)
            flat['benchmarks'] = '|'.join(names)
            components.append(flat)
        membership = {name: i for i, component in enumerate(indices['connected_components'])
                      for name in component['benchmarks']}
        comp = frame.benchmark.map(membership)
        factor = indices['testlet']
        assert np.array_equal(factor < 0, comp.isna().to_numpy())
        check = pd.DataFrame(dict(model=frame.model_id, component=comp, factor=factor)).dropna()
        assert (check.groupby(['model', 'component']).factor.nunique() == 1).all()
        assert (check.groupby('factor')[['model', 'component']].nunique().to_numpy() == 1).all()
        edges.extend(indices['support_edges'])
        exclusions.extend(indices['excluded_singletons'])
        summaries.append(dict(fold=fold, components=len(indices['connected_components']),
                              excluded_singletons=len(indices['excluded_singletons']),
                              free_signed_loadings=len(indices['signed_loading_names']),
                              model_component_factors=int(indices['testlet'].max() + 1),
                              training_edges_required=MIN_SHARED))
    identity = validate_identity(frame, eligible, indices_full)
    identity.update(rule=f'Each benchmark-overlap edge requires at least {MIN_SHARED} training models; '
                         'fix the first loading in each connected component to +1 and omit singletons.',
                    heldout_outcome_perturbation_invariant=True,
                    component_support=summaries)
    (out / 'identity.json').write_text(json.dumps(identity, indent=2) + '\n')
    pd.DataFrame(components).to_csv(out / 'components.csv', index=False)
    pd.DataFrame(edges).to_csv(out / 'overlap_edges.csv', index=False)
    pd.DataFrame(exclusions).to_csv(out / 'excluded_singletons.csv', index=False)
    pd.DataFrame(prior_predictive(frame, eligible, indices_full)).to_csv(out / 'prior_predictive.csv', index=False)
    print(json.dumps(identity, indent=2), flush=True)


if __name__ == '__main__':
    main()
