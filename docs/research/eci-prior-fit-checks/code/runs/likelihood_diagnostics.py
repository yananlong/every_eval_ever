"""Audit likelihood-pilot posterior, derived effects, and predictions."""

import argparse
import csv
import fcntl
import hashlib
import json
import multiprocessing
import os
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from repair_diagnostics import ESS_LIMIT, RHAT_LIMIT, analyze_samples

LEVELS = ('L0', 'L1', 'L2', 'L3')
FOLDS = ('full', '0', '1', '2', '3', '4')
COMMON = {
    'general',
    'intercept',
    'log_slope',
    'log_precision',
    'domain',
    'domain_sd',
    'dev',
    'dev_sd',
}
SHIFT_GLOBAL = {'delta0_global', 'delta1_global'}
SHIFT_HIERARCHY = {'delta0_sd', 'delta1_sd', 'delta0_z', 'delta1_z'}
PREDICTIVE_REQUIRED = {
    'expected_zero_by_benchmark',
    'expected_one_by_benchmark',
    'expected_score_by_benchmark',
    'expected_zero_total',
    'expected_one_total',
    'expected_score_mean',
}
FIT_ROOT = Path('eci_work/likelihood_pilot')
RETRY_ROOT = Path('eci_work/likelihood_pilot_retries')
OUT = FIT_ROOT / 'diagnostics'
LEGACY_AUDIT_HASH = (
    'ba53927e9d50794dff44671cfb8cd2f43e4db75dedd8aa6dc01cc8324210bab5'
)


