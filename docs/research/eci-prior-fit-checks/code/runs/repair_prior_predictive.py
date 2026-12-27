"""Prior predictive checks for the ECI repair pilot and endpoint sensitivity."""

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import jax
import jax.random as jr
import numpy as np
import numpyro as npy
import pandas as pd
from numpyro import handlers
from repair_pilot import (
    ARMS,
    GROUPS,
    TAX,
    digest,
    index_groups,
    load_panel,
    model,
)
from scipy.special import betainc, logsumexp

EPS = 1e-3
MID_LO = 0.1
MID_HI = 0.9
SATURATION_LOGIT = 6.9
DEFAULT_DRAWS = 4000
DEFAULT_BATCH = 32
ARM_SEEDS = {
    'scalar': 2026122401,
    'domain': 2026122402,
    'testlet': 2026122403,
    'curved': 2026122404,
    'combined': 2026122405,
}
ADJUSTMENT_PRIORS = {
    'illustrative': {'global_mean_sd': 0.35, 'benchmark_sd_scale': 0.5},
    'wide': {'global_mean_sd': 0.70, 'benchmark_sd_scale': 1.0},
}


def metric_summary(values):
    """Return central summaries for a one-dimensional simulated quantity."""
    values = np.asarray(values, dtype=np.float64)
    return {
        'mean': float(values.mean()),
        'median': float(np.quantile(values, 0.5)),
        'central_90': [float(x) for x in np.quantile(values, [0.05, 0.95])],
        'central_95': [float(x) for x in np.quantile(values, [0.025, 0.975])],
    }


def batch_keys(seed, batch_index, batch_size):
    """Create stable independent model-draw keys for one fixed-size batch."""
    root = jr.fold_in(jr.key(seed), batch_index)
    return jr.split(root, batch_size)


def prior_batcher(arm, eligibility, indices, rows, batch_size):
    """Build compiled NumPyro prior and Beta samplers for one repair arm."""

    def one_prior(key):
        return handlers.seed(model, rng_seed=key)(
            arm, eligibility, indices, rows, observations=None
        )

    prior = jax.jit(jax.vmap(one_prior))

    def one_beta(key, mean, concentration):
        alpha = mean * concentration
        beta = (1.0 - mean) * concentration
        return jr.beta(key, alpha, beta)

    beta_draw = jax.jit(jax.vmap(one_beta))

    def draw(seed, batch_index):
        keys = batch_keys(seed, batch_index, batch_size)
        mean, concentration = prior(keys)
        score_keys = jax.vmap(lambda key: jr.fold_in(key, 1))(keys)
        scores = beta_draw(score_keys, mean, concentration)
        return keys, mean, concentration, scores

    return draw


def exact_tail_masses(mean, concentration):
    """Return Beta tail masses and the conditional interior mean at the clip."""
    alpha = mean * concentration
    beta = (1.0 - mean) * concentration
    q0 = betainc(alpha, beta, EPS)
    q1 = betainc(beta, alpha, EPS)
    tail_sum = q0 + q1
    if np.any(tail_sum > 1.0 + 1e-10):
        raise ValueError('Beta tail probabilities exceed one')
    # Roundoff can put the sum a few ulps above one for a nearly U-shaped Beta.
    over = tail_sum > 1.0
    if np.any(over):
        q0 = q0.copy()
        q1 = q1.copy()
        q0[over] /= tail_sum[over]
        q1[over] /= tail_sum[over]
        tail_sum[over] = 1.0
    qi = np.maximum(1.0 - tail_sum, 0.0)

    # The truncated first moment uses the Beta(a + 1, b) law and symmetry for
    # its upper tail, avoiding subtraction of two CDFs close to one.
    q0_first = betainc(alpha + 1.0, beta, EPS)
    q1_first = betainc(beta, alpha + 1.0, EPS)
    interior_first = mean * np.maximum(1.0 - q0_first - q1_first, 0.0)
    interior_mean = np.divide(
        interior_first,
        qi,
        out=np.zeros_like(interior_first),
        where=qi > 1e-300,
    )
    return q0, qi, q1, interior_mean


