"""Orient declared testlets on training-only benchmark-overlap components."""

from itertools import combinations

import numpy as np
import pandas as pd

from structural_model import indices_for


MIN_SHARED = 15


def connected_indices(frame, eligibility, folds, fold):
    indices = indices_for(frame, eligibility)
    training = np.ones(len(frame), dtype=bool) if fold == 'full' else folds != int(fold)
    if len(training) != len(frame):
        raise ValueError('Training mask length mismatch')
    train = frame.loc[training]
    components, support_edges, excluded = [], [], []
    for group, names in enumerate(indices['declared_groups']):
        parent = {name: name for name in names}
        def root(name):
            while parent[name] != name:
                parent[name] = parent[parent[name]]
                name = parent[name]
            return name
        members = {name: set(train.loc[train.benchmark == name, 'model_id']) for name in names}
        for a, b in combinations(names, 2):
            count = len(members[a] & members[b])
            support_edges.append(dict(fold=fold, group=group, benchmark_a=a,
                                      benchmark_b=b, shared_training_models=count,
                                      connected=count >= MIN_SHARED))
            if count >= MIN_SHARED:
                parent[root(b)] = root(a)
        groups = {}
        for name in names:
            groups.setdefault(root(name), []).append(name)
        for component in groups.values():
            if len(component) == 1:
                excluded.append(dict(fold=fold, group=group, benchmark=component[0]))
            else:
                components.append(dict(fold=fold, group=group, anchor=component[0],
                                       benchmarks=component))
    membership = {name: i for i, comp in enumerate(components) for name in comp['benchmarks']}
    free = [name for comp in components for name in comp['benchmarks'][1:]]
    free_map = {name: i for i, name in enumerate(free)}
    comp_codes = frame.benchmark.map(membership)
    keys = frame.model_id + ':' + comp_codes.astype('string')
    indices['testlet'] = pd.factorize(keys)[0]
    indices['signed_loading'] = frame.benchmark.map(free_map).fillna(-1).to_numpy(int)
    indices['signed_loading_names'] = free
    indices['connected_components'] = components
    indices['support_edges'] = support_edges
    indices['excluded_singletons'] = excluded
    return indices
