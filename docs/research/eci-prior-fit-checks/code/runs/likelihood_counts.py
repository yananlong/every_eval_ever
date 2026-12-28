"""Audit count provenance and run the small, matched CadEval count pilot."""

import argparse
import hashlib
import io
import json
import math
import re
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import pandas as pd
from scipy.special import betainc, betaincc, betaln, expit, gammaln, logsumexp
from scipy.stats import betabinom, binom

ROOT = Path(__file__).resolve().parents[5]
ZIP = ROOT / 'docs/research/eci-prior-fit-checks/inputs/benchmark_data.zip'
ZIP_HASH = '9d728f9f8635069812530a157aef7a6cec935fffc93f33d3031bad5c6888b1d5'
OUT = ROOT / 'eci_work/likelihood_pilot/counts'
CROSSWALK = (
    ROOT / 'eci_work/team-luna/eci-imputation/crosswalk/eee_source_pairs.csv'
)
EEE_ROOTS = (
    ROOT / 'eci_work/v11/ext/eee_union/repo',
    ROOT / 'eci_work/v11/ext/eee/repo',
)
FOLDS = ROOT / 'docs/research/eci-prior-fit-checks/results/W/W4/folds.csv'
DASHBOARD = OUT / 'cadeval_dashboard_data.json'
DASHBOARD_HASH = (
    '523e1c821bc99cf23741f1ae371de2afe61b478f305d90b5b9f0677ad355b9eb'
)
FIT_NAME = 'epoch_capabilities_index/processed_data_for_eci.csv'
PRIORITY = (
    'OTIS Mock AIME 2024-2025',
    'FrontierMath-Tier-4-2025-07-01-Private',
    'FrontierMath-Tier-4-v2-Private',
    'Mystery Game Puzzles',
    'Furniture Assembly',
    'ProofBench',
)
PRIMARY_SOURCES = {
    'cad_dashboard': 'https://willpatrick.xyz/cadevalresults_20250422_095709/',
    'cad_data': 'https://willpatrick.xyz/cadevalresults_20250422_095709/dashboard_data.json',
    'cad_method_current_code_unpinned': 'https://github.com/wgpatrick/cadeval/blob/main/scripts/process_results.py',
    'otis': 'https://epoch.ai/benchmarks/otis-mock-aime-2024-2025',
    'frontier_v1': 'https://epoch.ai/frontiermath/tiers-1-4/about',
    'frontier_v2': 'https://epoch.ai/benchmarks/frontiermath-tier-4-v2',
    'mystery': 'https://epoch.ai/benchmarks/mystery-game-puzzles',
    'furniture': 'https://epoch.ai/benchmarks/furniture-assembly',
    'proofbench': 'https://www.vals.ai/benchmarks/proof_bench',
}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_csv(z, name):
    return pd.read_csv(io.BytesIO(z.read(name)))


def simple(v):
    if pd.isna(v):
        return ''
    return str(v)


