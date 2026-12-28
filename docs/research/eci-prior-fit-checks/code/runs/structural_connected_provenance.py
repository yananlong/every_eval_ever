"""Record the overlap-identified testlet replacement and its exclusions."""

import json
from pathlib import Path

from structural_connected import MIN_SHARED


def main():
    root = Path('eci_work/structural_repairs')
    path = root / 'provenance.json'
    record = json.loads(path.read_text())
    record['testlet']['status'] = 'superseded: disconnected overlap components make its signed orientation unidentified'
    record['testlet_connected_replacement'] = dict(
        status='active', edge_minimum_shared_training_models=MIN_SHARED,
        group_source='Original predeclared testlets, partitioned using training-only observation keys',
        orientation='One fixed +1 loading in each connected component; separate model factors per component',
        unsupported='Components consisting of one benchmark receive no testlet factor',
        unchanged='Common L3 observation likelihood, base priors, fold masks and declared testlet categories used for T2',
        validation='connected/validation/identity.json', components='connected/validation/components.csv',
        exclusions='connected/validation/excluded_singletons.csv',
        initial_stop='logs/testlet_initial_stopped.json')
    record['caveats'].append('The overlap threshold and singleton exclusion can change which testlet effects are available across W4 training folds.')
    path.write_text(json.dumps(record, indent=2) + '\n')
    print('Updated', path)


if __name__ == '__main__':
    main()