def reweighted_masses(q0, qi, q1, delta0, delta1):
    """Reweight only the two endpoint masses and normalize in log space."""
    with np.errstate(divide='ignore'):
        log_weights = np.stack(
            (np.log(q0) + delta0, np.log(qi), np.log(q1) + delta1), axis=-1
        )
    normalizer = logsumexp(log_weights, axis=-1, keepdims=True)
    weights = np.exp(log_weights - normalizer)
    if not np.isfinite(weights).all():
        raise ValueError('Endpoint adjustment produced nonfinite probabilities')
    return weights[..., 0], weights[..., 1], weights[..., 2]


def endpoint_delta_draws(rng, batch_size, n_benchmarks, mean_sd, sd_scale):
    """Draw independent zero and one log-odds shifts by benchmark."""
    shifts = []
    for _ in range(2):
        global_mean = rng.normal(0.0, mean_sd, size=batch_size)
        benchmark_sd = np.abs(rng.normal(0.0, sd_scale, size=batch_size))
        deviations = rng.normal(size=(batch_size, n_benchmarks))
        shifts.append(global_mean[:, None] + benchmark_sd[:, None] * deviations)
    return shifts


def benchmark_counts(mask, benchmark_index, n_benchmarks):
    """Count true row indicators by benchmark for each simulated dataset."""
    return np.stack(
        [
            np.bincount(benchmark_index, weights=row, minlength=n_benchmarks)
            for row in mask
        ]
    ).astype(np.int32)


def concentration_metrics(counts):
    """Return benchmark endpoint coverage, maxima, and concentration by dataset."""
    total = counts.sum(axis=1)
    shares = np.divide(
        counts,
        total[:, None],
        out=np.zeros_like(counts, dtype=np.float64),
        where=total[:, None] > 0,
    )
    hhi = np.square(shares).sum(axis=1)
    return {
        'n_benchmarks_with_endpoint': (counts > 0).sum(axis=1),
        'largest_benchmark_count': counts.max(axis=1),
        'largest_benchmark_share': shares.max(axis=1),
        'benchmark_hhi': hhi,
    }


def benchmark_table(counts, bench_names):
    """Summarize endpoint counts and concentration for each benchmark."""
    total = counts.sum(axis=1)
    rows = []
    for index, name in enumerate(bench_names):
        values = counts[:, index]
        shares = np.divide(
            values,
            total,
            out=np.zeros_like(values, dtype=np.float64),
            where=total > 0,
        )
        rows.append(
            {
                'benchmark': name,
                'mean_count': float(values.mean()),
                'median_count': float(np.quantile(values, 0.5)),
                'central_90_count': [
                    float(x) for x in np.quantile(values, [0.05, 0.95])
                ],
                'probability_any': float((values > 0).mean()),
                'mean_share_of_endpoint_total': float(shares.mean()),
            }
        )
    return sorted(rows, key=lambda row: row['mean_count'], reverse=True)


def summarize_baseline(metrics, zero_by_bench, one_by_bench, bench_names):
    """Summarize one arm's simulated score and endpoint-count distributions."""
    output = {
        name: metric_summary(values) for name, values in metrics.items()
    }
    output['benchmark_concentration'] = {
        'zero': {
            name: metric_summary(value)
            for name, value in concentration_metrics(zero_by_bench).items()
        },
        'one': {
            name: metric_summary(value)
            for name, value in concentration_metrics(one_by_bench).items()
        },
        'top_zero_benchmarks_by_mean_count': benchmark_table(
            zero_by_bench, bench_names
        )[:10],
        'top_one_benchmarks_by_mean_count': benchmark_table(
            one_by_bench, bench_names
        )[:10],
    }
    output['benchmark_level'] = {
        'zero': benchmark_table(zero_by_bench, bench_names),
        'one': benchmark_table(one_by_bench, bench_names),
    }
    return output