def source_inventory(panel, metadata, z):
    rows = []
    for benchmark, group in panel.groupby('benchmark', sort=False):
        config = metadata.loc[benchmark]
        raw = read_csv(z, config.source_file)
        by_version = {
            str(k): r for k, r in raw.groupby('Model version', dropna=False)
        }
        for p in group.itertuples():
            match = by_version.get(str(p.model_version), raw.iloc[0:0]).copy()
            values = pd.to_numeric(
                match[config.score_column], errors='coerce'
            ) * float(config['scale'])
            calculated = (
                (values - config.random_baseline)
                / (config.score_ceiling - config.random_baseline)
            ).clip(0, 1)
            match = match.loc[
                np.isclose(calculated, p.performance, rtol=0, atol=1e-10)
            ].copy()
            if simple(p.source) and 'Source' in match.columns:
                match = match[
                    match['Source'].fillna('').astype(str).eq(str(p.source))
                ]
            scaled_values = pd.to_numeric(
                match[config.score_column], errors='coerce'
            ) * float(config['scale'])
            distinct = np.unique(scaled_values.dropna().to_numpy())
            raw_value = float(distinct[0]) if len(distinct) == 1 else np.nan
            row = match.iloc[0] if len(match) == 1 else None
            notes = simple(row.get('Notes', '')) if row is not None else ''
            if notes.startswith('ProofBench v1.0-era value'):
                version = 'v1.0-era per frozen Epoch notes'
            elif notes.startswith('ProofBench v1.1 re-grade'):
                version = 'v1.1 per frozen Epoch notes'
            else:
                version = 'not explicitly stated in matched row'
            rec = {
                'row': p.Index,
                'model_id': p.model_id,
                'benchmark_id': p.benchmark_id,
                'model': p.model,
                'model_version': p.model_version,
                'benchmark': benchmark,
                'benchmark_release_date': p.benchmark_release_date,
                'fit_source': simple(p.source),
                'processed_score': float(p.performance),
                'source_file': config.source_file,
                'source_score_column': config.score_column,
                'source_scale': float(config['scale']),
                'random_baseline': float(config.random_baseline),
                'fixed_ceiling': float(config.score_ceiling),
                'matching_source_rows': len(match),
                'unique_matching_scaled_values': len(distinct),
                'reported_score_scaled': raw_value,
                'source_row_id': simple(row.get('id', ''))
                if row is not None
                else '',
                'reported_mean_score': row.get('mean_score', np.nan)
                if row is not None
                else np.nan,
                'source_log': simple(row.get('Logs', ''))
                if row is not None
                else '',
                'source_link': simple(
                    row.get('Source link', row.get('Source', ''))
                )
                if row is not None
                else '',
                'source_model_name': simple(row.get('Name', ''))
                if row is not None
                else '',
                'source_notes': notes,
                'proofbench_version': version
                if benchmark == 'ProofBench'
                else '',
            }
            if math.isnan(raw_value):
                rec['raw_score_resolution'] = (
                    'missing_or_multiple_distinct_matches'
                )
                rec['endpoint_origin'] = 'unresolved_matching_raw_values'
            else:
                rec['raw_score_resolution'] = (
                    'unique_value_unique_row'
                    if len(match) == 1
                    else 'unique_value_multiple_rows'
                )
                floor, ceiling = rec['random_baseline'], rec['fixed_ceiling']
                if p.performance <= 0:
                    if raw_value < floor - 1e-12:
                        rec['endpoint_origin'] = (
                            'below_chance_floor_clipped_to_zero'
                        )
                    elif abs(raw_value) < 1e-12:
                        rec['endpoint_origin'] = 'reported_raw_zero'
                    else:
                        rec['endpoint_origin'] = 'at_chance_floor_nonzero_raw'
                elif p.performance >= 1:
                    if raw_value > ceiling + 1e-12:
                        rec['endpoint_origin'] = (
                            'above_fixed_ceiling_clipped_to_one'
                        )
                    elif abs(raw_value - 1) < 1e-12:
                        rec['endpoint_origin'] = 'reported_raw_one'
                    else:
                        rec['endpoint_origin'] = 'at_fixed_ceiling_below_one'
                else:
                    rec['endpoint_origin'] = 'processed_interior'
            if math.isnan(raw_value):
                rec['raw_endpoint'] = 'unknown'
            elif abs(raw_value) < 1e-12:
                rec['raw_endpoint'] = 'reported_raw_zero'
            elif abs(raw_value - 1) < 1e-12:
                rec['raw_endpoint'] = 'reported_raw_one'
            else:
                rec['raw_endpoint'] = (
                    'reported_raw_interior_or_outside_unit_range'
                )
            rec['further_beta_clip'] = bool(
                p.performance < 0.001 or p.performance > 0.999
            )
            rec['rounding_status'] = (
                'source precision and rounding mechanism not established by this aggregate row'
            )
            rows.append(rec)
    return pd.DataFrame(rows).sort_values('row').reset_index(drop=True)


def crosswalk_inventory(audit):
    pairs = pd.read_csv(CROSSWALK).fillna('')
    pairs['local_aggregate'] = pairs.object_path.map(
        lambda x: any((root / x).is_file() for root in EEE_ROOTS)
    )
    pairs['local_sidecar'] = pairs.object_path.map(
        lambda x: any(
            (root / x.replace('.json', '_samples.jsonl')).is_file()
            for root in EEE_ROOTS
        )
    )
    pairs['same_upstream_class'] = pairs.source_class.eq('same-upstream')
    pairs['same_upstream_local_sidecar'] = (
        pairs.same_upstream_class & pairs.local_sidecar
    )
    out = (
        pairs.groupby(['model_group', 'eci_benchmark'], as_index=False)
        .agg(
            eee_pair_rows=('model_id', 'size'),
            eee_local_aggregates=('local_aggregate', 'sum'),
            eee_local_sidecars=('local_sidecar', 'sum'),
            eee_same_upstream_pairs=('same_upstream_class', 'sum'),
            eee_same_upstream_local_sidecars=(
                'same_upstream_local_sidecar',
                'sum',
            ),
        )
        .rename(columns={'model_group': 'model', 'eci_benchmark': 'benchmark'})
    )
    return audit.merge(out, on=['model', 'benchmark'], how='left').fillna(
        {
            'eee_pair_rows': 0,
            'eee_local_aggregates': 0,
            'eee_local_sidecars': 0,
            'eee_same_upstream_pairs': 0,
            'eee_same_upstream_local_sidecars': 0,
        }
    ), pairs


