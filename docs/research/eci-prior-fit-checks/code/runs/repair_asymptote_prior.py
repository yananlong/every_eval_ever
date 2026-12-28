"""Compare asymptote priors on the frozen repair-pilot observation pattern."""

import argparse
import json
import os
import time
from pathlib import Path

os.environ.setdefault('MPLCONFIGDIR', '/tmp/eci_asymptote_matplotlib')

import jax
import jax.numpy as jnp
import matplotlib
import numpy as np
import numpyro as npy
import pandas as pd
import repair_pilot as pilot
from lib import ppc_checks as ppc
from numpyro import handlers
from scipy.special import betainc, expit, ndtr

matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402

ARCHIVE = Path('eci_work/v11/ext/epoch_zip/benchmark_data.zip')
OUTPUT = Path('eci_work/repair_pilot/asymptote_prior')
SEED = 24122026
NEAR = (0.04, 0.45, 0.35)
WIDE = (0.08, 0.70, 0.65)
VARIANTS = (
    '2PL',
    'lower_3PL_near',
    'upper_3PL_near',
    '4PL_near',
    'lower_3PL_wide',
    'upper_3PL_wide',
    '4PL_wide',
    'upper_3PL_F3',
)
LABELS = {
    '2PL': '2PL',
    'lower_3PL_near': 'Lower 3PL\nnear',
    'upper_3PL_near': 'Upper 3PL\nnear',
    '4PL_near': '4PL\nnear',
    'lower_3PL_wide': 'Lower 3PL\nwide',
    'upper_3PL_wide': 'Upper 3PL\nwide',
    '4PL_wide': '4PL\nwide',
    'upper_3PL_F3': 'Upper 3PL\nF3',
}


def summarize(values):
    values = np.asarray(values, dtype=float)
    values = values[np.isfinite(values)]
    if not len(values):
        return None
    p = np.quantile(values, [0.025, 0.05, 0.5, 0.95, 0.975])
    return {
        'mean': float(values.mean()),
        'median': float(p[2]),
        'central_90': [float(p[1]), float(p[3])],
        'central_95': [float(p[0]), float(p[4])],
        'n_finite': int(len(values)),
    }


def logit(p):
    return np.log(p / (1 - p))


def asymptote_draws(rng, draws, benchmarks, prior):
    """Draw pooled benchmark departures, bounded above by one half."""
    center, population_sd, heterogeneity_sd = prior
    z_population = rng.normal(size=(draws, 1))
    z_scale = np.abs(rng.normal(size=(draws, 1)))
    z_benchmark = rng.normal(size=(draws, benchmarks))
    location = logit(center / 0.5) + population_sd * z_population
    result = 0.5 * expit(location + heterogeneity_sd * z_scale * z_benchmark)
    return result, (z_population, z_scale, z_benchmark)


def paired_wider(noise, prior):
    center, population_sd, heterogeneity_sd = prior
    z_population, z_scale, z_benchmark = noise
    location = logit(center / 0.5) + population_sd * z_population
    return 0.5 * expit(location + heterogeneity_sd * z_scale * z_benchmark)


