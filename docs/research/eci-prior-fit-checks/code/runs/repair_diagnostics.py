"""Check convergence and sampler health for the repair pilot's saved fits.

The input root is the directory passed to ``repair_pilot.py --out``. Reports
are written to its ``diagnostics`` child so alternate attempts stay separate.
"""

import argparse
import csv
import json
from pathlib import Path

import arviz_stats as azs
import numpy as np

ARMS = ('scalar', 'domain', 'testlet', 'curved', 'combined')
FOLDS = ('full', '0', '1', '2', '3', '4')
RHAT_LIMIT = 1.01
ESS_LIMIT = 400.0

RUN_FIELDS = (
    'arm',
    'fold',
    'status',
    'passed',
    'chain_counts',
    'four_chains_ok',
    'divergences',
    'depth_hits',
    'rhat_limit',
    'ess_limit',
    'max_rhat',
    'min_bulk_ess',
    'min_tail_ess',
    'posterior_variables',
    'coordinates',
    'nonfinite_coordinates',
    'rhat_fail_coordinates',
    'bulk_ess_fail_coordinates',
    'tail_ess_fail_coordinates',
    'failed_coordinates',
    'failure_reasons',
    'error',
)
VARIABLE_FIELDS = (
    'arm',
    'fold',
    'variable',
    'coordinates',
    'max_rhat',
    'min_bulk_ess',
    'min_tail_ess',
    'nonfinite_coordinates',
    'rhat_fail_coordinates',
    'bulk_ess_fail_coordinates',
    'tail_ess_fail_coordinates',
    'failed_coordinates',
    'failure_coordinates',
    'error',
)
COORDINATE_FIELDS = (
    'arm',
    'fold',
    'variable',
    'coordinate',
    'finite',
    'rhat_rank_split',
    'ess_bulk',
    'ess_tail_05',
    'failed',
    'failure_reasons',
)


def _finite_extreme(values, reducer):
    values = np.asarray(values, dtype=float)
    finite = values[np.isfinite(values)]
    return float(reducer(finite)) if finite.size else float('nan')


def _summary_extreme(rows, key, reducer):
    return _finite_extreme([row[key] for row in rows], reducer)


def _json_metric(value):
    value = float(value)
    return value if np.isfinite(value) else None


def _coordinate_name(variable, shape, flat_index):
    if not shape:
        return variable
    index = np.unravel_index(flat_index, shape)
    return f'{variable}[{",".join(str(part) for part in index)}]'


def _metric_array(function, values, **kwargs):
    result = function(values, chain_axis=0, draw_axis=1, **kwargs)
    return np.asarray(result, dtype=float).reshape(-1)