def eee_count_evidence(pairs):
    """Inventory selected local aggregates that could contain count evidence."""
    pattern = re.compile(
        r'(?:^|_)(?:total|correct|pass(?:es|ed)?|sample(?:s)?|'
        r'success(?:es|ful)?|count|attempt(?:s)?)(?:_|$)',
        re.IGNORECASE,
    )

    def fields(value, prefix=''):
        if isinstance(value, dict):
            for key, item in value.items():
                path = f'{prefix}.{key}'
                if pattern.search(key) and isinstance(item, (int, float, str)):
                    yield {'path': path, 'value': item}
                yield from fields(item, path)
        elif isinstance(value, list):
            for item in value:
                yield from fields(item, prefix + '[]')

    selected = pairs[
        pairs.same_upstream_class | pairs.eci_benchmark.isin(PRIORITY)
    ]
    records = []
    for row in selected.itertuples():
        path = next(
            (
                root / row.object_path
                for root in EEE_ROOTS
                if (root / row.object_path).is_file()
            ),
            EEE_ROOTS[0] / row.object_path,
        )
        record = {
            'model': row.model_group,
            'benchmark': row.eci_benchmark,
            'source': row.src,
            'source_class_label': row.source_class,
            'epoch_model_version': row.epoch_version,
            'object_path': row.object_path,
            'result_index': int(row.res_idx),
            'local_aggregate': path.is_file(),
            'local_sidecar': bool(row.local_sidecar),
            'object_sha256': '',
            'countlike_scalar_fields': '',
            'interpretation': 'aggregate unavailable locally',
        }
        if path.is_file():
            content = path.read_bytes()
            result = json.loads(content)['evaluation_results'][int(row.res_idx)]
            if result['evaluation_name'] != row.evaluation_name:
                raise ValueError(
                    f'EEE result index mismatch in {row.object_path}'
                )
            record['object_sha256'] = hashlib.sha256(content).hexdigest()
            record['countlike_scalar_fields'] = json.dumps(
                list(fields(result)), sort_keys=True
            )
            record['interpretation'] = (
                'countlike scalar fields are leads, not established success-count pairs'
            )
            if row.eci_benchmark == 'Terminal Bench':
                record['interpretation'] = (
                    'selected success numerator absent; 435 sample metadata can be '
                    'the adapter fallback 87 tasks x 5 rather than a verified run count'
                )
        records.append(record)
    return pd.DataFrame(records)


def verified_cad(audit, z, dashboard):
    cad = read_csv(z, 'cad_eval_external.csv').set_index('Model version')
    metadata = dashboard['meta_statistics']
    attempts = dashboard['results_by_model']
    records, outcome_rows = [], []
    for p in audit[audit.benchmark.eq('CadEval')].itertuples():
        raw = cad.loc[p.model_version]
        if isinstance(raw, pd.DataFrame):
            raise ValueError(
                'Multiple CadEval source rows for a selected version'
            )
        source_name = str(raw['Name'])
        if source_name not in metadata or source_name not in attempts:
            raise ValueError(f'No dashboard model {source_name}')
        stat = metadata[source_name]['default']
        trials = [r for r in attempts[source_name] if r['Prompt'] == 'default']
        keys = [(r['Task ID'], r['Rep ID']) for r in trials]
        passes = sum(r['Overall Passed'] == 'Pass' for r in trials)
        if (
            len(trials) != stat['total_replicates']
            or passes != stat['overall_pass_count']
            or len(set(keys)) != len(keys)
            or any(r['Overall Passed'] not in ('Pass', 'Fail') for r in trials)
            or int(raw['Total tasks']) != len(trials)
            or int(raw['Total Passes']) != passes
            or not np.isclose(
                p.reported_score_scaled,
                passes / len(trials),
                rtol=0,
                atol=1e-12,
            )
        ):
            raise ValueError(f'CadEval count mismatch for {source_name}')
        exact_version = source_name == p.model_version
        tasks = {r['Task ID'] for r in trials}
        if (
            len(tasks) != 25
            or len(trials) != 50
            or any(sum(k[0] == task for k in keys) != 2 for task in tasks)
        ):
            raise ValueError(f'Unexpected replicate design for {source_name}')
        if exact_version:
            reason = ''
        elif p.model_version.endswith('_medium'):
            reason = 'primary dashboard does not establish Epoch-assigned medium reasoning effort'
        else:
            reason = 'primary dashboard uses an unversioned model alias; exact ECI deployment unverified'
        records.append(
            {
                'row': p.row,
                'model_id': p.model_id,
                'benchmark_id': p.benchmark_id,
                'model': p.model,
                'epoch_model_version': p.model_version,
                'primary_source_model_name': source_name,
                'dashboard_run_id': dashboard['run_id'],
                'prompt': 'default',
                'k_passes': passes,
                'n_attempts': len(trials),
                'unique_tasks': len(tasks),
                'replicates_per_task': 2,
                'raw_score': p.reported_score_scaled,
                'eci_processed_score': p.processed_score,
                'count_evidence': 'primary dashboard attempt verdicts and aggregate counts agree with frozen ZIP',
                'source_name_matches_eci_version': exact_version,
                'eligible_exact_version': exact_version,
                'exclusion_reason': reason,
                'source_provider': trials[0]['Provider'],
                'source_reported_temperature': 1.0
                if source_name == 'claude-3-7-sonnet-20250219'
                else 0.4,
                'source_reported_extended_thinking': 'true'
                if source_name == 'claude-3-7-sonnet-20250219'
                else 'not documented',
                'source_reported_thinking_budget': 2500
                if source_name == 'claude-3-7-sonnet-20250219'
                else None,
                'setting_note': 'documented in original dashboard; ECI itself does not independently specify the full settings',
                'primary_data_sha256': DASHBOARD_HASH,
            }
        )
        for r in trials:
            outcome_rows.append(
                {
                    'row': p.row,
                    'model_id': p.model_id,
                    'benchmark_id': p.benchmark_id,
                    'source_model': source_name,
                    'task_id': r['Task ID'],
                    'replicate_id': r['Rep ID'],
                    'success': int(r['Overall Passed'] == 'Pass'),
                    'eligible_exact_version': exact_version,
                }
            )
    records = pd.DataFrame(records).sort_values('row').reset_index(drop=True)
    outcome_rows = (
        pd.DataFrame(outcome_rows)
        .sort_values(['row', 'task_id', 'replicate_id'])
        .reset_index(drop=True)
    )
    task_replicates = {
        frozenset(zip(group.task_id, group.replicate_id))
        for _, group in outcome_rows.groupby('row')
    }
    if len(task_replicates) != 1 or set(outcome_rows.replicate_id) != {1, 2}:
        raise ValueError(
            'CadEval models do not share the documented task pattern'
        )
    return records, outcome_rows