def prior_specification(rng):
    """Describe prior implications without loading the panel or its scores."""
    n = 1_000_000
    specifications = {}
    for name, settings in [('near', NEAR), ('wide', WIDE)]:
        lower, _ = asymptote_draws(rng, n, 1, settings)
        gap, _ = asymptote_draws(rng, n, 1, settings)
        specifications[name] = {
            'conditional_median_departure': settings[0],
            'population_location': float(logit(settings[0] / 0.5)),
            'population_location_sd': settings[1],
            'half_normal_heterogeneity_scale': settings[2],
            'marginal_lower_c': summarize(lower),
            'marginal_upper_gap_one_minus_d': summarize(gap),
            'marginal_upper_d': summarize(1 - gap),
            'marginal_4PL_span_d_minus_c': summarize(1 - lower - gap),
        }
    reference_gap = -np.expm1(np.log1p(-rng.random(n)) / 9)
    specifications['F3_reference'] = {
        'gap_prior': 'independent Beta(1, 9) per benchmark',
        'marginal_upper_gap_one_minus_d': summarize(reference_gap),
        'marginal_upper_d': summarize(1 - reference_gap),
    }
    return {
        'status': 'fixed before reading the panel or comparing with outcomes',
        'form': 'c or (1-d) = 0.5 * logistic(mu + tau*z_b)',
        'hierarchy': 'mu ~ Normal(logit(center/0.5), population_location_sd); '
        'tau ~ HalfNormal(half_normal_heterogeneity_scale); z_b ~ Normal(0,1)',
        'independence': 'separate independent populations for lower and upper '
        'departures; each population shares mu and tau across benchmarks',
        'rationale': 'Near prior shrinks toward a small departure on the processed '
        'scale; the wider sensitivity allows larger heterogeneous departures. '
        'The half-range bounds guarantee c < d even for 4PL. Parameters are '
        'choices for an exploratory sensitivity, not estimates or protocol limits.',
        'endpoint_interpretation': 'Expected-score asymptotes on the processed '
        'chance-normalized and clipped ECI scale. They are not raw guessing '
        'probabilities or hard limits on observed Beta draws.',
        'quantile_simulation_draws': n,
        'settings': specifications,
    }


def make_variants(rng, draws, benchmarks):
    low_near, low_noise = asymptote_draws(rng, draws, benchmarks, NEAR)
    gap_near, gap_noise = asymptote_draws(rng, draws, benchmarks, NEAR)
    low_wide = paired_wider(low_noise, WIDE)
    gap_wide = paired_wider(gap_noise, WIDE)
    # This inverse CDF uses benchmark-independent normals and is Beta(1, 9).
    uniform = ndtr(gap_noise[2])
    gap_f3 = -np.expm1(np.log1p(-uniform) / 9)
    zero = np.zeros_like(low_near)
    return {
        '2PL': (zero, zero),
        'lower_3PL_near': (low_near, zero),
        'upper_3PL_near': (zero, gap_near),
        '4PL_near': (low_near, gap_near),
        'lower_3PL_wide': (low_wide, zero),
        'upper_3PL_wide': (zero, gap_wide),
        '4PL_wide': (low_wide, gap_wide),
        'upper_3PL_F3': (zero, gap_f3),
    }


def pilot_sampler(eligibility, indices, rows):
    """Seed and vectorize the actual unconditioned domain model."""
    def capture():
        mean, precision = pilot.model('domain', eligibility, indices, rows)
        npy.deterministic('prior_mean', mean)
        npy.deterministic('prior_precision', precision)

    names = (
        'general', 'domain_sd', 'domain', 'intercept', 'log_slope',
        'dev_sd', 'dev', 'log_precision', 'prior_mean', 'prior_precision',
    )

    def sample(key):
        trace = handlers.trace(handlers.seed(capture, key)).get_trace()
        return {name: trace[name]['value'] for name in names}

    return jax.jit(jax.vmap(sample))


def benchmark_counts(indicator, eligibility):
    return np.stack(
        [indicator[:, rows].sum(axis=1) for rows in eligibility.rows_of_bench],
        axis=1,
    )