def checksum(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def required_sites(level):
    sites = set(COMMON)
    if level in ('L2', 'L3'):
        sites |= SHIFT_GLOBAL
    if level == 'L3':
        sites |= SHIFT_HIERARCHY
    return sites


def effective_samples(samples, level):
    effects = {
        'domain_effect': samples['domain'] * samples['domain_sd'][..., None],
        'developer_effect': samples['dev'] * samples['dev_sd'][..., None],
        'general_location': samples['general'].mean(axis=-1),
        'general_scale': samples['general'].std(axis=-1),
        'mean_intercept': samples['intercept'].mean(axis=-1),
        'mean_log_slope': samples['log_slope'].mean(axis=-1),
    }
    if level == 'L3':
        for side in (0, 1):
            effects[f'delta{side}_effective'] = (
                samples[f'delta{side}_global'][..., None]
                + samples[f'delta{side}_sd'][..., None]
                * samples[f'delta{side}_z']
            )
    return effects


def extrema(rows, field, reducer):
    values = np.asarray([r[field] for r in rows], dtype=float)
    values = values[np.isfinite(values)]
    return float(reducer(values)) if len(values) else None


def statistics(samples, level, fold, attempt, category):
    chains, variables, coordinates = analyze_samples(samples, level, fold)
    for row in variables + coordinates:
        row.update(attempt=attempt, category=category)
    summary = {
        'attempt': attempt,
        'arm': level,
        'fold': fold,
        'category': category,
        'chain_counts': json.dumps(chains),
        'variables': len(variables),
        'coordinates': sum(r['coordinates'] for r in variables),
        'max_rhat': extrema(variables, 'max_rhat', np.max),
        'min_bulk_ess': extrema(variables, 'min_bulk_ess', np.min),
        'min_tail_ess': extrema(variables, 'min_tail_ess', np.min),
        'nonfinite_coordinates': sum(
            r['nonfinite_coordinates'] for r in variables
        ),
        'rhat_fail_coordinates': sum(
            r['rhat_fail_coordinates'] for r in variables
        ),
        'bulk_ess_fail_coordinates': sum(
            r['bulk_ess_fail_coordinates'] for r in variables
        ),
        'tail_ess_fail_coordinates': sum(
            r['tail_ess_fail_coordinates'] for r in variables
        ),
        'failed_coordinates': sum(r['failed_coordinates'] for r in variables),
        'metric_errors': '; '.join(
            f'{r["variable"]}: {r["error"]}' for r in variables if r['error']
        ),
    }
    return summary, variables, coordinates


def prediction_path(score_roots, level, fold, posterior, draws):
    """Find a derived archive tied to exactly this posterior by its sidecar."""
    mismatches = []
    for root in score_roots:
        path = root / f'derived_{level}_{fold}.npz'
        sidecar = root / f'source_{level}_{fold}.json'
        if not path.exists() or not sidecar.exists():
            continue
        info = json.loads(sidecar.read_text())
        expected = {
            'arm': level,
            'fold': fold,
            'posterior': str(posterior.resolve()),
            'posterior_sha256': checksum(posterior),
            'chains': 4,
            'draws_per_chain': draws,
        }
        bad = [
            name for name, value in expected.items() if info.get(name) != value
        ]
        if not bad:
            return path
        mismatches.append(f'{sidecar}: ' + ','.join(bad))
    if mismatches:
        raise ValueError('predictive source mismatch: ' + '; '.join(mismatches))
    return None


def audit_prediction(pred_path, level, fold, attempt, draws):
    with np.load(pred_path, allow_pickle=False) as archive:
        predictions = {
            name: archive[name]
            for name in archive.files
            if name.startswith('expected_')
        }
    required = set(PREDICTIVE_REQUIRED)
    if fold == 'full':
        required |= {
            'expected_score_model_domain',
            'expected_score_model_overall',
        }
    missing = sorted(required - predictions.keys())
    bad = [
        name
        for name, values in predictions.items()
        if values.ndim < 2
        or values.shape[:2] != (4, draws)
        or any(n == 0 for n in values.shape[2:])
    ]
    if bad or missing:
        raise ValueError(
            'bad predictive arrays: '
            + ','.join(bad)
            + '; missing: '
            + ','.join(missing)
        )
    return statistics(predictions, level, fold, attempt, 'predictive')


def audit_run(
    directory,
    level,
    fold,
    attempt,
    score_roots,
    expected=None,
    pilot_root=FIT_ROOT,
):
    run = {
        'attempt': attempt,
        'arm': level,
        'fold': fold,
        'path': str(directory),
        'status': 'pending',
        'passed': '',
        'predictive_status': 'pending',
        'predictive_passed': '',
    }
    posterior_path, metadata_path = (
        directory / 'posterior.npz',
        directory / 'run.json',
    )
    if not posterior_path.is_file() or not metadata_path.is_file():
        run['error'] = 'missing posterior.npz or run.json'
        return run, [], [], []
    try:
        info = json.loads(metadata_path.read_text())
        with np.load(posterior_path, allow_pickle=False) as archive:
            samples = {name: archive[name] for name in archive.files}
        hash_names = {Path(name).name for name in info.get('hashes', {})}
        if (
            level == 'L1'
            and attempt == 'initial'
            and (
                not info.get('likelihood_evaluation')
                or 'likelihood_fit_l1.py' not in hash_names
            )
        ):
            run['error'] = 'waiting for L1 wrapper metadata'
            return run, [], [], []
        if 'general_mean_z' in samples and (
            not info.get('parameterization')
            or not {'likelihood_fit_reparam.py', 'likelihood_reparam.py'}
            <= hash_names
        ):
            run['error'] = 'waiting for location parameterization metadata'
            return run, [], [], []
        reasons = []
        if info.get('arm') != level or str(info.get('fold')) != fold:
            reasons.append('metadata_arm_or_fold')
        if expected is not None:
            if info.get('training_rows') != expected['training_rows'][fold]:
                reasons.append('metadata_training_rows')
            hashes = info.get('hashes', {})
            for label, digest in expected['hashes'].items():
                if digest not in hashes.values():
                    reasons.append('metadata_' + label + '_hash')
            if level != 'L0' and expected['kernel_hash'] not in hashes.values():
                reasons.append('metadata_likelihood_kernel_hash')
            if (
                level == 'L1'
                and (attempt == 'initial' or info.get('likelihood_evaluation'))
                and expected['l1_wrapper_hash'] not in hashes.values()
            ):
                reasons.append('metadata_l1_wrapper_hash')
            if info.get('parameterization'):
                for label, digest in expected['location_hashes'].items():
                    if digest not in hashes.values():
                        reasons.append('metadata_' + label + '_hash')
        if attempt == 'metric_v1':
            pilot_dir = pilot_root / level / fold
            pilot_run = pilot_dir / 'run.json'
            pilot_posterior = pilot_dir / 'posterior.npz'
            if not pilot_run.is_file() or not pilot_posterior.is_file():
                reasons.append('metadata_missing_pilot')
            else:
                if info.get('pilot_run_sha256') != checksum(pilot_run):
                    reasons.append('metadata_pilot_run_hash')
                if info.get('pilot_posterior_sha256') != checksum(
                    pilot_posterior
                ):
                    reasons.append('metadata_pilot_posterior_hash')
                pilot_info = json.loads(pilot_run.read_text())
                if (pilot_info.get('arm'), str(pilot_info.get('fold'))) != (
                    level,
                    fold,
                ):
                    reasons.append('metadata_pilot_arm_or_fold')
                pilot_seed = pilot_info.get('seed')
                if (
                    not isinstance(pilot_seed, int)
                    or info.get('seed') != pilot_seed + 20000
                ):
                    reasons.append('metadata_retry_seed')
            retry_driver = Path(__file__).with_name('likelihood_retry.py')
            if (
                not retry_driver.is_file()
                or checksum(retry_driver) not in info.get('hashes', {}).values()
            ):
                reasons.append('metadata_retry_driver_hash')
            retry_settings = {
                'warmup': 750,
                'draws': 2000,
                'max_tree_depth': 12,
                'target_accept': 0.99,
                'metric_diagonal_shrinkage': 0.01,
                'adapt_mass_matrix': False,
                'mass_block': [
                    'general',
                    'intercept',
                    'log_slope',
                    'dev_sd',
                    'domain_sd',
                ],
                'initialization': 'last unconstrained draw per pilot chain',
                'initial_step_size': 0.05,
            }
            if any(
                info.get(name) != value
                for name, value in retry_settings.items()
            ):
                reasons.append('metadata_retry_settings')
            max_steps, hits = info.get('max_steps'), info.get('depth_hits')
            if (
                not isinstance(max_steps, int)
                or not isinstance(hits, int)
                or not 1 <= max_steps <= 4095
                or bool(hits) != (max_steps == 4095)
            ):
                reasons.append('metadata_retry_depth_consistency')
        required = required_sites(level)
        if info.get('parameterization'):
            required |= {
                'general_mean_z',
                'general_contrast',
                'intercept_centered',
            }
        missing = sorted(required - samples.keys())
        if missing:
            reasons.append('missing_sites:' + ','.join(missing))
        draws = info.get('draws')
        if not isinstance(draws, int) or draws <= 0:
            reasons.append('invalid_draws_metadata')
        bad_shapes = [
            name
            for name, values in samples.items()
            if values.ndim < 2
            or values.shape[:2] != (4, draws)
            or any(n == 0 for n in values.shape[2:])
        ]
        if bad_shapes:
            reasons.append('bad_shapes:' + ','.join(bad_shapes))
        if expected is not None:
            incorrect = [
                name
                for name, shape in expected['sample_shapes'].items()
                if name in samples and list(samples[name].shape[2:]) != shape
            ]
            if incorrect:
                reasons.append(
                    'incorrect_site_dimensions:' + ','.join(incorrect)
                )
        for key in ('divergences', 'depth_hits'):
            value = info.get(key)
            if not isinstance(value, int) or value < 0:
                reasons.append('missing_or_invalid_' + key)
            elif value:
                reasons.append(key)
        precision_summary = {}
        if 'log_precision' in samples:
            with np.errstate(over='ignore', invalid='ignore'):
                precision = np.exp(samples['log_precision'])
            if not np.isfinite(precision).all():
                reasons.append('nonfinite_precision')
            finite_precision = precision[np.isfinite(precision)]
            precision_summary = {
                'max_kappa': float(np.max(finite_precision))
                if finite_precision.size
                else None,
                'kappa_q9999': float(np.quantile(finite_precision, 0.9999))
                if finite_precision.size
                else None,
                'kappa_ge_1e7': int(np.count_nonzero(precision >= 1e7)),
                'precision_numerical_warning': bool(
                    np.any(precision >= 1e7) or not np.isfinite(precision).all()
                ),
            }
        param, variables, coordinates = statistics(
            samples, level, fold, attempt, 'posterior'
        )
        summaries = [param]
        if param['chain_counts'] != '[4]':
            reasons.append('chain_count_not_four')
        if param['failed_coordinates'] or param['metric_errors']:
            reasons.append('posterior_diagnostics')
        try:
            effect, v, c = statistics(
                effective_samples(samples, level),
                level,
                fold,
                attempt,
                'effective_effects_and_geometry',
            )
            summaries.append(effect)
            variables.extend(v)
            coordinates.extend(c)
            if effect['failed_coordinates'] or effect['metric_errors']:
                reasons.append('effective_diagnostics')
        except Exception as exc:
            reasons.append(f'effective_error:{type(exc).__name__}:{exc}')
        run.update(
            status='complete',
            passed=not reasons,
            failure_reasons=';'.join(reasons),
            draws=draws,
            divergences=info.get('divergences'),
            depth_hits=info.get('depth_hits'),
            seconds=info.get('seconds'),
            acceptance=info.get('acceptance'),
            steps=info.get('steps'),
            max_steps=info.get('max_steps'),
            training_rows=info.get('training_rows'),
            posterior_sha256=checksum(posterior_path),
            rhat_limit=RHAT_LIMIT,
            ess_limit=ESS_LIMIT,
            **precision_summary,
        )
        for summary in summaries:
            prefix = summary['category']
            for key in (
                'max_rhat',
                'min_bulk_ess',
                'min_tail_ess',
                'failed_coordinates',
            ):
                run[f'{prefix}_{key}'] = summary[key]
        try:
            pred_path = prediction_path(
                score_roots, level, fold, posterior_path, draws
            )
            if pred_path is not None:
                prediction, v, c = audit_prediction(
                    pred_path, level, fold, attempt, draws
                )
                summaries.append(prediction)
                variables.extend(v)
                coordinates.extend(c)
                run.update(
                    predictive_status='complete',
                    predictive_passed=not (
                        prediction['failed_coordinates']
                        or prediction['metric_errors']
                    ),
                    predictive_path=str(pred_path),
                )
                for key in (
                    'max_rhat',
                    'min_bulk_ess',
                    'min_tail_ess',
                    'failed_coordinates',
                ):
                    run[f'predictive_{key}'] = prediction[key]
        except Exception as exc:
            run.update(
                predictive_status='error',
                predictive_passed=False,
                predictive_error=f'{type(exc).__name__}: {exc}',
            )
        return run, summaries, variables, coordinates
    except Exception as exc:
        run.update(
            status='error', passed=False, error=f'{type(exc).__name__}: {exc}'
        )
        return run, [], [], []


def write_csv(path, rows):
    if not rows:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = list(dict.fromkeys(key for row in rows for key in row))
    temporary = path.with_suffix(path.suffix + '.tmp')
    with temporary.open('w', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    temporary.replace(path)


def cached_audit(
    directory,
    level,
    fold,
    attempt,
    score_roots,
    expected,
    out,
    pilot_root=FIT_ROOT,
):
    """Reuse diagnostics only when all input content and audit code match."""
    posterior = directory / 'posterior.npz'
    metadata = directory / 'run.json'
    if not posterior.is_file() or not metadata.is_file():
        return audit_run(
            directory, level, fold, attempt, score_roots, expected, pilot_root
        )
    paths = [posterior, metadata]
    for root in score_roots:
        paths.extend(
            (
                root / f'derived_{level}_{fold}.npz',
                root / f'source_{level}_{fold}.json',
            )
        )
    state = {
        'files': {
            str(path): checksum(path) if path.is_file() else None
            for path in paths
        },
        'audit_sha256': checksum(__file__),
        'diagnostic_core_sha256': checksum(
            Path(__file__).with_name('repair_diagnostics.py')
        ),
        'expected': expected,
    }
    if attempt == 'metric_v1':
        retry_inputs = [
            pilot_root / level / fold / 'run.json',
            pilot_root / level / fold / 'posterior.npz',
            Path(__file__).with_name('likelihood_retry.py'),
        ]
        state['retry_inputs'] = {
            str(path): checksum(path) if path.is_file() else None
            for path in retry_inputs
        }
    key = hashlib.sha256(json.dumps(state, sort_keys=True).encode()).hexdigest()
    cache = out / 'cache' / f'{attempt}_{level}_{fold}.json'
    if cache.is_file():
        try:
            saved = json.loads(cache.read_text())
            if saved['key'] == key:
                return (
                    saved['run'],
                    saved['summaries'],
                    saved['variables'],
                    saved['coordinates'],
                )
            # Initial statistics from the immediately preceding audit remain valid
            # when their exact input hashes match and the stronger source check passes.
            if attempt == 'initial':
                legacy_state = dict(state, audit_sha256=LEGACY_AUDIT_HASH)
                legacy_key = hashlib.sha256(
                    json.dumps(legacy_state, sort_keys=True).encode()
                ).hexdigest()
                if saved['key'] == legacy_key:
                    result = saved['run']
                    if result.get('predictive_status') in (
                        'pending',
                        'complete',
                    ):
                        match = prediction_path(
                            score_roots,
                            level,
                            fold,
                            posterior,
                            result.get('draws'),
                        )
                        if (match is None) == (
                            result.get('predictive_status') == 'pending'
                        ):
                            return (
                                result,
                                saved['summaries'],
                                saved['variables'],
                                saved['coordinates'],
                            )
        except (KeyError, OSError, ValueError):
            pass
    run, summaries, variables, coordinates = audit_run(
        directory, level, fold, attempt, score_roots, expected, pilot_root
    )
    if run['status'] == 'complete':
        cache.parent.mkdir(parents=True, exist_ok=True)
        temporary = cache.with_suffix('.tmp')
        temporary.write_text(
            json.dumps(
                {
                    'key': key,
                    'run': run,
                    'summaries': summaries,
                    'variables': variables,
                    'coordinates': coordinates,
                },
                separators=(',', ':'),
            )
        )
        temporary.replace(cache)
    return run, summaries, variables, coordinates


def audit(fit_root, retry_root, score_roots, out, workers=1):
    from repair_pilot import TAX, W4, ZIP_HASH, index_groups, load_panel

    with (W4 / 'folds.csv').open(newline='') as handle:
        folds = [int(row['fold']) for row in csv.DictReader(handle)]
    training = {'full': len(folds)}
    training.update(
        {str(fold): len(folds) - folds.count(fold) for fold in range(5)}
    )
    frame, eligibility, _ = load_panel(
        Path('eci_work/v11/ext/epoch_zip/benchmark_data.zip')
    )
    indices = index_groups(frame, eligibility)
    nmodels, nbench = eligibility.M, eligibility.K
    expected = {
        'training_rows': training,
        'sample_shapes': {
            'general': [nmodels],
            'general_mean_z': [],
            'general_contrast': [nmodels - 1],
            'intercept': [nbench],
            'intercept_centered': [nbench],
            'log_slope': [nbench],
            'log_precision': [nbench],
            'domain': [int(indices['domain'].max()) + 1],
            'domain_sd': [],
            'dev': [int(indices['dev'].max()) + 1],
            'dev_sd': [],
            'delta0_global': [],
            'delta1_global': [],
            'delta0_sd': [],
            'delta1_sd': [],
            'delta0_z': [nbench],
            'delta1_z': [nbench],
        },
        'hashes': {
            'archive': ZIP_HASH,
            'taxonomy': checksum(TAX),
            'folds': checksum(W4 / 'folds.csv'),
            'structural_model': checksum(
                Path(__file__).with_name('repair_pilot.py')
            ),
            'fit_driver': checksum(
                Path(__file__).with_name('likelihood_fit.py')
            ),
        },
        'kernel_hash': checksum(
            Path(__file__).with_name('likelihood_kernel.py')
        ),
        'l1_wrapper_hash': checksum(
            Path(__file__).with_name('likelihood_fit_l1.py')
        ),
        'location_hashes': {
            'location_wrapper': checksum(
                Path(__file__).with_name('likelihood_fit_reparam.py')
            ),
            'location_model': checksum(
                Path(__file__).with_name('likelihood_reparam.py')
            ),
        },
    }
    jobs = [
        (fit_root / level / fold, level, fold, 'initial', score_roots)
        for level in LEVELS
        for fold in FOLDS
    ]
    if retry_root.exists():
        for attempt_dir in sorted(
            path for path in retry_root.iterdir() if path.is_dir()
        ):
            jobs.extend(
                (
                    attempt_dir / level / fold,
                    level,
                    fold,
                    attempt_dir.name,
                    [attempt_dir / 'score'],
                )
                for level in LEVELS
                for fold in FOLDS
                if (attempt_dir / level / fold).is_dir()
            )
    results = [None] * len(jobs)

    def publish_run_summary():
        rows = []
        for job, result in zip(jobs, results):
            directory, level, fold, attempt, _ = job
            rows.append(
                result[0]
                if result
                else {
                    'attempt': attempt,
                    'arm': level,
                    'fold': fold,
                    'path': str(directory),
                    'status': 'pending',
                    'passed': '',
                    'predictive_status': 'pending',
                    'predictive_passed': '',
                    'error': 'audit queued',
                }
            )
        write_csv(out / 'run_summary.csv', rows)

    def record(index, result):
        results[index] = result
        directory, level, fold, attempt, _ = jobs[index]
        run = result[0]
        if run['status'] != 'pending':
            print(
                attempt,
                level,
                fold,
                run['status'],
                run['passed'],
                run.get('failure_reasons', run.get('error', '')),
                flush=True,
            )
        publish_run_summary()

    if workers <= 1:
        for index, (directory, level, fold, attempt, roots) in enumerate(jobs):
            record(
                index,
                cached_audit(
                    directory,
                    level,
                    fold,
                    attempt,
                    roots,
                    expected,
                    out,
                    fit_root,
                ),
            )
    else:
        with ProcessPoolExecutor(
            max_workers=workers, mp_context=multiprocessing.get_context('spawn')
        ) as pool:
            futures = {
                pool.submit(
                    cached_audit,
                    directory,
                    level,
                    fold,
                    attempt,
                    roots,
                    expected,
                    out,
                    fit_root,
                ): index
                for index, (
                    directory,
                    level,
                    fold,
                    attempt,
                    roots,
                ) in enumerate(jobs)
            }
            for future in as_completed(futures):
                index = futures[future]
                try:
                    result = future.result()
                except Exception as exc:
                    directory, level, fold, attempt, _ = jobs[index]
                    result = (
                        {
                            'attempt': attempt,
                            'arm': level,
                            'fold': fold,
                            'path': str(directory),
                            'status': 'error',
                            'passed': False,
                            'predictive_status': 'pending',
                            'predictive_passed': '',
                            'error': f'{type(exc).__name__}: {exc}',
                        },
                        [],
                        [],
                        [],
                    )
                record(index, result)
    runs = [result[0] for result in results]
    summaries = [row for result in results for row in result[1]]
    variables = [row for result in results for row in result[2]]
    coordinates = [row for result in results for row in result[3]]
    write_csv(out / 'run_summary.csv', runs)
    write_csv(out / 'category_summary.csv', summaries)
    write_csv(out / 'variable_summary.csv', variables)
    write_csv(out / 'coordinate_diagnostics.csv', coordinates)
    worst = []
    for run in runs:
        for category in (
            'posterior',
            'effective_effects_and_geometry',
            'predictive',
        ):
            selected = [
                row
                for row in coordinates
                if (row['attempt'], row['arm'], row['fold'], row['category'])
                == (run['attempt'], run['arm'], run['fold'], category)
            ]
            for metric, reverse in (
                ('rhat_rank_split', True),
                ('ess_bulk', False),
                ('ess_tail_05', False),
            ):
                finite = [row for row in selected if np.isfinite(row[metric])]
                for row in sorted(
                    finite, key=lambda r: r[metric], reverse=reverse
                )[:3]:
                    worst.append({'ranked_by': metric, **row})
    write_csv(out / 'worst_coordinates.csv', worst)
    print(
        f'Complete: {sum(r["status"] == "complete" for r in runs)} / {len(runs)}; '
        f'passing: {sum(r["passed"] is True for r in runs)}; '
        f'predictive diagnostics complete: {sum(r["predictive_status"] == "complete" for r in runs)}',
        flush=True,
    )


def source_inventory(fit_root, retry_root, score_roots):
    """Return inexpensive change markers for fit and prediction inputs."""
    paths = []
    roots = [(fit_root, score_roots)]
    if retry_root.exists():
        roots.extend(
            (attempt, [attempt / 'score'])
            for attempt in retry_root.iterdir()
            if attempt.is_dir()
        )
    for fit, scores in roots:
        for level in LEVELS:
            for fold in FOLDS:
                paths.extend(
                    (
                        fit / level / fold / 'posterior.npz',
                        fit / level / fold / 'run.json',
                    )
                )
        for score in scores:
            if score.exists():
                paths.extend(score.glob('source_*.json'))
                paths.extend(score.glob('derived_*.npz'))
    marker = []
    for path in paths:
        try:
            stat = path.stat()
        except FileNotFoundError:
            continue
        marker.append((str(path), stat.st_size, stat.st_mtime_ns))
    return tuple(sorted(marker))


def watch(fit_root, retry_root, score_roots, out, workers, interval):
    """Continuously audit new inputs and publish progress atomically."""
    out.mkdir(parents=True, exist_ok=True)
    source_hash = checksum(__file__)
    status_path = out / 'watch_status.json'

    def status(state, error=''):
        value = {
            'state': state,
            'updated_utc': datetime.now(timezone.utc).isoformat(),
            'pid': os.getpid(),
            'workers': workers,
            'interval_seconds': interval,
            'audit_sha256': source_hash,
            'error': error,
        }
        temp = status_path.with_suffix('.tmp')
        temp.write_text(json.dumps(value, indent=2) + '\n')
        temp.replace(status_path)

    with (out / '.watch.lock').open('a') as lock:
        try:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise RuntimeError(
                'Another diagnostics watcher holds the lock'
            ) from exc
        previous = None
        while True:
            if checksum(__file__) != source_hash:
                status(
                    'stopped', 'Diagnostics source changed; restart the watcher'
                )
                raise RuntimeError(
                    'Diagnostics source changed; restart the watcher'
                )
            current = source_inventory(fit_root, retry_root, score_roots)
            if current != previous:
                status('auditing')
                try:
                    audit(fit_root, retry_root, score_roots, out, workers)
                except Exception as exc:
                    status('error', f'{type(exc).__name__}: {exc}')
                    print(
                        f'Audit failed; will retry: {type(exc).__name__}: {exc}',
                        flush=True,
                    )
                else:
                    previous = current
                    status('watching')
            else:
                status('watching')
            time.sleep(interval)


def verify_model(out):
    """Compare NumPyro joint densities with the original model and SciPy."""
    import jax
    import numpyro as npy
    from likelihood_fit import likelihood_model
    from likelihood_reparam import model as reparameterized_model
    from numpyro import handlers
    from numpyro.infer.util import log_density
    from repair_pilot import TAX, W4, index_groups, load_panel, model
    from scipy.special import betainc, betaln, expit
    from scipy.stats import halfnorm, norm

    npy.enable_x64()
    archive_path = Path('eci_work/v11/ext/epoch_zip/benchmark_data.zip')
    reference_path = Path('eci_work/repair_pilot/domain/full/posterior.npz')
    frame, eligibility, folds = load_panel(archive_path)
    indices = index_groups(frame, eligibility)
    rows = np.arange(len(frame))
    raw_y = frame.performance.to_numpy()
    eps = 0.001
    y = np.clip(raw_y, eps, 1 - eps)
    clipped = y
    with np.load(reference_path, allow_pickle=False) as file:
        reference = {name: file[name] for name in COMMON}
    checks = []
    for chain, draw in ((0, 0), (1, 500), (3, 999)):
        base = {name: values[chain, draw] for name, values in reference.items()}
        prior, _ = log_density(
            model, ('domain', eligibility, indices, rows), {}, base
        )
        old, _ = log_density(
            model, ('domain', eligibility, indices, rows, clipped), {}, base
        )
        current, _ = log_density(
            likelihood_model, ('L0', eligibility, indices, rows, y), {}, base
        )
        with handlers.substitute(data=base):
            mu_numpyro, kappa_numpyro = model(
                'domain', eligibility, indices, rows
            )
        bi = eligibility.bi[rows]
        x = base['general'][eligibility.mi[rows]]
        x = (
            x
            + np.append(base['domain'], 0)[indices['domain'][rows]]
            * base['domain_sd']
        )
        eta = base['intercept'][bi] + np.exp(base['log_slope'][bi]) * x
        eta = (
            eta
            + np.append(base['dev'], 0)[indices['dev'][rows]] * base['dev_sd']
        )
        mu = np.clip(expit(eta), 1e-6, 1 - 1e-6)
        kappa = np.exp(base['log_precision'][bi])
        a, b = mu * kappa, (1 - mu) * kappa
        density = (
            (a - 1) * np.log(clipped)
            + (b - 1) * np.log1p(-clipped)
            - betaln(a, b)
        )
        q0 = betainc(a, b, eps)
        q1 = betainc(b, a, eps)
        qi = np.clip(1 - q0 - q1, 0, 1)
        with np.errstate(divide='ignore'):
            censored = np.where(
                y <= eps,
                np.log(q0),
                np.where(y >= 1 - eps, np.log(q1), density),
            )
        checks.append(
            {
                'chain': chain,
                'draw': draw,
                'L0_old_joint_abs_error': abs(float(old - current)),
                'L0_manual_joint_abs_error': abs(
                    float(prior + density.sum() - current)
                ),
                'mu_max_abs_error': float(np.max(np.abs(mu - mu_numpyro))),
                'kappa_max_abs_error': float(
                    np.max(np.abs(kappa - kappa_numpyro))
                ),
            }
        )
        nmodels = eligibility.M
        direction = np.full(nmodels, -1 / np.sqrt(nmodels))
        direction[0] += 1
        z = base['general'] - 2 * direction * np.dot(
            direction, base['general']
        ) / np.dot(direction, direction)
        transformed = {
            name: value
            for name, value in base.items()
            if name not in ('general', 'intercept')
        }
        transformed.update(
            general_mean_z=z[0],
            general_contrast=z[1:],
            intercept_centered=base['intercept']
            + np.exp(base['log_slope']) * z[0] / np.sqrt(nmodels),
        )
        old_transformed, _ = log_density(
            reparameterized_model,
            ('L0', eligibility, indices, rows, y),
            {},
            transformed,
        )
        checks[-1]['L0_reparameterized_joint_abs_error'] = abs(
            float(current - old_transformed)
        )
        for level in ('L1', 'L2', 'L3'):
            extras = {}
            d0 = d1 = np.zeros(len(rows))
            prior_extra = 0.0
            if level in ('L2', 'L3'):
                extras.update(delta0_global=0.2, delta1_global=-0.3)
                prior_extra += norm.logpdf(0.2, scale=0.35) + norm.logpdf(
                    -0.3, scale=0.35
                )
                d0, d1 = 0.2, -0.3
            if level == 'L3':
                z0 = np.linspace(-1.1, 0.9, eligibility.K)
                z1 = np.linspace(0.8, -1.2, eligibility.K)
                extras.update(
                    delta0_sd=0.25, delta1_sd=0.42, delta0_z=z0, delta1_z=z1
                )
                prior_extra += halfnorm.logpdf(
                    0.25, scale=0.5
                ) + halfnorm.logpdf(0.42, scale=0.5)
                prior_extra += norm.logpdf(z0).sum() + norm.logpdf(z1).sum()
                d0 = d0 + 0.25 * z0[bi]
                d1 = d1 + 0.42 * z1[bi]
            logp = censored
            if level != 'L1':
                normalizer = q0 * np.exp(d0) + qi + q1 * np.exp(d1)
                logp = (
                    censored
                    + np.where(y <= eps, d0, np.where(y >= 1 - eps, d1, 0))
                    - np.log(normalizer)
                )
            expected = float(prior) + prior_extra + logp.sum()
            observed, _ = log_density(
                likelihood_model,
                (level, eligibility, indices, rows, y),
                {},
                base | extras,
            )
            checks[-1][f'{level}_manual_joint_abs_error'] = abs(
                expected - float(observed)
            )
            transformed_joint, _ = log_density(
                reparameterized_model,
                (level, eligibility, indices, rows, y),
                {},
                transformed | extras,
            )
            checks[-1][f'{level}_reparameterized_joint_abs_error'] = abs(
                float(observed - transformed_joint)
            )
        numeric_errors = [
            value
            for name, value in checks[-1].items()
            if name.endswith('_error')
        ]
        if not np.isfinite(numeric_errors).all() or max(numeric_errors) > 1e-6:
            raise AssertionError(checks[-1])
        print('Verified joint density for chain, draw', chain, draw, flush=True)
    result = {
        'result': 'pass',
        'scope': 'Shared domain prior and L0-L3 joint density at three fixed physical posterior points; adaptive mass does not alter the target.',
        'rows': len(rows),
        'heldout_rows': int((folds >= 0).sum()),
        'raw_score_min': float(raw_y.min()),
        'raw_score_max': float(raw_y.max()),
        'observation_contract': 'Scores clipped to [0.001, 0.999] before likelihood evaluation.',
        'reference_posterior_sha256': checksum(reference_path),
        'archive_sha256': checksum(archive_path),
        'taxonomy_sha256': checksum(TAX),
        'folds_sha256': checksum(W4 / 'folds.csv'),
        'fit_sha256': checksum(Path(__file__).with_name('likelihood_fit.py')),
        'reparameterization_sha256': checksum(
            Path(__file__).with_name('likelihood_reparam.py')
        ),
        'kernel_sha256': checksum(
            Path(__file__).with_name('likelihood_kernel.py')
        ),
        'repair_sha256': checksum(Path(__file__).with_name('repair_pilot.py')),
        'jax': jax.__version__,
        'numpyro': npy.__version__,
        'checks': checks,
    }
    out.mkdir(parents=True, exist_ok=True)
    (out / 'prior_likelihood_verification.json').write_text(
        json.dumps(result, indent=2) + '\n'
    )
    print(json.dumps(result, indent=2), flush=True)


def self_test(out):
    """Exercise successful, latent failure, sampler failure, and predictive failure gates."""
    rng = np.random.default_rng(431)
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out) as temp:
        root = Path(temp)
        fit = root / 'L3' / 'full'
        fit.mkdir(parents=True)
        shape = (4, 800)
        samples = {
            name: rng.normal(
                size=shape
                + (
                    (7,)
                    if name
                    in {
                        'general',
                        'intercept',
                        'log_slope',
                        'log_precision',
                        'domain',
                        'dev',
                        'delta0_z',
                        'delta1_z',
                    }
                    else ()
                )
            )
            for name in required_sites('L3')
        }
        metadata = {
            'arm': 'L3',
            'fold': 'full',
            'draws': 800,
            'divergences': 0,
            'depth_hits': 0,
        }
        (fit / 'run.json').write_text(json.dumps(metadata))
        np.savez(fit / 'posterior.npz', **samples)
        score = root / 'score'
        score.mkdir()
        predictions = {
            name: rng.normal(size=shape)
            for name in PREDICTIVE_REQUIRED
            | {'expected_score_model_domain', 'expected_score_model_overall'}
        }
        np.savez(score / 'derived_L3_full.npz', **predictions)

        def source():
            return {
                'arm': 'L3',
                'fold': 'full',
                'posterior': str((fit / 'posterior.npz').resolve()),
                'posterior_sha256': checksum(fit / 'posterior.npz'),
                'chains': 4,
                'draws_per_chain': 800,
            }

        (score / 'source_L3_full.json').write_text(json.dumps(source()))
        run, _, _, _ = audit_run(fit, 'L3', 'full', 'test', [score])
        assert run['passed'] and run['predictive_passed'], run
        samples['delta0_z'][0, :, 2] += 8
        np.savez(fit / 'posterior.npz', **samples)
        run, _, variables, _ = audit_run(fit, 'L3', 'full', 'test', [score])
        assert not run['passed'] and run['predictive_status'] == 'error', run
        assert any(
            v['variable'] == 'delta0_z' and v['failed_coordinates']
            for v in variables
        )
        samples['delta0_z'][0, :, 2] -= 8
        samples['domain'][0, 0, 0] = np.nan
        np.savez(fit / 'posterior.npz', **samples)
        run, _, variables, _ = audit_run(fit, 'L3', 'full', 'test', [score])
        assert not run['passed'] and any(
            v['nonfinite_coordinates'] for v in variables
        ), run
        samples['domain'][0, 0, 0] = 0
        np.savez(fit / 'posterior.npz', **samples)
        metadata['divergences'] = 1
        (fit / 'run.json').write_text(json.dumps(metadata))
        run, _, _, _ = audit_run(fit, 'L3', 'full', 'test', [score])
        assert not run['passed'] and 'divergences' in run['failure_reasons'], (
            run
        )
        metadata['divergences'] = 0
        (fit / 'run.json').write_text(json.dumps(metadata))
        predictions['expected_zero_total'][0, :] += 8
        np.savez(score / 'derived_L3_full.npz', **predictions)
        (score / 'source_L3_full.json').write_text(json.dumps(source()))
        run, _, _, _ = audit_run(fit, 'L3', 'full', 'test', [score])
        assert run['passed'] and not run['predictive_passed'], run
        wrong_source = source()
        wrong_source['posterior'] = str(
            (root / 'another_attempt.npz').resolve()
        )
        (score / 'source_L3_full.json').write_text(json.dumps(wrong_source))
        run, _, _, _ = audit_run(fit, 'L3', 'full', 'test', [score])
        assert run['passed'] and run['predictive_status'] == 'error', run
        (score / 'source_L3_full.json').write_text(json.dumps(source()))
        pilot = root / 'pilot' / 'L3' / 'full'
        pilot.mkdir(parents=True)
        (pilot / 'posterior.npz').write_bytes(
            (fit / 'posterior.npz').read_bytes()
        )
        (pilot / 'run.json').write_text(
            json.dumps({'arm': 'L3', 'fold': 'full', 'seed': 431})
        )
        metadata.update(
            seed=20431,
            warmup=750,
            draws=2000,
            max_tree_depth=12,
            max_steps=50,
            target_accept=0.99,
            metric_diagonal_shrinkage=0.01,
            adapt_mass_matrix=False,
            mass_block=[
                'general',
                'intercept',
                'log_slope',
                'dev_sd',
                'domain_sd',
            ],
            initialization='last unconstrained draw per pilot chain',
            initial_step_size=0.05,
            pilot_run_sha256=checksum(pilot / 'run.json'),
            pilot_posterior_sha256=checksum(pilot / 'posterior.npz'),
            hashes={
                'likelihood_retry.py': checksum(
                    Path(__file__).with_name('likelihood_retry.py')
                )
            },
        )
        (fit / 'run.json').write_text(json.dumps(metadata))
        run, _, _, _ = audit_run(
            fit, 'L3', 'full', 'metric_v1', [score], pilot_root=root / 'pilot'
        )
        assert not any(
            reason.startswith('metadata_')
            for reason in run['failure_reasons'].split(';')
        ), run
        # Keep the synthetic chain size small while testing metadata separately.
        metadata['draws'] = 800
        (fit / 'run.json').write_text(json.dumps(metadata))
        run, _, _, _ = audit_run(
            fit, 'L3', 'full', 'metric_v1', [score], pilot_root=root / 'pilot'
        )
        assert 'metadata_retry_settings' in run['failure_reasons'], run
        metadata['pilot_posterior_sha256'] = 'bad'
        (fit / 'run.json').write_text(json.dumps(metadata))
        run, _, _, _ = audit_run(
            fit, 'L3', 'full', 'metric_v1', [score], pilot_root=root / 'pilot'
        )
        assert 'metadata_pilot_posterior_hash' in run['failure_reasons'], run
    result = {
        'result': 'pass',
        'cases': [
            'passing L3',
            'latent chain shift',
            'nonfinite latent',
            'divergence',
            'predictive chain shift',
            'stale predictive source rejected',
            'same-hash wrong-attempt source rejected',
            'retry settings and pilot hash mismatches rejected',
        ],
    }
    (out / 'self_test.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result), flush=True)


def verify_l1_wrapper(out):
    """Compare the split L1 implementation and its full gradient."""
    import jax
    import jax.numpy as jnp
    import numpyro as npy
    from likelihood_fit import likelihood_model
    from likelihood_fit_l1 import model as split_model
    from numpyro.infer.util import log_density
    from repair_pilot import index_groups, load_panel

    npy.enable_x64()
    archive_path = Path('eci_work/v11/ext/epoch_zip/benchmark_data.zip')
    reference_path = Path('eci_work/repair_pilot/domain/full/posterior.npz')
    frame, eligibility, _ = load_panel(archive_path)
    indices = index_groups(frame, eligibility)
    rows = np.arange(len(frame))
    y = frame.performance.to_numpy().clip(0.001, 0.999)
    args = ('L1', eligibility, indices, rows, y)
    with np.load(reference_path, allow_pickle=False) as file:
        reference = {name: file[name] for name in COMMON}
    checks = []
    for chain, draw in ((0, 0), (1, 500), (3, 999)):
        base = {name: values[chain, draw] for name, values in reference.items()}
        full, _ = log_density(likelihood_model, args, {}, base)
        split, _ = log_density(split_model, args, {}, base)
        error = abs(float(full - split))
        if not np.isfinite(error) or error > 1e-6:
            raise AssertionError(f'joint mismatch at {chain}, {draw}: {error}')
        checks.append({'chain': chain, 'draw': draw, 'joint_abs_error': error})
    base = {
        name: jnp.asarray(values[0, 0]) for name, values in reference.items()
    }

    def joint(model, values):
        return log_density(model, args, {}, values)[0]

    value_full, grad_full = jax.jit(
        jax.value_and_grad(lambda x: joint(likelihood_model, x))
    )(base)
    value_split, grad_split = jax.jit(
        jax.value_and_grad(lambda x: joint(split_model, x))
    )(base)
    differences = {}
    nonfinite = {}
    for name in base:
        full = np.asarray(grad_full[name])
        split = np.asarray(grad_split[name])
        nonfinite[name] = {
            'full': int((~np.isfinite(full)).sum()),
            'split': int((~np.isfinite(split)).sum()),
            'total': int(full.size),
        }
        valid = np.isfinite(full) & np.isfinite(split)
        differences[name] = (
            float(np.max(np.abs(full[valid] - split[valid])))
            if valid.any()
            else None
        )
    finite = all(v['full'] == 0 and v['split'] == 0 for v in nonfinite.values())
    match = finite and all(
        np.allclose(
            grad_full[name],
            grad_split[name],
            rtol=1e-8,
            atol=1e-7,
            equal_nan=False,
        )
        for name in base
    )
    passed = bool(
        finite
        and match
        and np.isfinite(value_full)
        and np.isfinite(value_split)
    )
    result = {
        'result': 'pass' if passed else 'fail',
        'scope': 'Three full-panel joints and all latent gradients at chain 0, draw 0.',
        'rows': len(rows),
        'boundary_rows': int(((y <= 0.001) | (y >= 0.999)).sum()),
        'observation_contract': 'Scores clipped to [0.001, 0.999] before likelihood evaluation.',
        'checks': checks,
        'gradient_joint_abs_error': abs(float(value_full - value_split)),
        'gradient_max_abs_errors': differences,
        'gradient_nonfinite_counts': nonfinite,
        'reference_posterior_sha256': checksum(reference_path),
        'archive_sha256': checksum(archive_path),
        'wrapper_sha256': checksum(
            Path(__file__).with_name('likelihood_fit_l1.py')
        ),
        'fit_sha256': checksum(Path(__file__).with_name('likelihood_fit.py')),
        'kernel_sha256': checksum(
            Path(__file__).with_name('likelihood_kernel.py')
        ),
    }
    out.mkdir(parents=True, exist_ok=True)
    (out / 'l1_wrapper_verification.json').write_text(
        json.dumps(result, indent=2, allow_nan=False) + '\n'
    )
    print(json.dumps(result, indent=2, allow_nan=False), flush=True)
    if not passed:
        raise AssertionError('Nonfinite or mismatched L1 full-panel gradients')


def verify_full_gradients(out):
    """Check finite full-panel gradients for L1-L3 at retained points."""
    import jax
    import jax.numpy as jnp
    import numpyro as npy
    from likelihood_fit import likelihood_model
    from numpyro.infer.util import log_density
    from repair_pilot import index_groups, load_panel

    npy.enable_x64()
    archive_path = Path('eci_work/v11/ext/epoch_zip/benchmark_data.zip')
    reference_path = Path('eci_work/repair_pilot/domain/full/posterior.npz')
    frame, eligibility, _ = load_panel(archive_path)
    indices = index_groups(frame, eligibility)
    rows = np.arange(len(frame))
    y = frame.performance.to_numpy().clip(0.001, 0.999)
    with np.load(reference_path, allow_pickle=False) as file:
        reference = {name: file[name] for name in COMMON}
    checks = []
    kernel_path = Path(__file__).with_name('likelihood_kernel.py')
    kernel_hash = checksum(kernel_path)
    for level in ('L1', 'L2', 'L3'):
        args = (level, eligibility, indices, rows, y)

        def joint(values):
            return log_density(likelihood_model, args, {}, values)[0]

        evaluate = jax.jit(jax.value_and_grad(joint))
        for chain, draw in ((0, 0), (1, 500), (3, 999)):
            base = {
                name: jnp.asarray(values[chain, draw])
                for name, values in reference.items()
            }
            if level in ('L2', 'L3'):
                base.update(
                    delta0_global=jnp.array(0.2), delta1_global=jnp.array(-0.3)
                )
            if level == 'L3':
                base.update(
                    delta0_sd=jnp.array(0.25),
                    delta1_sd=jnp.array(0.42),
                    delta0_z=jnp.linspace(-1.1, 0.9, eligibility.K),
                    delta1_z=jnp.linspace(0.8, -1.2, eligibility.K),
                )
            value, gradient = evaluate(base)
            by_site = {}
            for name, values in gradient.items():
                values = np.asarray(values)
                finite = np.isfinite(values)
                by_site[name] = {
                    'nonfinite': int((~finite).sum()),
                    'coordinates': int(values.size),
                    'max_abs': float(np.max(np.abs(values[finite])))
                    if finite.any()
                    else None,
                }
            check = {
                'level': level,
                'chain': chain,
                'draw': draw,
                'joint_finite': bool(np.isfinite(value)),
                'sites': by_site,
            }
            checks.append(check)
            print(
                level,
                chain,
                draw,
                'nonfinite gradient coordinates:',
                sum(site['nonfinite'] for site in by_site.values()),
                flush=True,
            )
    frozen = kernel_hash == checksum(kernel_path)
    passed = frozen and all(
        c['joint_finite']
        and all(v['nonfinite'] == 0 for v in c['sites'].values())
        for c in checks
    )
    result = {
        'result': 'pass' if passed else 'fail',
        'scope': 'All full-joint parameter gradients at three retained structural posterior points.',
        'rows': len(rows),
        'boundary_rows': int(((y <= 0.001) | (y >= 0.999)).sum()),
        'observation_contract': 'Scores clipped to [0.001, 0.999] before likelihood evaluation.',
        'endpoint_parameters': 'L2: globals 0.2,-0.3. L3: globals 0.2,-0.3, scales 0.25,0.42, benchmark z linearly spaced [-1.1,0.9] and [0.8,-1.2].',
        'kernel_stable_during_check': frozen,
        'kernel_sha256': kernel_hash,
        'fit_sha256': checksum(Path(__file__).with_name('likelihood_fit.py')),
        'reference_posterior_sha256': checksum(reference_path),
        'archive_sha256': checksum(archive_path),
        'checks': checks,
    }
    out.mkdir(parents=True, exist_ok=True)
    (out / 'full_gradient_verification.json').write_text(
        json.dumps(result, indent=2, allow_nan=False) + '\n'
    )
    if not passed:
        raise AssertionError(
            'Nonfinite gradients or source changed during verification'
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fits', type=Path, default=FIT_ROOT)
    parser.add_argument('--retries', type=Path, default=RETRY_ROOT)
    parser.add_argument('--score', type=Path, action='append')
    parser.add_argument('--out', type=Path, default=OUT)
    parser.add_argument('--verify', action='store_true')
    parser.add_argument('--verify-l1', action='store_true')
    parser.add_argument('--verify-gradients', action='store_true')
    parser.add_argument('--self-test', action='store_true')
    parser.add_argument('--watch', action='store_true')
    parser.add_argument('--workers', type=int, default=1)
    parser.add_argument('--interval', type=int, default=20)
    args = parser.parse_args()
    if not 1 <= args.workers <= 12 or not 1 <= args.interval <= 60:
        parser.error('workers must be 1–12 and interval must be 1–60 seconds')
    if args.verify:
        verify_model(args.out)
    elif args.verify_l1:
        verify_l1_wrapper(args.out)
    elif args.verify_gradients:
        verify_full_gradients(args.out)
    elif args.self_test:
        self_test(args.out)
    elif args.watch:
        watch(
            args.fits,
            args.retries,
            args.score or [args.fits / 'score'],
            args.out,
            args.workers,
            args.interval,
        )
    else:
        audit(
            args.fits,
            args.retries,
            args.score or [args.fits / 'score'],
            args.out,
            args.workers,
        )


if __name__ == '__main__':
    main()