def bb_pmf(k, n, a, b):
    return np.exp(
        gammaln(n + 1)
        - gammaln(k + 1)
        - gammaln(n - k + 1)
        + betaln(k + a, n - k + b)
        - betaln(a, b)
    )


def beta_bin_pmf(k, n, a, b):
    lo, hi = max(0.0, (k - 0.5) / n), min(1.0, (k + 0.5) / n)
    if k <= n / 2:
        value = betainc(a, b, hi) - betainc(a, b, lo)
    else:
        value = betaincc(a, b, lo) - betaincc(a, b, hi)
    return np.maximum(value, 0.0)


def support(n, a, b, kind):
    fn = bb_pmf if kind == 'beta_binomial' else beta_bin_pmf
    return np.asarray([fn(k, n, a, b) for k in range(n + 1)])


def synthetic_checks():
    a = np.array([0.2, 1.0, 4.0, 20.0])
    b = np.array([0.7, 2.0, 3.0, 10.0])
    checks = {}
    for n in (1, 7, 50):
        for kind in ('beta_binomial', 'discretized_beta'):
            mass = support(n, a, b, kind)
            checks[f'{kind}_n{n}_normalizes'] = bool(
                np.max(np.abs(mass.sum(axis=0) - 1)) < 1e-10
            )
        ours = support(n, a, b, 'beta_binomial')
        scipy = np.asarray([betabinom.pmf(k, n, a, b) for k in range(n + 1)])
        checks[f'bb_n{n}_matches_scipy'] = bool(
            np.max(np.abs(ours - scipy)) < 1e-10
        )
        p0 = np.exp(betaln(a, b + n) - betaln(a, b))
        pn = np.exp(betaln(a + n, b) - betaln(a, b))
        checks[f'bb_n{n}_endpoint_formula'] = bool(
            np.allclose(ours[0], p0, atol=1e-10)
            and np.allclose(ours[-1], pn, atol=1e-10)
        )
    p, phi, n = 0.37, 1e6, 20
    checks['bb_high_concentration_approaches_binomial'] = bool(
        np.max(
            np.abs(
                support(n, p * phi, (1 - p) * phi, 'beta_binomial')
                - binom.pmf(np.arange(n + 1), n, p)
            )
        )
        < 1e-5
    )
    rng = np.random.default_rng(731106)
    simulated = rng.binomial(12, rng.beta(2.0, 5.0, 200_000))
    empirical = np.bincount(simulated, minlength=13) / len(simulated)
    expected = support(12, 2.0, 5.0, 'beta_binomial')
    checks['bb_synthetic_predictive_frequencies'] = bool(
        np.max(np.abs(empirical - expected)) < 0.003
    )
    return checks


def posterior_grid(cad, grid_size):
    # Approximate the stated priors on a fixed two-dimensional grid.
    eta = np.linspace(-7.5, 7.5, grid_size)
    log_phi = np.linspace(-4.0, 7.0, grid_size)
    e, lp = np.meshgrid(eta, log_phi, indexing='ij')
    mu, phi = expit(e).ravel(), np.exp(lp).ravel()
    a, b = mu * phi, (1 - mu) * phi
    log_prior = (-0.5 * (e / 1.5) ** 2 - 0.5 * (lp - np.log(10)) ** 2).ravel()
    log_prior -= logsumexp(log_prior)
    n = int(cad.n_attempts.iloc[0])
    if not cad.n_attempts.eq(n).all():
        raise ValueError('Pilot support requires one common denominator')
    by_arm = {}
    for kind in ('beta_binomial', 'discretized_beta'):
        probabilities = support(n, a, b, kind)
        support_error = np.max(np.abs(probabilities.sum(axis=0) - 1))
        if support_error > 1e-8 or not np.isfinite(probabilities).all():
            raise ValueError(
                f'{kind} probability support failure: {support_error}'
            )
        with np.errstate(divide='ignore'):
            observed_logp = np.log(probabilities[cad.k_passes.to_numpy(int)])
        predictions = []
        for fold in sorted(cad.fold.unique()):
            test = np.flatnonzero(cad.fold.to_numpy() == fold)
            train = np.flatnonzero(cad.fold.to_numpy() != fold)
            if (
                not len(test)
                or not len(train)
                or np.intersect1d(test, train).size
            ):
                raise ValueError('Invalid split')
            weight = log_prior + observed_logp[train].sum(axis=0)
            weight = np.exp(weight - logsumexp(weight))
            predictive = probabilities @ weight
            predictive /= predictive.sum()
            cumulative = np.cumsum(predictive)
            lower = int(np.searchsorted(cumulative, 0.05))
            upper = int(np.searchsorted(cumulative, 0.95))
            pred_mean = float(predictive @ np.arange(n + 1))
            for i in test:
                obs = int(cad.k_passes.iloc[i])
                predictions.append(
                    {
                        'row': int(cad.row.iloc[i]),
                        'model_id': cad.model_id.iloc[i],
                        'benchmark_id': cad.benchmark_id.iloc[i],
                        'fold': int(fold),
                        'arm': kind,
                        'k': obs,
                        'n': n,
                        'train_rows': len(train),
                        'test_rows': len(test),
                        'log_probability': float(np.log(predictive[obs])),
                        'predictive_mean': pred_mean / n,
                        'predictive_p0': float(predictive[0]),
                        'predictive_pn': float(predictive[-1]),
                        'interval_90_lower': lower / n,
                        'interval_90_upper': upper / n,
                        'covered_90': bool(lower <= obs <= upper),
                    }
                )
        by_arm[kind] = {
            'rows': predictions,
            'prior_expected_p0': float(probabilities[0] @ np.exp(log_prior)),
            'prior_expected_pn': float(probabilities[-1] @ np.exp(log_prior)),
            'max_support_normalization_error': float(support_error),
        }
    return by_arm