def summarize_sensitivity(arrays, domain_info):
    """Summarize paired expected endpoint and reported-score changes."""
    names = (
        'baseline_expected_zero_count',
        'adjusted_expected_zero_count',
        'delta_expected_zero_count',
        'baseline_expected_one_count',
        'adjusted_expected_one_count',
        'delta_expected_one_count',
        'baseline_coupled_zero_count',
        'adjusted_coupled_zero_count',
        'paired_zero_count_change',
        'baseline_coupled_one_count',
        'adjusted_coupled_one_count',
        'paired_one_count_change',
        'baseline_row_weighted_score_mean',
        'adjusted_row_weighted_score_mean',
        'delta_row_weighted_score_mean',
        'baseline_benchmark_balanced_score_mean',
        'adjusted_benchmark_balanced_score_mean',
        'delta_benchmark_balanced_score_mean',
        'delta_max_abs_cell_expected_score',
    )
    out = {name: metric_summary(arrays[name]) for name in names}
    out['zero_delta_equivalence_max_abs_score_difference'] = float(
        np.max(arrays['zero_delta_equivalence_error'])
    )
    out['zero_delta_equivalence_max_endpoint_mass_difference'] = float(
        np.max(arrays['zero_delta_mass_error'])
    )
    out['zero_delta_equivalence_max_probability_sum_error'] = float(
        np.max(arrays['zero_delta_probability_sum_error'])
    )
    out['domains'] = []
    for i, domain in enumerate(domain_info):
        record = {
            'domain': domain['name'],
            'n_cells': domain['n_cells'],
            'n_benchmarks': domain['n_benchmarks'],
        }
        for name in ('row_weighted_score_shift', 'benchmark_balanced_score_shift'):
            record[name] = metric_summary(arrays[f'{name}_{i}'])
        out['domains'].append(record)
    return out


def save_arm_arrays(path, metrics, zero_by_bench, one_by_bench, sensitivity):
    """Write per-dataset and per-benchmark summaries as compressed arrays."""
    payload = dict(metrics)
    payload['benchmark_zero_counts'] = zero_by_bench
    payload['benchmark_one_counts'] = one_by_bench
    for name, values in sensitivity.items():
        payload[f'sensitivity_{name}'] = values
    np.savez_compressed(path, **payload)