def response_figures(out, curves):
    x = np.linspace(-4, 4, 161)
    panels = [
        ('2PL', '2PL', None, None),
        ('lower_3PL_near', 'Lower 3PL', 'lower_3PL_wide', None),
        ('upper_3PL_near', 'Upper 3PL', 'upper_3PL_wide', 'upper_3PL_F3'),
        ('4PL_near', '4PL', '4PL_wide', None),
    ]
    fig, axes = plt.subplots(2, 4, figsize=(16, 7.5), sharex=True)
    x0 = x[None, :]

    def plot_quantiles(ax, values, color, label, band=False, style='-'):
        q = np.quantile(values, [0.05, 0.5, 0.95], axis=0)
        if band:
            ax.fill_between(x, q[0], q[2], color=color, alpha=0.15, linewidth=0)
        ax.plot(x, q[1], color=color, label=label, linestyle=style, linewidth=1.9)

    for column, (name, title, sensitivity, reference) in enumerate(panels):
        for ax in axes[:, column]:
            ax.axvspan(-1.95996398454, 1.95996398454, color='#e8eef5', zorder=0)
            ax.grid(alpha=0.2)
            ax.set_xlim(-4, 4)
        axes[0, column].set_title(title, fontweight='bold')
        for candidate, color, style, band in (
            ('2PL', '#333333', ':', False),
            (name, '#2368a0', '-', True),
            (sensitivity, '#bd6026', '--', False),
            (reference, '#548238', '-.', False),
        ):
            if candidate is None or (candidate == '2PL' and name == '2PL' and not band):
                continue
            intercept, slope, c, gap = curves[candidate]
            prob = expit(intercept[:, None] + slope[:, None] * x0)
            span = (1 - c - gap)[:, None]
            mu = c[:, None] + span * prob
            deriv = span * slope[:, None] * prob * (1 - prob)
            label = {'2PL': '2PL median', name: 'near median + 90%',
                     sensitivity: 'wide median', reference: 'F3 median'}.get(candidate)
            if name == '2PL' and candidate == '2PL':
                label = '2PL median + 90%'
            plot_quantiles(axes[0, column], mu, color, label, band, style)
            plot_quantiles(axes[1, column], deriv, color, label, band, style)
        axes[0, column].set_ylim(-0.02, 1.02)
        axes[1, column].set_ylim(bottom=0)
        axes[1, column].set_xlabel('general ability (prior N(0,1))')
        axes[0, column].legend(loc='upper left', fontsize=8, framealpha=0.88)
    axes[0, 0].set_ylabel('Expected processed score')
    axes[1, 0].set_ylabel('Derivative per ability unit')
    fig.suptitle(
        'Prior response curves and derivatives across benchmark draws',
        fontsize=15, fontweight='bold',
    )
    fig.text(
        0.5, 0.012,
        'Lines are pointwise medians; blue band is the central 90% across prior '
        'benchmark draws. Shaded ability range: central 95% of N(0,1).\n'
        'Domain and developer offsets are set to zero; intercepts and slopes '
        'vary by benchmark. Curves are shown before the numerical mean clip.',
        ha='center', fontsize=9,
    )
    fig.tight_layout(rect=(0, 0.07, 1, 0.95))
    fig.savefig(out / 'response_curves.png', dpi=170)
    plt.close(fig)


def endpoint_figure(out, table):
    fig, axes = plt.subplots(1, 3, figsize=(16, 6.0))
    fields = [('lower_count', 59, 'Lower'), ('upper_count', 22, 'Upper'),
              ('total_count', 81, 'Total')]
    colors = ['#555555', '#2368a0', '#2368a0', '#2368a0',
              '#bd6026', '#bd6026', '#bd6026', '#548238']
    for ax, (field, reference, title) in zip(axes, fields):
        samples = [table.loc[table.variant == key, field].to_numpy() for key in VARIANTS]
        boxes = ax.boxplot(
            samples, tick_labels=[LABELS[key] for key in VARIANTS],
            patch_artist=True, showfliers=False, whis=(5, 95), widths=0.65,
            medianprops={'color': 'black', 'linewidth': 1.3},
        )
        for box, color in zip(boxes['boxes'], colors):
            box.set_facecolor(color)
            box.set_alpha(0.55)
        ax.axhline(reference, color='#a02427', linestyle='--', linewidth=1.7)
        ax.text(0.99, reference, f' observed exact: {reference}', color='#a02427',
                ha='right', va='bottom', transform=ax.get_yaxis_transform(), fontsize=9)
        ax.set_title(title, fontweight='bold')
        ax.grid(axis='y', alpha=0.22)
        ax.tick_params(axis='x', labelrotation=38, labelsize=8)
        ax.set_ylabel('Count per prior dataset')
    fig.suptitle('Prior predictive scores at clipping thresholds', fontsize=15, fontweight='bold')
    fig.text(
        0.5, 0.015,
        'Boxes: 25–75%; whiskers: 5–95%. Simulated bounds: score ≤ 0.001 '
        'or ≥ 0.999. Red references count observed scores exactly 0 or 1;\n'
        'those are not the full observed counts at the wider clipping thresholds. '
        'The references were added after prior simulation and do not tune the priors.',
        ha='center', fontsize=9,
    )
    fig.tight_layout(rect=(0, 0.09, 1, 0.94))
    fig.savefig(out / 'endpoint_counts.png', dpi=170)
    plt.close(fig)