def analyze_samples(samples, arm, fold):
    """Return variable and coordinate diagnostics for one posterior mapping."""
    variable_rows = []
    coordinate_rows = []
    chain_counts = sorted(
        {
            int(np.asarray(values).shape[0])
            for values in samples.values()
            if np.asarray(values).ndim >= 2
        }
    )
    for variable, raw_values in sorted(samples.items()):
        values = np.asarray(raw_values)
        if values.ndim < 2:
            chain_count = values.shape[0] if values.ndim else 0
            draw_count = 0
            sample_shape = ()
            flat = np.empty((chain_count, draw_count, 1), dtype=float)
            finite_by_coordinate = np.array([False])
            metric_error = 'posterior array has fewer than chain and draw axes'
        else:
            chain_count, draw_count = values.shape[:2]
            sample_shape = values.shape[2:]
            flat = values.reshape(chain_count, draw_count, -1)
            finite_by_coordinate = np.isfinite(flat).all(axis=(0, 1))
            metric_error = ''

        rhat = np.full(flat.shape[2], np.nan, dtype=float)
        bulk = np.full(flat.shape[2], np.nan, dtype=float)
        tail = np.full(flat.shape[2], np.nan, dtype=float)
        valid_indices = np.flatnonzero(finite_by_coordinate)
        if valid_indices.size and metric_error == '':
            valid = flat[:, :, valid_indices]
            for metric, function, kwargs in (
                (rhat, azs.rhat, {}),
                (bulk, azs.ess, {'method': 'bulk'}),
                (tail, azs.ess, {'method': 'tail', 'prob': 0.05}),
            ):
                try:
                    calculated = _metric_array(function, valid, **kwargs)
                    if calculated.size != valid_indices.size:
                        raise ValueError(
                            f'expected {valid_indices.size} coordinate metrics, '
                            f'got {calculated.size}'
                        )
                    metric[valid_indices] = calculated
                except Exception as exc:  # retain other checks and coordinates
                    if metric_error:
                        metric_error += '; '
                    metric_error += (
                        f'{function.__name__}: {type(exc).__name__}: {exc}'
                    )

        variable_failures = []
        for flat_index in range(flat.shape[2]):
            finite = bool(finite_by_coordinate[flat_index])
            coord_rhat = float(rhat[flat_index])
            coord_bulk = float(bulk[flat_index])
            coord_tail = float(tail[flat_index])
            reasons = []
            if not finite:
                reasons.append('nonfinite')
            if finite:
                if not np.isfinite(coord_rhat) or coord_rhat > RHAT_LIMIT:
                    reasons.append('rhat')
                if not np.isfinite(coord_bulk) or coord_bulk < ESS_LIMIT:
                    reasons.append('bulk_ess')
                if not np.isfinite(coord_tail) or coord_tail < ESS_LIMIT:
                    reasons.append('tail_ess')
            if finite and metric_error:
                reasons.append('metric_error')
            name = _coordinate_name(variable, sample_shape, flat_index)
            coordinate_rows.append(
                {
                    'arm': arm,
                    'fold': fold,
                    'variable': variable,
                    'coordinate': name,
                    'finite': finite,
                    'rhat_rank_split': coord_rhat,
                    'ess_bulk': coord_bulk,
                    'ess_tail_05': coord_tail,
                    'failed': bool(reasons),
                    'failure_reasons': ';'.join(reasons),
                }
            )
            if reasons:
                variable_failures.append(
                    {
                        'coordinate': name,
                        'reasons': reasons,
                        'rhat_rank_split': _json_metric(coord_rhat),
                        'ess_bulk': _json_metric(coord_bulk),
                        'ess_tail_05': _json_metric(coord_tail),
                    }
                )

        rhat_fail_count = int(
            np.count_nonzero(
                finite_by_coordinate
                & (~np.isfinite(rhat) | (rhat > RHAT_LIMIT))
            )
        )
        bulk_fail_count = int(
            np.count_nonzero(
                finite_by_coordinate & (~np.isfinite(bulk) | (bulk < ESS_LIMIT))
            )
        )
        tail_fail_count = int(
            np.count_nonzero(
                finite_by_coordinate & (~np.isfinite(tail) | (tail < ESS_LIMIT))
            )
        )
        variable_rows.append(
            {
                'arm': arm,
                'fold': fold,
                'variable': variable,
                'coordinates': int(flat.shape[2]),
                'max_rhat': _finite_extreme(rhat, np.max),
                'min_bulk_ess': _finite_extreme(bulk, np.min),
                'min_tail_ess': _finite_extreme(tail, np.min),
                'nonfinite_coordinates': int(
                    np.count_nonzero(~finite_by_coordinate)
                ),
                'rhat_fail_coordinates': rhat_fail_count,
                'bulk_ess_fail_coordinates': bulk_fail_count,
                'tail_ess_fail_coordinates': tail_fail_count,
                'failed_coordinates': len(variable_failures),
                'failure_coordinates': json.dumps(
                    variable_failures, separators=(',', ':'), allow_nan=False
                ),
                'error': metric_error,
            }
        )
    return chain_counts, variable_rows, coordinate_rows


def _empty_run(arm, fold, status, error=''):
    row = {field: '' for field in RUN_FIELDS}
    row.update(
        arm=arm,
        fold=fold,
        status=status,
        passed=False if status == 'error' else '',
        error=error,
    )
    return row