def pilot(cad, outcome_rows):
    d = cad[cad.eligible_exact_version].copy()
    if len(d) < 5 or d.benchmark_id.nunique() != 1:
        raise ValueError(
            'Pilot requires at least five exact-version rows on one benchmark'
        )
    lo = posterior_grid(d, 161)
    hi = posterior_grid(d, 241)
    table = pd.DataFrame(hi['beta_binomial']['rows']).merge(
        pd.DataFrame(hi['discretized_beta']['rows']),
        on=['row', 'model_id', 'benchmark_id', 'fold', 'k', 'n'],
        validate='one_to_one',
        suffixes=('_beta_binomial', '_discretized_beta'),
    )
    table['delta_log_probability'] = (
        table.log_probability_beta_binomial
        - table.log_probability_discretized_beta
    )
    differences = []
    for arm in hi:
        a = pd.DataFrame(hi[arm]['rows']).set_index('row')
        b = pd.DataFrame(lo[arm]['rows']).set_index('row')
        differences.extend(
            (a.log_probability - b.log_probability).abs().to_list()
        )
    grid_delta = max(differences)
    if grid_delta > 0.01:
        raise ValueError(
            f'Grid refinement changed a point log score by {grid_delta:.6g}'
        )
    exact = outcome_rows[outcome_rows.eligible_exact_version]
    pivot = exact.pivot(
        index=['model_id', 'task_id'], columns='replicate_id', values='success'
    )
    if list(pivot.columns) != [1, 2] or pivot.isna().any().any():
        raise ValueError('Task replication support mismatch')
    pair = (
        (pivot[1] + pivot[2])
        .value_counts()
        .reindex([0, 1, 2], fill_value=0)
        .to_dict()
    )
    counts = exact.groupby('task_id').success.agg(['sum', 'size'])
    summary = {
        'scope': 'Exploratory pooled prediction for held-out exact-version CadEval rows only; no model ability estimate.',
        'limitations': [
            'Eight model rows on a single benchmark are far too few for a general conclusion.',
            'Models share 25 tasks; each task has two replicates, so rows and attempts are dependent.',
            'The exchangeable beta-binomial is a working likelihood, not a model of shared task difficulty.',
            'Models have different generation settings; this predicts this selected observed mixture.',
            'No cross-scale ELPD comparison with the processed-score structural fits is valid.',
            'The historical W4 test labels are retained but train keys are restricted to this count subset.',
        ],
        'input_rows': len(d),
        'benchmark': 'CadEval',
        'attempts_per_row': 50,
        'unique_tasks_per_row': 25,
        'test_folds': sorted(int(x) for x in d.fold.unique()),
        'fold_key_sets': {
            str(fold): {
                'train': [
                    f'{r.model_id}::{r.benchmark_id}'
                    for r in d[d.fold != fold].itertuples()
                ],
                'test': [
                    f'{r.model_id}::{r.benchmark_id}'
                    for r in d[d.fold == fold].itertuples()
                ],
            }
            for fold in sorted(d.fold.unique())
        },
        'train_test_identity': 'same exact CAD row keys and W4 fold labels in both arms; no other observations',
        'likelihoods': {
            'beta_binomial': 'K ~ BetaBinomial(n, mu*phi, (1-mu)*phi)',
            'discretized_beta': 'P(K=k) = P((k-.5)/n <= X < (k+.5)/n), X ~ Beta(mu*phi, (1-mu)*phi), with endpoint bins truncated to [0,1]',
        },
        'priors': {
            'logit_mu': 'Normal(0,1.5)',
            'log_phi': 'Normal(log(10),1)',
            'bounds': 'raw score valid range [0,1], fixed mean asymptotes [0,1]',
        },
        'integrator': {
            'type': 'deterministic 2D grid',
            'grid_size': 241,
            'comparison_grid_size': 161,
            'maximum_point_logscore_grid_difference': grid_delta,
        },
        'pointwise_total_log_probability_difference': float(
            table.delta_log_probability.sum()
        ),
        'pointwise_mean_log_probability_difference': float(
            table.delta_log_probability.mean()
        ),
        'pointwise_delta_min': float(table.delta_log_probability.min()),
        'pointwise_delta_max': float(table.delta_log_probability.max()),
        'observed_boundary_counts': {
            'zero': int((d.k_passes == 0).sum()),
            'one': int((d.k_passes == d.n_attempts).sum()),
        },
        'task_replicate_pair_outcomes': {
            str(k): int(v) for k, v in pair.items()
        },
        'task_total_successes_range_across_exact_models_and_replicates': [
            int(counts['sum'].min()),
            int(counts['sum'].max()),
        ],
        'arms': {},
    }
    for arm, info in hi.items():
        a = pd.DataFrame(info['rows'])
        summary['arms'][arm] = {
            'total_log_probability': float(a.log_probability.sum()),
            'mean_absolute_score_error': float(
                np.abs(a.predictive_mean - a.k / a.n).mean()
            ),
            'empirical_90_interval_coverage': float(a.covered_90.mean()),
            'mean_90_interval_width': float(
                (a.interval_90_upper - a.interval_90_lower).mean()
            ),
            'sum_predicted_zero_probabilities': float(a.predictive_p0.sum()),
            'sum_predicted_one_probabilities': float(a.predictive_pn.sum()),
            'prior_expected_p0': info['prior_expected_p0'],
            'prior_expected_pn': info['prior_expected_pn'],
            'max_support_normalization_error': info[
                'max_support_normalization_error'
            ],
        }
    return table, summary


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, default=OUT)
    parser.add_argument('--audit-only', action='store_true')
    args = parser.parse_args()
    output = args.output
    output.mkdir(parents=True, exist_ok=True)
    if sha(ZIP) != ZIP_HASH or sha(DASHBOARD) != DASHBOARD_HASH:
        raise ValueError('A frozen input hash differs')
    dashboard = json.loads(DASHBOARD.read_text())
    with ZipFile(ZIP) as z:
        panel = read_csv(z, FIT_NAME)
        meta = read_csv(z, 'benchmark_metadata.csv').set_index('benchmark')
        audit = source_inventory(panel, meta, z)
        cad, attempts = verified_cad(audit, z, dashboard)
        headers = {
            bench: list(read_csv(z, meta.loc[bench].source_file).columns)
            for bench in panel.benchmark.unique()
        }
    folds = pd.read_csv(FOLDS)
    if not folds[['model_id', 'benchmark_id']].equals(
        panel[['model_id', 'benchmark_id']]
    ):
        raise ValueError('Frozen W4 keys do not match input')
    audit = audit.merge(
        folds, on=['row', 'model_id', 'benchmark_id'], validate='one_to_one'
    )
    cad = cad.merge(
        folds, on=['row', 'model_id', 'benchmark_id'], validate='one_to_one'
    )
    audit, pairs = crosswalk_inventory(audit)
    eee_evidence = eee_count_evidence(pairs)
    audit['verified_count_in_audited_sources'] = False
    audit['eligible_exact_version'] = False
    audit['count_exclusion_reason'] = (
        'no verified success numerator and scored-attempt denominator in audited sources'
    )
    audit.loc[
        audit.benchmark.eq('Terminal Bench'), 'count_exclusion_reason'
    ] = 'no verified success numerator; EEE sample metadata may use a nominal 87 x 5 fallback'
    for r in cad.itertuples():
        mask = audit.row.eq(r.row)
        audit.loc[mask, 'verified_count_in_audited_sources'] = True
        audit.loc[mask, 'eligible_exact_version'] = bool(
            r.eligible_exact_version
        )
        audit.loc[mask, 'count_exclusion_reason'] = r.exclusion_reason
        audit.loc[mask, 'rounding_status'] = (
            'source counts and per-attempt outcomes directly verified; no count inferred from score'
        )
    audit['raw_endpoint_semantics'] = (
        'unknown: reported score alone does not establish a genuine endpoint count'
    )
    audit.loc[
        audit.verified_count_in_audited_sources, 'raw_endpoint_semantics'
    ] = 'direct attempt outcomes available; see CadEval counts'
    tests = synthetic_checks()
    if not all(tests.values()):
        raise AssertionError(f'Synthetic checks failed: {tests}')
    predictions, pilot_summary = (None, None)
    if not args.audit_only:
        predictions, pilot_summary = pilot(cad, attempts)
    frames = [
        ('panel_eligibility.csv', audit),
        ('verified_counts.csv', cad),
        ('verified_attempts.csv', attempts),
        ('priority_panel.csv', audit[audit.benchmark.isin(PRIORITY)]),
        (
            'priority_endpoints.csv',
            audit[
                audit.benchmark.isin(PRIORITY)
                & audit.processed_score.isin([0, 1])
            ],
        ),
        ('eee_count_evidence.csv', eee_evidence),
    ]
    if predictions is not None:
        frames.append(('matched_predictions.csv', predictions))
    for name, frame in frames:
        frame.to_csv(output / name, index=False)
    by_benchmark = []
    for name, f in audit.groupby('benchmark'):
        by_benchmark.append(
            {
                'benchmark': name,
                'panel_rows': len(f),
                'unique_value_rows': int(f.reported_score_scaled.notna().sum()),
                'raw_value_ambiguous_rows': int(
                    f.reported_score_scaled.isna().sum()
                ),
                'processed_zero': int((f.processed_score == 0).sum()),
                'processed_one': int((f.processed_score == 1).sum()),
                'further_beta_clip': int(f.further_beta_clip.sum()),
                'verified_count_rows': int(
                    f.verified_count_in_audited_sources.sum()
                ),
                'exact_version_count_rows': int(f.eligible_exact_version.sum()),
                'eee_pair_rows': int(f.eee_pair_rows.sum()),
                'eee_local_sidecars': int(f.eee_local_sidecars.sum()),
                'eee_same_upstream_local_sidecars': int(
                    f.eee_same_upstream_local_sidecars.sum()
                ),
            }
        )
    pd.DataFrame(by_benchmark).sort_values('benchmark').to_csv(
        output / 'benchmark_coverage.csv', index=False
    )
    endpoint = audit[
        (audit.processed_score == 0) | (audit.processed_score == 1)
    ]
    summary = {
        'scope': 'Audit of pinned November panel, its mapped ZIP score tables, the frozen local crosswalk and cited primary documents. No claim that unaudited sources lack counts.',
        'zip_sha256': ZIP_HASH,
        'dashboard_data_sha256': DASHBOARD_HASH,
        'dashboard_html_sha256': sha(OUT / 'cadeval_dashboard.html'),
        'source_crosswalk_sha256': sha(CROSSWALK),
        'w4_folds_sha256': sha(FOLDS),
        'primary_urls': PRIMARY_SOURCES,
        'panel_rows': len(audit),
        'panel_benchmarks': int(audit.benchmark.nunique()),
        'audited_zip_models': int(audit.model_id.nunique()),
        'verified_cad_count_rows': len(cad),
        'exact_version_eligible_rows': int(cad.eligible_exact_version.sum()),
        'count_coverage_all_panel': float(
            cad.eligible_exact_version.sum() / len(audit)
        ),
        'source_score_unique_value': int(
            audit.reported_score_scaled.notna().sum()
        ),
        'source_score_ambiguous_or_missing': int(
            audit.reported_score_scaled.isna().sum()
        ),
        'processed_boundary_rows': len(endpoint),
        'endpoint_origins_all_boundaries': {
            str(k): int(v)
            for k, v in endpoint.endpoint_origin.value_counts().items()
        },
        'raw_endpoints_within_processed_boundary': {
            str(k): int(v)
            for k, v in endpoint.raw_endpoint.value_counts().items()
        },
        'further_beta_clip_rows': int(audit.further_beta_clip.sum()),
        'priority_endpoint_origins': {
            str(k): {
                str(kk): int(vv)
                for kk, vv in v.endpoint_origin.value_counts().items()
            }
            for k, v in endpoint[endpoint.benchmark.isin(PRIORITY)].groupby(
                'benchmark'
            )
        },
        'priority_eee_pairs': int(pairs.eci_benchmark.isin(PRIORITY).sum()),
        'priority_eee_local_sidecars': int(
            pairs[pairs.eci_benchmark.isin(PRIORITY)].local_sidecar.sum()
        ),
        'all_eee_pair_local_sidecars': int(pairs.local_sidecar.sum()),
        'all_eee_same_upstream_local_sidecars': int(
            (pairs.same_upstream_class & pairs.local_sidecar).sum()
        ),
        'eee_aggregate_count_leads_scanned': len(eee_evidence),
        'eee_aggregate_count_leads_missing_locally': int(
            (~eee_evidence.local_aggregate).sum()
        ),
        'caveats': [
            'Zero source rows in audited set does not prove no run-level record exists elsewhere.',
            'Benchmark item counts, rounded scores and standard errors are not used to reconstruct successes.',
            'EEE crosswalk source-class labels are leads; independent sidecars are not substituted for Epoch runs.',
            'An ECI group can select different versions and settings by benchmark.',
            'A reported raw zero or one is not proof of a genuine endpoint count or exclusion of rounding.',
            'Current source webpages can change and need not match the November run protocol.',
            'OTIS source log URL direct S3 HEAD returned 403 and current logs.epoch.ai returned CAPTCHA/405; private FrontierMath log links were not accessed.',
            'CadEval source exact-version equality and documented primary settings do not establish identical deployment controls across different models.',
        ],
        'synthetic_checks_all_pass': all(tests.values()),
    }
    provenance = {
        'OTIS Mock AIME 2024-2025': {
            'url': PRIMARY_SOURCES['otis'],
            'frozen_source': 'otis_mock_aime_2024_2025.csv',
            'evidence': [
                'Epoch describes 45 problems; the site reports an answer-scorer change in September 2025.',
                'An example Grok 4 run is described as 45 x 8 attempts with API errors; this does not establish every run denominator or its successes.',
                'The frozen score column is Best score (across scorers); the matched aggregate is not a numerator.',
                'Sampled direct public log access returned 403 and the cited log host returned CAPTCHA/405; no logs or successes were recovered.',
            ],
            'rounding': 'Original count/score display precision and final scorer for each selected observation remain unverified.',
        },
        'FrontierMath-Tier-4-2025-07-01-Private': {
            'url': PRIMARY_SOURCES['frontier_v1'],
            'frozen_source': 'frontiermath_tier_4.csv',
            'evidence': [
                'Epoch describes the old Tier 4 set as 50 problems; two were public, but nominal inventory is not a run denominator.',
                'A cited Grok 4 result reports 8 API errors out of 48 and a rounded 2% accuracy, not an explicit success numerator.',
                'Selected log URLs, where supplied, point to private storage.',
            ],
            'rounding': 'The 2% source summary does not verify integer successes; no counts reconstructed.',
        },
        'FrontierMath-Tier-4-v2-Private': {
            'url': PRIMARY_SOURCES['frontier_v2'],
            'frozen_source': 'frontiermath_tier_4_v2.csv',
            'evidence': [
                "Epoch describes the v2 revision as 43 Tier 4 problems of which two are public; that is not proof of any selected run's scored denominator.",
                'Selected log URLs, where supplied, point to private storage.',
            ],
            'rounding': 'No individual count, scored denominator or rounding mechanism established for the selected runs.',
        },
        'Mystery Game Puzzles': {
            'url': PRIMARY_SOURCES['mystery'],
            'frozen_source': 'mystery_game_puzzles.csv',
            'evidence': [
                "Epoch describes 100 puzzle positions and a single best move; this alone does not establish each run's effective denominator.",
                'Frozen chance floor is 0.0922; 14 selected processed zeroes originate below it.',
            ],
            'rounding': 'No selected-run count or rounding mechanism established.',
        },
        'Furniture Assembly': {
            'url': PRIMARY_SOURCES['furniture'],
            'frozen_source': 'furniture_assembly.csv',
            'evidence': [
                'Epoch describes 60 photos from three builds and graded identification and explanation; 60 photos do not establish per-run attempted/scored counts.',
                'Frozen chance floor is 0.30; 10 selected processed zeroes originate below it.',
            ],
            'rounding': 'No selected-run count or rounding mechanism established.',
        },
        'ProofBench': {
            'url': PRIMARY_SOURCES['proofbench'],
            'frozen_source': 'proofbench_external.csv',
            'evidence': [
                'Frozen Epoch notes distinguish v1.0-era and v1.1 regrade values and state they are not comparable.',
                'Vals current v1.1 page describes 100 problems and one run per language-model entrant, but its later published grading revisions need not match each November value.',
                'The local Vals aggregate records report percentage scores without individual success verdicts or exact numerator.',
            ],
            'rounding': 'Published leaderboard percentages are not used to recover count numerators.',
        },
        'CadEval': {
            'urls': [
                PRIMARY_SOURCES['cad_dashboard'],
                PRIMARY_SOURCES['cad_data'],
            ],
            'frozen_source': 'cad_eval_external.csv',
            'evidence': [
                'The pinned primary run 20250422_095709 provides 25 task IDs, two verdicts per task per model, and aggregate success and attempt counts.',
                'All 14 relevant Epoch rows agree with the independently tabulated primary attempt verdicts.',
                'The primary dashboard records the prompt, provider/model names, temperature and geometry thresholds; the Claude 3.7 row specifies extended thinking and budget.',
                'Eight source model names exactly equal the selected ECI versions; six aliases or reasoning-effort assignments are not fully documented.',
            ],
            'rounding': 'Source success counts and 50 scored attempts are directly enumerated; no count inferred from reported proportions.',
        },
        'Terminal Bench': {
            'frozen_source': 'terminalbench_external.csv',
            'adapter_source': 'every_eval_ever/adapters/terminal_bench/adapter.py',
            'adapter_frozen_commit': 'fed02a34e',
            'evidence': [
                'Some same-upstream EEE aggregates state num_samples 435 but do not provide a success numerator.',
                'The source adapter at the cited commit substitutes 87 tasks x 5 trials when the per-row n_trials is missing.',
                'The generic sample field is therefore not established as the effective denominator for a selected run.',
            ],
        },
    }
    documents = [
        ('coverage_summary.json', summary),
        ('source_column_inventory.json', headers),
        ('synthetic_checks.json', tests),
        ('priority_provenance.json', provenance),
    ]
    if pilot_summary is not None:
        documents.append(('matched_pilot_summary.json', pilot_summary))
    for name, content in documents:
        (output / name).write_text(
            json.dumps(content, indent=2, sort_keys=True) + '\n'
        )
    print(
        json.dumps(
            {
                'coverage': summary,
                'pilot': pilot_summary,
                'synthetic_checks': tests,
            },
            indent=2,
        )
    )


if __name__ == '__main__':
    main()