def run(args):
    start = time.monotonic()
    if args.draws < 4000:
        raise ValueError('Use at least 4000 prior datasets per variant')
    if args.batch < 1:
        raise ValueError('Batch size must be positive')
    if args.out.exists() and any(args.out.iterdir()):
        raise FileExistsError(f'Output already exists: {args.out}')
    args.out.mkdir(parents=True, exist_ok=True)
    npy.enable_x64()
    if not jax.config.x64_enabled:
        raise RuntimeError('JAX x64 is required')

    streams = np.random.SeedSequence(args.seed).spawn(3 + len(VARIANTS))
    spec = prior_specification(np.random.default_rng(streams[0]))
    (args.out / 'prior_specification.json').write_text(json.dumps(spec, indent=2) + '\n')
    print('Prior specification and marginal quantiles saved before loading panel.', flush=True)

    frame, eligibility, _ = pilot.load_panel(args.archive)
    indices = pilot.index_groups(frame, eligibility)
    if (eligibility.N, eligibility.M, eligibility.K) != (2879, 256, 57):
        raise ValueError('Unexpected frozen panel dimensions')
    rows = np.arange(eligibility.N)
    benchmark = eligibility.bi
    model = eligibility.mi
    sample_prior = pilot_sampler(eligibility, indices, rows)
    asym = make_variants(np.random.default_rng(streams[1]), args.draws, eligibility.K)
    noise_rngs = {key: np.random.default_rng(streams[3 + i])
                  for i, key in enumerate(VARIANTS)}
    jax_keys = jax.random.split(jax.random.key(args.seed), args.draws)
    ability_rng = np.random.default_rng(streams[2])
    field_arrays = {}
    benchmark_low = {}
    benchmark_high = {}
    shape = (args.draws, eligibility.K)
    for name in VARIANTS:
        field_arrays[name] = {}
        benchmark_low[name] = np.empty(shape, dtype=np.int16)
        benchmark_high[name] = np.empty(shape, dtype=np.int16)
    base_curve = {'intercept': np.empty(args.draws), 'slope': np.empty(args.draws)}
    reference_bench = np.arange(args.draws) % eligibility.K
    low_variance = {key: 0.0 for key in VARIANTS}
    high_variance = {key: 0.0 for key in VARIANTS}
    precision_draws = np.empty(shape)
    slope_draws = np.empty(shape)
    ability_sample = np.empty((args.draws, 64))
    checks = {
        'max_control_mean_absolute_difference': 0.0,
        'max_control_precision_relative_difference': 0.0,
        'max_2PL_reduction_absolute_difference': 0.0,
        'max_derivative_finite_difference_absolute_error': 0.0,
        'max_benchmark_asymptote_sharing_error': 0.0,
        'max_domain_sharing_error': 0.0,
        'max_developer_sharing_error': 0.0,
        'min_curve_span': 1.0,
        'min_unclipped_derivative': 1.0,
    }
    print(f'Simulating {args.draws} datasets per variant on {eligibility.N} cells.', flush=True)
    for start_index in range(0, args.draws, args.batch):
        stop = min(start_index + args.batch, args.draws)
        width = stop - start_index
        # Pad the final batch so that JAX compiles a single batch shape.
        keys = jax_keys[start_index:stop]
        if width < args.batch:
            keys = jnp.concatenate((keys, jnp.repeat(keys[-1:], args.batch - width)))
        trace = {key: np.asarray(value)[:width] for key, value in sample_prior(keys).items()}
        slope = np.exp(trace['log_slope'])
        precision = np.exp(trace['log_precision'])
        slope_draws[start_index:stop] = slope
        precision_draws[start_index:stop] = precision
        domain_code, dev_code = indices['domain'], indices['dev']
        domain = np.concatenate((trace['domain'], np.zeros((width, 1))), axis=1)
        dev = np.concatenate((trace['dev'], np.zeros((width, 1))), axis=1)
        domain_effect = domain[:, domain_code] * trace['domain_sd'][:, None]
        dev_effect = dev[:, dev_code] * trace['dev_sd'][:, None]
        x = trace['general'][:, model] + domain_effect
        eta = trace['intercept'][:, benchmark] + slope[:, benchmark] * x + dev_effect
        probability = expit(eta)
        control = trace['prior_mean']
        kappa = trace['prior_precision']
        checks['max_control_mean_absolute_difference'] = max(
            checks['max_control_mean_absolute_difference'],
            float(np.max(np.abs(np.clip(probability, 1e-6, 1 - 1e-6) - control))),
        )
        checks['max_control_precision_relative_difference'] = max(
            checks['max_control_precision_relative_difference'],
            float(np.max(np.abs(precision[:, benchmark] / kappa - 1))),
        )
        for code, effect, label in ((domain_code, domain_effect, 'domain'),
                                    (dev_code, dev_effect, 'developer')):
            _, first, inverse = np.unique(code, return_index=True, return_inverse=True)
            checks[f'max_{label}_sharing_error'] = max(
                checks[f'max_{label}_sharing_error'],
                float(np.max(np.abs(effect - effect[:, first][:, inverse]))),
            )
        selected = reference_bench[start_index:stop]
        base_curve['intercept'][start_index:stop] = trace['intercept'][np.arange(width), selected]
        base_curve['slope'][start_index:stop] = slope[np.arange(width), selected]
        sampled_rows = ability_rng.integers(0, eligibility.N, size=(width, 64))
        ability_sample[start_index:stop] = np.take_along_axis(x, sampled_rows, axis=1)
        endpoints_x = np.array([-1.95996398454, 1.95996398454])
        edge_prob = expit(trace['intercept'][:, :, None]
                          + slope[:, :, None] * endpoints_x)
        near_low = edge_prob[:, :, 0] <= 0.05
        near_high = edge_prob[:, :, 1] >= 0.95
        raw_base_saturation = np.abs(eta) >= np.log((1 - ppc.EPS) / ppc.EPS)
        relative_lower = probability <= 0.05
        relative_upper = probability >= 0.95
        common = {
            'relative_near_lower_share': relative_lower.mean(axis=1),
            'relative_near_upper_share': relative_upper.mean(axis=1),
            'latent_logit_saturation_share': raw_base_saturation.mean(axis=1),
            'support_near_lower_benchmark_share': near_low.mean(axis=1),
            'support_near_upper_benchmark_share': near_high.mean(axis=1),
            'support_near_both_benchmark_share': (near_low & near_high).mean(axis=1),
        }
        for name in VARIANTS:
            c_all, gap_all = asym[name]
            c = c_all[start_index:stop]
            gap = gap_all[start_index:stop]
            span = 1 - c - gap
            checks['min_curve_span'] = min(checks['min_curve_span'], float(span.min()))
            if not np.all((c >= 0) & (gap >= 0) & (span > 0)):
                raise AssertionError('Invalid asymptote ordering')
            c_row, gap_row = c[:, benchmark], gap[:, benchmark]
            raw_mean = c_row + (1 - c_row - gap_row) * probability
            mu = np.clip(raw_mean, 1e-6, 1 - 1e-6)
            if not np.all((mu >= 1e-6) & (mu <= 1 - 1e-6)):
                raise AssertionError('Mean outside its numerical bounds')
            if name == '2PL':
                checks['max_2PL_reduction_absolute_difference'] = max(
                    checks['max_2PL_reduction_absolute_difference'],
                    float(np.max(np.abs(mu - control))),
                )
            for k, benchmark_rows in enumerate(eligibility.rows_of_bench):
                for values in (c_row, gap_row):
                    diff = np.abs(values[:, benchmark_rows] - values[:, benchmark_rows[:1]])
                    checks['max_benchmark_asymptote_sharing_error'] = max(
                        checks['max_benchmark_asymptote_sharing_error'], float(diff.max()),
                    )
            derivative = (1 - c_row - gap_row) * slope[:, benchmark] * probability * (1 - probability)
            checks['min_unclipped_derivative'] = min(
                checks['min_unclipped_derivative'], float(derivative.min()),
            )
            h = 1e-5
            # x enters eta with coefficient slope; domain and developer offsets stay fixed.
            step = slope[:, benchmark] * h
            plus = c_row + (1 - c_row - gap_row) * expit(eta + step)
            minus = c_row + (1 - c_row - gap_row) * expit(eta - step)
            checks['max_derivative_finite_difference_absolute_error'] = max(
                checks['max_derivative_finite_difference_absolute_error'],
                float(np.max(np.abs((plus - minus) / (2 * h) - derivative))),
            )
            alpha = mu * kappa
            beta = (1 - mu) * kappa
            low_mass = betainc(alpha, beta, ppc.EPS)
            high_mass = betainc(beta, alpha, ppc.EPS)
            low_variance[name] += float(np.sum(low_mass * (1 - low_mass)))
            high_variance[name] += float(np.sum(high_mass * (1 - high_mass)))
            observed = np.clip(noise_rngs[name].beta(alpha, beta), ppc.EPS, 1 - ppc.EPS)
            low = observed <= ppc.EPS
            high = observed >= 1 - ppc.EPS
            low_b = benchmark_counts(low, eligibility)
            high_b = benchmark_counts(high, eligibility)
            benchmark_low[name][start_index:stop] = low_b
            benchmark_high[name][start_index:stop] = high_b
            count_low, count_high = low.sum(axis=1), high.sum(axis=1)
            count_total = count_low + count_high
            per_b = low_b + high_b
            top5 = np.sort(per_b, axis=1)[:, -5:].sum(axis=1)
            max_b = per_b.max(axis=1)
            top5_share = np.divide(top5, count_total, out=np.full(width, np.nan), where=count_total > 0)
            max_share = np.divide(max_b, count_total, out=np.full(width, np.nan), where=count_total > 0)
            delta = mu - control
            batch_metrics = {
                **common,
                'lower_count': count_low,
                'upper_count': count_high,
                'total_count': count_total,
                'imbalance_lower_minus_upper': count_low - count_high,
                'midrange_share': ((observed >= 0.1) & (observed <= 0.9)).mean(axis=1),
                'pre_noise_midrange_share': ((mu >= 0.1) & (mu <= 0.9)).mean(axis=1),
                'pre_noise_lower_saturation_share': (mu <= ppc.EPS).mean(axis=1),
                'pre_noise_upper_saturation_share': (mu >= 1 - ppc.EPS).mean(axis=1),
                'pre_noise_saturation_share': ((mu <= ppc.EPS) | (mu >= 1 - ppc.EPS)).mean(axis=1),
                'top5_benchmark_endpoint_share': top5_share,
                'max_benchmark_endpoint_share': max_share,
                'max_benchmark_endpoint_count': max_b,
                'mean_expected_score_shift_vs_2PL': delta.mean(axis=1),
                'mean_absolute_expected_score_shift_vs_2PL': np.abs(delta).mean(axis=1),
                'mean_realized_score': observed.mean(axis=1),
                'mean_curve_span': span.mean(axis=1),
                'mean_max_derivative': (span * slope / 4).mean(axis=1),
                'mean_cell_derivative': derivative.mean(axis=1),
                'analytic_lower_count': low_mass.sum(axis=1),
                'analytic_upper_count': high_mass.sum(axis=1),
            }
            for key, values in batch_metrics.items():
                field_arrays[name].setdefault(key, np.empty(args.draws))[start_index:stop] = values
        if stop == args.draws or stop % (args.batch * 10) == 0:
            print(f'Completed {stop}/{args.draws} datasets per variant', flush=True)

    if checks['max_control_mean_absolute_difference'] > 1e-12:
        raise AssertionError('Reconstruction differs from the actual NumPyro domain mean')
    if checks['max_control_precision_relative_difference'] > 1e-12:
        raise AssertionError('Reconstruction differs from the actual NumPyro precision')
    if checks['max_2PL_reduction_absolute_difference'] > 1e-12:
        raise AssertionError('2PL reduction differs from the actual control')
    if checks['max_derivative_finite_difference_absolute_error'] > 1e-8:
        raise AssertionError('Analytic derivative does not match finite differences')
    if checks['min_unclipped_derivative'] < 0 or checks['min_curve_span'] <= 0:
        raise AssertionError('Monotonicity failed')
    for key in ('max_benchmark_asymptote_sharing_error', 'max_domain_sharing_error',
                'max_developer_sharing_error'):
        if checks[key] != 0:
            raise AssertionError(f'Sharing check failed: {key}')

    records = []
    prior_summary = {}
    curve_summary = {}
    analytic_check = {}
    for name in VARIANTS:
        frame_data = {'variant': np.repeat(name, args.draws),
                      'draw': np.arange(args.draws), **field_arrays[name]}
        records.append(pd.DataFrame(frame_data))
        prior_summary[name] = {key: summarize(value)
                               for key, value in field_arrays[name].items()}
        c, gap = asym[name]
        curve_summary[name] = {
            'lower_c': summarize(c),
            'upper_d': summarize(1 - gap),
            'span': summarize(1 - c - gap),
            'max_derivative_per_benchmark': summarize((1 - c - gap) * slope_draws / 4),
            'max_derivative_ratio_to_2PL': summarize(1 - c - gap),
        }
        analytic_check[name] = {}
        for label, field, variance in (
            ('lower', 'lower_count', low_variance[name]),
            ('upper', 'upper_count', high_variance[name]),
        ):
            simulated = field_arrays[name][field]
            expected = field_arrays[name][f'analytic_{label}_count']
            difference = float(np.mean(simulated - expected))
            standard_error = float(np.sqrt(variance) / args.draws)
            z = difference / standard_error if standard_error else 0.0
            analytic_check[name][label] = {
                'monte_carlo_mean_count': float(simulated.mean()),
                'analytic_mean_count': float(expected.mean()),
                'difference_in_mean_counts': difference,
                'conditional_monte_carlo_standard_error': standard_error,
                'z_score': z,
            }
            if abs(z) > 5:
                raise AssertionError('Monte Carlo and analytic endpoint masses disagree')

    dataset = pd.concat(records, ignore_index=True)
    for name in VARIANTS:
        selected = dataset.variant == name
        observed_mean = dataset.loc[selected, 'mean_realized_score'].to_numpy()
        control_mean = dataset.loc[dataset.variant == '2PL', 'mean_realized_score'].to_numpy()
        dataset.loc[selected, 'mean_realized_score_shift_vs_2PL'] = observed_mean - control_mean
        prior_summary[name]['mean_realized_score_shift_vs_2PL'] = summarize(observed_mean - control_mean)
    dataset.to_csv(args.out / 'dataset_statistics.csv.gz', index=False, compression='gzip')

    bench_records = []
    for name in VARIANTS:
        for b, bench_name in enumerate(eligibility.bench_names):
            low = benchmark_low[name][:, b]
            high = benchmark_high[name][:, b]
            total = low + high
            q = np.quantile(total, [0.025, 0.05, 0.5, 0.95, 0.975])
            bench_records.append({
                'variant': name, 'benchmark': bench_name,
                'observed_cells': len(eligibility.rows_of_bench[b]),
                'mean_lower_endpoints': float(low.mean()),
                'mean_upper_endpoints': float(high.mean()),
                'mean_total_endpoints': float(total.mean()),
                'total_q025': q[0], 'total_q05': q[1], 'total_median': q[2],
                'total_q95': q[3], 'total_q975': q[4],
                'mean_endpoint_share_of_benchmark_cells': float(total.mean() / len(eligibility.rows_of_bench[b])),
            })
    pd.DataFrame(bench_records).to_csv(args.out / 'benchmark_endpoints.csv', index=False)

    curves = {}
    selected = reference_bench
    for name, (c, gap) in asym.items():
        curves[name] = (base_curve['intercept'], base_curve['slope'],
                        c[np.arange(args.draws), selected], gap[np.arange(args.draws), selected])
    response_figures(args.out, curves)
    # Descriptive observed references enter only after all prior simulation.
    endpoint_figure(args.out, dataset)
    summary = {
        'scope': 'Prior predictive only. No conditioning, fitting, recovery or model selection.',
        'dataset_count_per_variant': args.draws,
        'variant_order': VARIANTS,
        'panel': {
            'cells': eligibility.N, 'models': eligibility.M, 'benchmarks': eligibility.K,
            'domain_groups': int(indices['domain'].max()) + 1,
            'developer_benchmark_groups': int(indices['dev'].max()) + 1,
            'missing_domain_rows': int(np.sum(indices['domain'] < 0)),
            'missing_developer_rows': int(np.sum(indices['dev'] < 0)),
            'source': str(args.archive), 'sha256': pilot.digest(args.archive),
            'description': 'The frozen observed cell pattern and group indices; '
            'no observed performance values enter the calculation.',
        },
        'baseline': 'Actual repair_pilot.model domain arm, unconditioned, '
        'seeded and vmapped in JAX x64. Every candidate shares the same '
        'general, domain, developer, intercept, slope and precision draws.',
        'likelihood': 'Beta(mu * precision, (1-mu) * precision); mean is clipped '
        'to [1e-6,1-1e-6] exactly as in the repair pilot; each simulated score '
        'is clipped to [0.001,0.999]. Noise draws use independent streams '
        'across candidates, conditional on paired latent draws.',
        'saturation_definitions': {
            'absolute': 'pre-noise mean <= 0.001 or >= 0.999',
            'relative': 'pre-noise curve reaches within 5% of its own span '
            'from either asymptote, equivalent to logistic(eta) <= 0.05 or >= 0.95',
            'logit': 'absolute latent logit >= log(0.999/0.001)',
            'ability_support': 'benchmark curves at general ability -1.96 or '
            '+1.96, with domain and developer effects set to zero; reports '
            'fraction of benchmarks reaching within 5% of either asymptote.',
        },
        'asymptote_and_derivative_distributions': curve_summary,
        'benchmark_slope_prior': summarize(slope_draws),
        'benchmark_precision_prior': summarize(precision_draws),
        'sampled_cell_ability_general_plus_domain': summarize(ability_sample),
        'metrics_across_datasets': prior_summary,
        'analytic_beta_vs_monte_carlo': analytic_check,
        'checks': checks,
        'observed_exact_endpoint_overlay': {
            'zero': 59, 'one': 22, 'total': 81,
            'source': 'experiment-plan.md section The data the model is fitted to',
            'caution': 'Exact 0 and 1 counts are not the full observed counts '
            'at the 0.001 and 0.999 clipping thresholds; descriptive only.',
        },
        'limitations': [
            'The selected observation pattern is treated as fixed; model and benchmark selection are not generated.',
            'Hierarchical asymptotes are regularizing assumptions, not demonstrated properties or protocol ceilings.',
            'Prior predictive checks alone cannot identify asymptotes separately from slopes, intercepts and precision.',
            'Recovery, refit-based checks and held-out raw or processed score evaluation require separate experiments.',
            'Observed exact boundary counts and prior simulated clip-bound counts have different event definitions.',
            'Uncertainty from independent Beta observation draws is not paired across candidates.',
        ],
        'reproducibility': {
            'seed': args.seed, 'batch_size': args.batch, 'jax': jax.__version__,
            'numpyro': npy.__version__, 'numpy': np.__version__,
            'script_sha256': pilot.digest(__file__),
            'taxonomy_sha256': pilot.digest(pilot.TAX),
            'folds_sha256': pilot.digest(pilot.W4 / 'folds.csv'),
            'elapsed_seconds': time.monotonic() - start,
        },
    }
    (args.out / 'summary.json').write_text(json.dumps(summary, indent=2, allow_nan=False) + '\n')
    print('Done. Summary:', args.out / 'summary.json', flush=True)
    print('Checks:', json.dumps(checks), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive', type=Path, default=ARCHIVE)
    parser.add_argument('--out', type=Path, default=OUTPUT)
    parser.add_argument('--draws', type=int, default=4000)
    parser.add_argument('--batch', type=int, default=64)
    parser.add_argument('--seed', type=int, default=SEED)
    run(parser.parse_args())


if __name__ == '__main__':
    main()