def diagnose_run(fit_root, arm, fold):
    directory = fit_root / arm / fold
    metadata_path = directory / 'run.json'
    posterior_path = directory / 'posterior.npz'
    if not metadata_path.exists() or not posterior_path.exists():
        missing = [
            path.name
            for path in (metadata_path, posterior_path)
            if not path.exists()
        ]
        return (
            _empty_run(arm, fold, 'pending', 'missing ' + ', '.join(missing)),
            [],
            [],
        )

    try:
        metadata = json.loads(metadata_path.read_text())
        with np.load(posterior_path, allow_pickle=False) as archive:
            samples = {name: archive[name] for name in archive.files}
        chain_counts, variable_rows, coordinate_rows = analyze_samples(
            samples, arm, fold
        )
    except Exception as exc:
        return (
            _empty_run(arm, fold, 'error', f'{type(exc).__name__}: {exc}'),
            [],
            [],
        )

    divergences = metadata.get('divergences')
    depth_hits = metadata.get('depth_hits')
    four_chains_ok = bool(chain_counts == [4])
    nonfinite_count = sum(row['nonfinite_coordinates'] for row in variable_rows)
    rhat_fail_count = sum(row['rhat_fail_coordinates'] for row in variable_rows)
    bulk_fail_count = sum(
        row['bulk_ess_fail_coordinates'] for row in variable_rows
    )
    tail_fail_count = sum(
        row['tail_ess_fail_coordinates'] for row in variable_rows
    )
    failed_coordinates = sum(row['failed_coordinates'] for row in variable_rows)
    reasons = []
    if not four_chains_ok:
        reasons.append('chain_count_not_four')
    if divergences is None:
        reasons.append('missing_divergence_count')
    elif int(divergences) != 0:
        reasons.append('divergences')
    if depth_hits is None:
        reasons.append('missing_max_depth_count')
    elif int(depth_hits) != 0:
        reasons.append('max_depth_hits')
    if nonfinite_count:
        reasons.append('nonfinite_values')
    if rhat_fail_count:
        reasons.append('rhat')
    if bulk_fail_count:
        reasons.append('bulk_ess')
    if tail_fail_count:
        reasons.append('tail_ess')
    if any(row['error'] for row in variable_rows):
        reasons.append('metric_error')

    run_row = {
        'arm': arm,
        'fold': fold,
        'status': 'complete',
        'passed': not reasons,
        'chain_counts': json.dumps(chain_counts),
        'four_chains_ok': four_chains_ok,
        'divergences': divergences,
        'depth_hits': depth_hits,
        'rhat_limit': RHAT_LIMIT,
        'ess_limit': ESS_LIMIT,
        'max_rhat': _summary_extreme(variable_rows, 'max_rhat', np.max),
        'min_bulk_ess': _summary_extreme(variable_rows, 'min_bulk_ess', np.min),
        'min_tail_ess': _summary_extreme(variable_rows, 'min_tail_ess', np.min),
        'posterior_variables': len(variable_rows),
        'coordinates': sum(row['coordinates'] for row in variable_rows),
        'nonfinite_coordinates': nonfinite_count,
        'rhat_fail_coordinates': rhat_fail_count,
        'bulk_ess_fail_coordinates': bulk_fail_count,
        'tail_ess_fail_coordinates': tail_fail_count,
        'failed_coordinates': failed_coordinates,
        'failure_reasons': ';'.join(reasons),
        'error': '',
    }
    return run_row, variable_rows, coordinate_rows


def write_csv(path, fields, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + '.tmp')
    with temporary.open('w', newline='') as handle:
        writer = csv.DictWriter(
            handle, fieldnames=fields, extrasaction='ignore'
        )
        writer.writeheader()
        writer.writerows(rows)
    temporary.replace(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        '--out',
        type=Path,
        default=Path('eci_work/repair_pilot'),
        help='fit root passed to repair_pilot.py --out',
    )
    args = parser.parse_args()
    fit_root = args.out
    runs = []
    variables = []
    coordinates = []
    for arm in ARMS:
        for fold in FOLDS:
            run, run_variables, run_coordinates = diagnose_run(
                fit_root, arm, fold
            )
            runs.append(run)
            variables.extend(run_variables)
            coordinates.extend(run_coordinates)

    diagnostics_dir = fit_root / 'diagnostics'
    write_csv(diagnostics_dir / 'run_summary.csv', RUN_FIELDS, runs)
    write_csv(
        diagnostics_dir / 'variable_summary.csv', VARIABLE_FIELDS, variables
    )
    write_csv(
        diagnostics_dir / 'coordinate_diagnostics.csv',
        COORDINATE_FIELDS,
        coordinates,
    )
    pending = [
        f'{row["arm"]}/{row["fold"]} ({row["error"]})'
        for row in runs
        if row['status'] == 'pending'
    ]
    failures = [
        f'{row["arm"]}/{row["fold"]} ({row["failure_reasons"]})'
        for row in runs
        if row['status'] == 'complete' and not row['passed']
    ]
    errors = [
        f'{row["arm"]}/{row["fold"]} ({row["error"]})'
        for row in runs
        if row['status'] == 'error'
    ]
    print(f'Fit root: {fit_root}')
    print(f'Complete: {len(runs) - len(pending) - len(errors)} / {len(runs)}')
    print(f'Passing: {sum(row["passed"] is True for row in runs)}')
    if failures:
        print('Failing runs:')
        for run in failures:
            print(f'  {run}')
    if errors:
        print('Error runs:')
        for run in errors:
            print(f'  {run}')
    if pending:
        print('Pending runs:')
        for run in pending:
            print(f'  {run}')
    print(f'Reports: {diagnostics_dir}')


if __name__ == '__main__':
    main()