def observed_overlay(frame, eligibility):
    """Describe endpoints in the processed aggregate fit input."""
    scores = frame.performance.to_numpy(dtype=np.float64)
    exact_zero = scores == 0.0
    exact_one = scores == 1.0
    threshold_zero = scores <= EPS
    threshold_one = scores >= 1.0 - EPS
    by_benchmark = []
    for index, name in enumerate(eligibility.bench_names):
        rows = eligibility.rows_of_bench[index]
        by_benchmark.append(
            {
                'benchmark': name,
                'n_cells': int(len(rows)),
                'exact_zero_count': int(exact_zero[rows].sum()),
                'exact_one_count': int(exact_one[rows].sum()),
                'threshold_zero_count': int(threshold_zero[rows].sum()),
                'threshold_one_count': int(threshold_one[rows].sum()),
            }
        )
    by_benchmark.sort(
        key=lambda row: row['threshold_zero_count'] + row['threshold_one_count'],
        reverse=True,
    )
    return {
        'source': 'processed_data_for_eci.csv in the frozen November ZIP',
        'rows': int(len(scores)),
        'exact_zero_count': int(exact_zero.sum()),
        'exact_one_count': int(exact_one.sum()),
        'threshold_zero_count_at_or_below_0_001': int(threshold_zero.sum()),
        'threshold_one_count_at_or_above_0_999': int(threshold_one.sum()),
        'mid_range_count_0_1_to_0_9_inclusive': int(
            ((scores >= MID_LO) & (scores <= MID_HI)).sum()
        ),
        'note': (
            'Endpoint counts refer to processed aggregate model-benchmark scores; '
            'they are not raw per-item Bernoulli outcomes.'
        ),
        'benchmark_counts': by_benchmark,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        '--archive',
        type=Path,
        default=Path('eci_work/v11/ext/epoch_zip/benchmark_data.zip'),
    )
    parser.add_argument(
        '--out', type=Path, default=Path('eci_work/repair_pilot/prior')
    )
    parser.add_argument('--draws', type=int, default=DEFAULT_DRAWS)
    parser.add_argument('--batch-size', type=int, default=DEFAULT_BATCH)
    args = parser.parse_args()
    if args.draws < DEFAULT_DRAWS:
        parser.error(f'--draws must be at least {DEFAULT_DRAWS}')
    if args.batch_size < 1:
        parser.error('--batch-size must be positive')

    npy.enable_x64()
    frame, eligibility, _ = load_panel(args.archive)
    indices = index_groups(frame, eligibility)
    rows = np.arange(len(frame), dtype=np.int32)
    if len(rows) != 2879 or eligibility.K != 57:
        raise ValueError('The frozen panel must have 2,879 cells and 57 benchmarks')

    args.out.mkdir(parents=True, exist_ok=True)
    summary_path = args.out / 'prior_predictive.json'
    if summary_path.exists():
        raise FileExistsError(f'Refusing to overwrite {summary_path}')

    row_keys = list(zip(frame.model_id.astype(str), frame.benchmark_id.astype(str)))
    mapping_payload = {
        'row_keys': row_keys,
        'model_index': eligibility.mi.tolist(),
        'benchmark_index': eligibility.bi.tolist(),
        'groups': {name: np.asarray(value).tolist() for name, value in indices.items()},
    }
    mapping_hash = hashlib.sha256(
        json.dumps(mapping_payload, separators=(',', ':')).encode()
    ).hexdigest()
    taxonomy = pd.read_csv(TAX).set_index('benchmark').primary_domain
    row_domains = frame.benchmark.map(taxonomy).astype(str).to_numpy()
    domain_names = sorted(set(row_domains))
    domain_info = []
    domain_rows = {}
    for name in domain_names:
        mask = row_domains == name
        domain_rows[name] = np.flatnonzero(mask)
        domain_info.append(
            {
                'name': name,
                'n_cells': int(mask.sum()),
                'n_benchmarks': int(frame.loc[mask, 'benchmark'].nunique()),
            }
        )
    bench_rows = [np.flatnonzero(eligibility.bi == i) for i in range(eligibility.K)]
    bench_to_domain = {
        i: str(taxonomy.loc[name])
        for i, name in enumerate(eligibility.bench_names)
    }
    domain_benchmarks = {
        name: [i for i in range(eligibility.K) if bench_to_domain[i] == name]
        for name in domain_names
    }

    summary = {
        'protocol': {
            'archive_sha256': digest(args.archive),
            'archive_path': str(args.archive),
            'row_mapping_sha256': mapping_hash,
            'n_datasets_per_arm': args.draws,
            'n_cells': len(rows),
            'n_models': eligibility.M,
            'n_benchmarks': eligibility.K,
            'dtype': 'float64 (JAX x64 enabled)',
            'arm_seeds': ARM_SEEDS,
            'model': 'repair_pilot.model with observations=None, then Beta draws',
            'groups': [list(group) for group in GROUPS]
            + [
                [
                    name
                    for name in eligibility.bench_names
                    if name.startswith('FrontierMath')
                ]
            ],
            'index_group_sizes': {
                name: int(np.asarray(value).max() + 1)
                for name, value in indices.items()
            },
            'curve': {'segments': 4, 'knots': [-1.0, 0.0, 1.0]},
            'endpoint_adjustment': {
                'q0': 'Beta CDF(0.001)',
                'q1': 'Beta survival(0.999), evaluated by symmetry as betainc(b,a,0.001)',
                'q_interior': '1 - q0 - q1',
                'adjustment': 'normalize (q0*exp(delta0_b), qI, q1*exp(delta1_b))',
                'interior': 'same conditional Beta truncated to (0.001, 0.999)',
                'reported_score_expectation': (
                    'endpoint categories are clipped to 0.001 and 0.999, '
                    'matching the fitted score input'
                ),
                'priors': ADJUSTMENT_PRIORS,
            },
        },
        'arms': {},
    }

    start_time = time.monotonic()
    sample_cells = np.linspace(0, len(rows) - 1, 128, dtype=np.int32)
    verify = {
        arm: {'zero_observed': 0, 'zero_expected': 0.0, 'zero_variance': 0.0,
              'one_observed': 0, 'one_expected': 0.0, 'one_variance': 0.0, 'n': 0}
        for arm in ARMS
    }

    for arm in ARMS:
        seed = ARM_SEEDS[arm]
        draw = prior_batcher(
            arm, eligibility, indices, rows, args.batch_size
        )
        reproducibility_first = draw(seed, 0)
        reproducibility_second = draw(seed, 0)
        reproducibility_passed = np.array_equal(
            np.asarray(jr.key_data(reproducibility_first[0])),
            np.asarray(jr.key_data(reproducibility_second[0])),
        ) and all(
            np.array_equal(np.asarray(left), np.asarray(right))
            for left, right in zip(
                reproducibility_first[1:], reproducibility_second[1:]
            )
        )
        if not reproducibility_passed:
            raise ValueError(f'Prior simulation is not reproducible for {arm}')
        metric_lists = {
            'zero_count': [],
            'one_count': [],
            'total_endpoint_count': [],
            'signed_zero_minus_one_imbalance': [],
            'mid_range_count': [],
            'mid_range_share': [],
            'pre_noise_mu_mid_count': [],
            'pre_noise_mu_mid_share': [],
            'pre_noise_saturated_count': [],
            'pre_noise_saturated_share': [],
        }
        zero_by_bench_batches = []
        one_by_bench_batches = []
        sensitivity_batches = {
            scale: {
                key: []
                for key in (
                    'baseline_expected_zero_count',
                    'adjusted_expected_zero_count',
                    'delta_expected_zero_count',
                    'baseline_expected_one_count',
                    'adjusted_expected_one_count',
                    'delta_expected_one_count',
                    'baseline_coupled_zero_count',
                    'adjusted_coupled_zero_count',
                    'paired_zero_count_change',
                    'baseline_coupled_one_count',
                    'adjusted_coupled_one_count',
                    'paired_one_count_change',
                    'baseline_row_weighted_score_mean',
                    'adjusted_row_weighted_score_mean',
                    'delta_row_weighted_score_mean',
                    'baseline_benchmark_balanced_score_mean',
                    'adjusted_benchmark_balanced_score_mean',
                    'delta_benchmark_balanced_score_mean',
                    'delta_max_abs_cell_expected_score',
                    'zero_delta_equivalence_error',
                    'zero_delta_mass_error',
                    'zero_delta_probability_sum_error',
                    *[
                        f'{name}_{i}'
                        for i in range(len(domain_info))
                        for name in (
                            'row_weighted_score_shift',
                            'benchmark_balanced_score_shift',
                        )
                    ],
                )
            }
            for scale in ADJUSTMENT_PRIORS
        }
        sensitivity_rngs = {
            scale: np.random.default_rng(seed + 10000 + i)
            for i, scale in enumerate(ADJUSTMENT_PRIORS)
        }
        common_rng = np.random.default_rng(seed + 20000)

        for batch_index, first in enumerate(range(0, args.draws, args.batch_size)):
            batch_n = min(args.batch_size, args.draws - first)
            keys, mean_jax, concentration_jax, scores_jax = draw(seed, batch_index)
            mean = np.asarray(mean_jax[:batch_n], dtype=np.float64)
            concentration = np.asarray(concentration_jax[:batch_n], dtype=np.float64)
            scores = np.asarray(scores_jax[:batch_n], dtype=np.float64)
            eta = np.log(mean) - np.log1p(-mean)
            zero_mask = scores <= EPS
            one_mask = scores >= 1.0 - EPS
            mid_mask = (scores >= MID_LO) & (scores <= MID_HI)
            mu_mid_mask = (mean >= MID_LO) & (mean <= MID_HI)
            saturated_mask = np.abs(eta) > SATURATION_LOGIT
            zero_by_bench = benchmark_counts(
                zero_mask, eligibility.bi, eligibility.K
            )
            one_by_bench = benchmark_counts(
                one_mask, eligibility.bi, eligibility.K
            )
            zero_count = zero_mask.sum(axis=1)
            one_count = one_mask.sum(axis=1)
            mid_count = mid_mask.sum(axis=1)
            mu_mid_count = mu_mid_mask.sum(axis=1)
            saturated_count = saturated_mask.sum(axis=1)
            for key, value in (
                ('zero_count', zero_count),
                ('one_count', one_count),
                ('total_endpoint_count', zero_count + one_count),
                ('signed_zero_minus_one_imbalance', zero_count - one_count),
                ('mid_range_count', mid_count),
                ('mid_range_share', mid_count / len(rows)),
                ('pre_noise_mu_mid_count', mu_mid_count),
                ('pre_noise_mu_mid_share', mu_mid_count / len(rows)),
                ('pre_noise_saturated_count', saturated_count),
                ('pre_noise_saturated_share', saturated_count / len(rows)),
            ):
                metric_lists[key].append(value)
            zero_by_bench_batches.append(zero_by_bench)
            one_by_bench_batches.append(one_by_bench)

            q0, qi, q1, interior_mean = exact_tail_masses(mean, concentration)
            tail_sum_error = np.max(np.abs(q0 + qi + q1 - 1.0))
            if tail_sum_error > 1e-12:
                raise ValueError('Beta endpoint probabilities failed normalization')
            observed_zero = zero_mask[:, sample_cells]
            observed_one = one_mask[:, sample_cells]
            alpha_sample = mean[:, sample_cells] * concentration[:, sample_cells]
            beta_sample = (1.0 - mean[:, sample_cells]) * concentration[:, sample_cells]
            q0_sample = betainc(alpha_sample, beta_sample, EPS)
            q1_sample = betainc(beta_sample, alpha_sample, EPS)
            verify_arm = verify[arm]
            verify_arm['zero_observed'] += int(observed_zero.sum())
            verify_arm['zero_expected'] += float(q0_sample.sum())
            verify_arm['zero_variance'] += float((q0_sample * (1 - q0_sample)).sum())
            verify_arm['one_observed'] += int(observed_one.sum())
            verify_arm['one_expected'] += float(q1_sample.sum())
            verify_arm['one_variance'] += float((q1_sample * (1 - q1_sample)).sum())
            verify_arm['n'] += int(observed_zero.size)

            baseline_reported_mean = (
                EPS * q0 + qi * interior_mean + (1.0 - EPS) * q1
            )
            baseline_row_mean = baseline_reported_mean.mean(axis=1)
            benchmark_means = np.stack(
                [
                    baseline_reported_mean[:, rows_b].mean(axis=1)
                    for rows_b in bench_rows
                ],
                axis=1,
            )
            baseline_benchmark_mean = benchmark_means.mean(axis=1)
            paired_u = common_rng.random((batch_n, len(rows)))
            baseline_coupled_zero = paired_u < q0
            baseline_coupled_one = paired_u >= 1.0 - q1

            for scale, prior_spec in ADJUSTMENT_PRIORS.items():
                delta0, delta1 = endpoint_delta_draws(
                    sensitivity_rngs[scale],
                    batch_n,
                    eligibility.K,
                    prior_spec['global_mean_sd'],
                    prior_spec['benchmark_sd_scale'],
                )
                row_delta0 = delta0[:, eligibility.bi]
                row_delta1 = delta1[:, eligibility.bi]
                p0, pi, p1 = reweighted_masses(
                    q0, qi, q1, row_delta0, row_delta1
                )
                adjusted_mean = (
                    EPS * p0 + pi * interior_mean + (1.0 - EPS) * p1
                )
                expected_zero_base = q0.sum(axis=1)
                expected_one_base = q1.sum(axis=1)
                expected_zero_adjusted = p0.sum(axis=1)
                expected_one_adjusted = p1.sum(axis=1)
                adjusted_coupled_zero = paired_u < p0
                adjusted_coupled_one = paired_u >= 1.0 - p1
                adjusted_row_mean = adjusted_mean.mean(axis=1)
                adjusted_benchmark_means = np.stack(
                    [
                        adjusted_mean[:, rows_b].mean(axis=1)
                        for rows_b in bench_rows
                    ],
                    axis=1,
                )
                adjusted_benchmark_mean = adjusted_benchmark_means.mean(axis=1)
                target = sensitivity_batches[scale]
                values = {
                    'baseline_expected_zero_count': expected_zero_base,
                    'adjusted_expected_zero_count': expected_zero_adjusted,
                    'delta_expected_zero_count': expected_zero_adjusted - expected_zero_base,
                    'baseline_expected_one_count': expected_one_base,
                    'adjusted_expected_one_count': expected_one_adjusted,
                    'delta_expected_one_count': expected_one_adjusted - expected_one_base,
                    'baseline_coupled_zero_count': baseline_coupled_zero.sum(axis=1),
                    'adjusted_coupled_zero_count': adjusted_coupled_zero.sum(axis=1),
                    'paired_zero_count_change': (
                        adjusted_coupled_zero.sum(axis=1)
                        - baseline_coupled_zero.sum(axis=1)
                    ),
                    'baseline_coupled_one_count': baseline_coupled_one.sum(axis=1),
                    'adjusted_coupled_one_count': adjusted_coupled_one.sum(axis=1),
                    'paired_one_count_change': (
                        adjusted_coupled_one.sum(axis=1)
                        - baseline_coupled_one.sum(axis=1)
                    ),
                    'baseline_row_weighted_score_mean': baseline_row_mean,
                    'adjusted_row_weighted_score_mean': adjusted_row_mean,
                    'delta_row_weighted_score_mean': adjusted_row_mean - baseline_row_mean,
                    'baseline_benchmark_balanced_score_mean': baseline_benchmark_mean,
                    'adjusted_benchmark_balanced_score_mean': adjusted_benchmark_mean,
                    'delta_benchmark_balanced_score_mean': (
                        adjusted_benchmark_mean - baseline_benchmark_mean
                    ),
                    'delta_max_abs_cell_expected_score': np.max(
                        np.abs(adjusted_mean - baseline_reported_mean), axis=1
                    ),
                }
                p0_identity, pi_identity, p1_identity = reweighted_masses(
                    q0, qi, q1, np.zeros_like(row_delta0), np.zeros_like(row_delta1)
                )
                identity_mean = (
                    EPS * p0_identity
                    + pi_identity * interior_mean
                    + (1.0 - EPS) * p1_identity
                )
                values['zero_delta_equivalence_error'] = np.max(
                    np.abs(identity_mean - baseline_reported_mean), axis=1
                )
                values['zero_delta_mass_error'] = np.maximum.reduce(
                    (
                        np.max(np.abs(p0_identity - q0), axis=1),
                        np.max(np.abs(pi_identity - qi), axis=1),
                        np.max(np.abs(p1_identity - q1), axis=1),
                    )
                )
                values['zero_delta_probability_sum_error'] = np.max(
                    np.abs(p0_identity + pi_identity + p1_identity - 1.0),
                    axis=1,
                )
                for domain_i, domain in enumerate(domain_info):
                    name = domain['name']
                    rows_domain = domain_rows[name]
                    base_domain_mean = baseline_reported_mean[
                        :, rows_domain
                    ].mean(axis=1)
                    adjusted_domain_mean = adjusted_mean[:, rows_domain].mean(axis=1)
                    values[f'row_weighted_score_shift_{domain_i}'] = (
                        adjusted_domain_mean - base_domain_mean
                    )
                    bench_ids = domain_benchmarks[name]
                    if bench_ids:
                        baseline_dbench = benchmark_means[:, bench_ids].mean(axis=1)
                        adjusted_dbench = adjusted_benchmark_means[:, bench_ids].mean(axis=1)
                        values[f'benchmark_balanced_score_shift_{domain_i}'] = (
                            adjusted_dbench - baseline_dbench
                        )
                    else:
                        values[f'benchmark_balanced_score_shift_{domain_i}'] = np.zeros(
                            batch_n
                        )
                for key, value in values.items():
                    target[key].append(np.asarray(value, dtype=np.float64))

            if (batch_index + 1) % 25 == 0 or first + batch_n == args.draws:
                print(
                    f'{arm}: {first + batch_n}/{args.draws} prior datasets',
                    flush=True,
                )

        metrics = {
            name: np.concatenate(values) for name, values in metric_lists.items()
        }
        zero_by_bench = np.concatenate(zero_by_bench_batches, axis=0)
        one_by_bench = np.concatenate(one_by_bench_batches, axis=0)
        arm_result = {
            'seed': seed,
            'n_datasets': args.draws,
            'reproducibility_check': {
                'same_seed_same_first_batch_exact': reproducibility_passed,
            },
            'baseline': summarize_baseline(
                metrics,
                zero_by_bench,
                one_by_bench,
                eligibility.bench_names,
            ),
            'endpoint_sensitivity': {},
            'beta_tail_simulation_check': {},
        }
        verify_arm = verify[arm]
        zero_se = np.sqrt(verify_arm['zero_variance'])
        one_se = np.sqrt(verify_arm['one_variance'])
        zero_z = (verify_arm['zero_observed'] - verify_arm['zero_expected']) / zero_se
        one_z = (verify_arm['one_observed'] - verify_arm['one_expected']) / one_se
        arm_result['beta_tail_simulation_check'] = {
            'subsample_dataset_cell_pairs': verify_arm['n'],
            'zero_empirical_rate': verify_arm['zero_observed'] / verify_arm['n'],
            'zero_analytical_mean_probability': verify_arm['zero_expected'] / verify_arm['n'],
            'zero_standardized_difference': float(zero_z),
            'one_empirical_rate': verify_arm['one_observed'] / verify_arm['n'],
            'one_analytical_mean_probability': verify_arm['one_expected'] / verify_arm['n'],
            'one_standardized_difference': float(one_z),
            'passed_5_se_check': bool(abs(zero_z) < 5 and abs(one_z) < 5),
        }
        if not arm_result['beta_tail_simulation_check']['passed_5_se_check']:
            raise ValueError(f'Analytical Beta-tail verification failed for {arm}')

        saved_sensitivity = {}
        for scale, lists in sensitivity_batches.items():
            arrays = {name: np.concatenate(values) for name, values in lists.items()}
            arm_result['endpoint_sensitivity'][scale] = summarize_sensitivity(
                arrays, domain_info
            )
            saved_sensitivity.update(
                {f'{scale}_{name}': value for name, value in arrays.items()}
            )
        save_arm_arrays(
            args.out / f'{arm}_prior_draws.npz',
            metrics,
            zero_by_bench,
            one_by_bench,
            saved_sensitivity,
        )
        summary['arms'][arm] = arm_result

    # The observed score table is read only after all prior simulations and
    # sensitivity calculations have finished.
    summary['processed_score_overlay'] = observed_overlay(frame, eligibility)
    summary['runtime_seconds'] = time.monotonic() - start_time
    summary_path.write_text(json.dumps(summary, indent=2, allow_nan=False) + '\n')
    print(
        json.dumps(
            {
                'summary': str(summary_path),
                'runtime_seconds': summary['runtime_seconds'],
                'observed_processed': {
                    key: summary['processed_score_overlay'][key]
                    for key in (
                        'exact_zero_count',
                        'exact_one_count',
                        'threshold_zero_count_at_or_below_0_001',
                        'threshold_one_count_at_or_above_0_999',
                    )
                },
            },
            indent=2,
        ),
        flush=True,
    )


if __name__ == '__main__':
    main()
