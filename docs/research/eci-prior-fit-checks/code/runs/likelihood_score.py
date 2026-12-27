"""Score endpoint likelihoods on the frozen clipped observation measure."""

import argparse
import itertools
import json
import os
import shutil
import time
from pathlib import Path

import numpy as np
import pandas as pd
from lib import ppc_checks as ppc
from repair_pilot import TAX, W4, ZIP_HASH, digest, index_groups, load_panel
from scipy import integrate, special, stats

EPS = ppc.EPS
LEVELS = ('L0', 'L1', 'L2', 'L3')
FOLDS = ('full', '0', '1', '2', '3', '4')
RUNS = Path(__file__).resolve().parent
SCORER_HASH = digest(__file__)
INITIAL_ROOT = Path('eci_work/likelihood_pilot')
RETRY_ROOT = Path('eci_work/likelihood_pilot_retries/metric_v1')


def log_lower_tail(a, b):
    """Evaluate log I_eps(a,b), including tails below float64 range."""
    a, b = np.broadcast_arrays(a, b)
    value = special.betainc(a, b, EPS)
    with np.errstate(divide='ignore'):
        answer = np.log(value)
    under = value == 0
    if not np.any(under):
        return answer
    aa, bb = a[under], b[under]
    if np.any(EPS >= (aa + 1) / (aa + bb + 2)):
        raise ArithmeticError('Lower-tail continued fraction is on wrong side')
    tiny = np.finfo(float).tiny

    def nonzero(x):
        return np.where(x == 0, tiny, x)

    qab = aa + bb
    c = np.ones_like(aa)
    d = 1 / nonzero(1 - qab * EPS / (aa + 1))
    h = d.copy()
    for m in range(1, 513):
        m2 = 2 * m
        v = m * (bb - m) * EPS / ((aa + m2 - 1) * (aa + m2))
        d = 1 / nonzero(1 + v * d)
        c = nonzero(1 + v / c)
        h *= d * c
        v = -(aa + m) * (qab + m) * EPS / ((aa + m2) * (aa + m2 + 1))
        d = 1 / nonzero(1 + v * d)
        c = nonzero(1 + v / c)
        change = d * c
        h *= change
        if np.max(np.abs(change - 1)) < 1e-14:
            break
    else:
        raise ArithmeticError(
            'Incomplete beta continued fraction did not converge'
        )
    if np.any(h <= 0) or not np.isfinite(h).all():
        raise ArithmeticError('Invalid incomplete beta continued fraction')
    answer[under] = (
        aa * np.log(EPS)
        + bb * np.log1p(-EPS)
        - special.betaln(aa, bb)
        + np.log(h)
        - np.log(aa)
    )
    return answer


def log_interior(a, b, logq0, logq1):
    """Evaluate log Beta probability between the two clipping thresholds."""
    q0, q1 = np.exp(logq0), np.exp(logq1)
    remainder = 1 - q0 - q1
    with np.errstate(divide='ignore', invalid='ignore'):
        out = np.log(np.maximum(remainder, 0))
    # Integrate on the logit scale when both tails nearly exhaust the mass.
    # Restrict the quadrature to this rare, numerically ill-conditioned case.
    bad = remainder < 0.01
    if np.any(bad):
        nodes, weights = special.roots_legendre(96)
        bound = np.log1p(-EPS) - np.log(EPS)
        t = bound * nodes
        av, bv = a[bad], b[bad]
        v = av[:, None] * t - (av + bv)[:, None] * np.logaddexp(0, t)
        out[bad] = (
            np.log(bound)
            - special.betaln(av, bv)
            + special.logsumexp(v + np.log(weights), axis=1)
        )
    if not np.isfinite(out).all():
        raise ArithmeticError('Nonfinite interior mass')
    return out


def conditional(mu, kappa, d0, d1, y=None, moments=True):
    """Return endpoint probabilities and clipped-outcome quantities per draw."""
    a, b = mu * kappa, (1 - mu) * kappa
    l0, l1 = log_lower_tail(a, b), log_lower_tail(b, a)
    li = log_interior(a, b, l0, l1)
    lz = special.logsumexp(np.stack((l0 + d0, li, l1 + d1)), axis=0)
    p0, pi, p1 = np.exp(l0 + d0 - lz), np.exp(li - lz), np.exp(l1 + d1 - lz)
    if np.max(np.abs(p0 + pi + p1 - 1)) > 2e-12:
        raise ArithmeticError('Adjusted probabilities failed normalization')
    result = dict(a=a, b=b, l0=l0, l1=l1, li=li, lz=lz, p0=p0, pi=pi, p1=p1)
    if moments:
        t0 = special.betainc(a + 1, b, EPS)
        t1 = special.betainc(b, a + 1, EPS)
        interior1 = mu * np.maximum(1 - t0 - t1, 0)
        t0 = special.betainc(a + 2, b, EPS)
        t1 = special.betainc(b, a + 2, EPS)
        interior2 = (a * (a + 1) / ((a + b) * (a + b + 1))) * np.maximum(
            1 - t0 - t1, 0
        )
        invz = np.exp(-lz)
        result['mean'] = EPS * p0 + invz * interior1 + (1 - EPS) * p1
        result['second'] = EPS**2 * p0 + invz * interior2 + (1 - EPS) ** 2 * p1
    if y is not None:
        density = (
            (a - 1) * np.log(y) + (b - 1) * np.log1p(-y) - special.betaln(a, b)
        )
        result['logp'] = np.where(
            y <= EPS,
            l0 + d0 - lz,
            np.where(y >= 1 - EPS, l1 + d1 - lz, density - lz),
        )
        cdf = special.betainc(a, b, y)
        interior_cdf = p0 + np.exp(-lz) * np.maximum(cdf - np.exp(l0), 0)
        interior_cdf = np.minimum(np.maximum(interior_cdf, p0), 1 - p1)
        result['left'] = np.where(
            y <= EPS, 0, np.where(y >= 1 - EPS, 1 - p1, interior_cdf)
        )
        result['right'] = np.where(
            y <= EPS, p0, np.where(y >= 1 - EPS, 1, interior_cdf)
        )
    return result


def predict(samples, eligibility, indices, rows, level):
    """Reconstruct the domain pilot's mean, concentration and shifts in NumPy."""
    bi = eligibility.bi[rows]
    mi = eligibility.mi[rows]
    domain_index, dev_index = indices['domain'][rows], indices['dev'][rows]

    def indexed_or_zero(name, codes):
        return np.pad(samples[name], ((0, 0), (0, 1)))[:, codes]

    ability = samples['general'][:, mi] + samples['domain_sd'][
        :, None
    ] * indexed_or_zero('domain', domain_index)
    eta = (
        samples['intercept'][:, bi]
        + np.exp(samples['log_slope'][:, bi]) * ability
    )
    eta += samples['dev_sd'][:, None] * indexed_or_zero('dev', dev_index)
    mu = np.clip(special.expit(eta), ppc.MU_EPS, 1 - ppc.MU_EPS)
    kappa = np.exp(samples['log_precision'][:, bi])
    d0 = np.zeros_like(mu)
    d1 = np.zeros_like(mu)
    if level in ('L2', 'L3'):
        d0 += samples['delta0_global'][:, None]
        d1 += samples['delta1_global'][:, None]
    if level == 'L3':
        d0 += samples['delta0_sd'][:, None] * samples['delta0_z'][:, bi]
        d1 += samples['delta1_sd'][:, None] * samples['delta1_z'][:, bi]
    return mu, kappa, d0, d1


def grouping(frame, eligibility, rows):
    """Build observed-support model/domain and benchmark groups."""
    tax = pd.read_csv(TAX).set_index('benchmark').primary_domain
    domain = frame.benchmark.map(tax).astype(str).to_numpy()[rows]
    if len(domain) != len(rows) or np.any(domain == 'nan'):
        raise ValueError('Missing primary-domain assignment')
    valid = (
        ~pd.Series(domain)
        .str.startswith(('Unclassified', 'No specific subject'))
        .to_numpy()
    )
    model = eligibility.mi[rows]
    pairs = sorted(set(zip(model[valid], domain[valid])))
    pair_to_index = {key: i for i, key in enumerate(pairs)}
    pair_code = np.array(
        [pair_to_index.get((m, d), -1) for m, d in zip(model, domain)]
    )
    order = np.flatnonzero(pair_code >= 0)
    order = order[np.argsort(pair_code[order], kind='stable')]
    starts = np.r_[0, np.flatnonzero(np.diff(pair_code[order])) + 1]
    sizes = np.diff(np.r_[starts, len(order)])
    model_order = np.array([m for m, _ in pairs], dtype=int)
    model_starts = np.r_[0, np.flatnonzero(np.diff(model_order)) + 1]
    model_sizes = np.diff(np.r_[model_starts, len(pairs)])
    bench = eligibility.bi[rows]
    bench_ids = np.unique(bench)
    bench_order = np.argsort(bench, kind='stable')
    bench_starts = np.r_[0, np.flatnonzero(np.diff(bench[bench_order])) + 1]
    bench_sizes = np.diff(np.r_[bench_starts, len(rows)])
    return dict(
        domain=domain,
        pairs=pairs,
        order=order,
        starts=starts,
        sizes=sizes,
        model_ids=model_order[model_starts],
        model_starts=model_starts,
        model_sizes=model_sizes,
        bench_ids=bench_ids,
        bench_order=bench_order,
        bench_starts=bench_starts,
        bench_sizes=bench_sizes,
    )


def group_mean(values, order, starts, sizes):
    return np.add.reduceat(values[:, order], starts, axis=1) / sizes


def weighted_quantiles(values, weights, quantiles):
    """Importance-sampling quantiles for a separate predictive width summary."""
    order = np.argsort(values, axis=0)
    v = np.take_along_axis(values, order, axis=0)
    w = np.take_along_axis(weights, order, axis=0)
    cum = np.cumsum(w, axis=0)
    target = cum[-1] * np.asarray(quantiles)[:, None]
    indices = np.stack([(cum >= t).argmax(axis=0) for t in target])
    return np.take_along_axis(v, indices, axis=0)


def read_samples(
    fit_root, arm, fold, ntrain, frame, eligibility, allow_legacy=False
):
    directory = fit_root / arm / fold
    meta = json.loads((directory / 'run.json').read_text())
    if (str(meta['fold']), meta['training_rows']) != (fold, ntrain):
        raise ValueError(f'Training split mismatch: {directory}')
    expected_arm = 'domain' if allow_legacy else arm
    if meta['arm'] != expected_arm:
        raise ValueError(f'Arm mismatch: {directory}')
    expected_hashes = {
        ZIP_HASH,
        digest(TAX),
        digest(W4 / 'folds.csv'),
        digest(RUNS / 'repair_pilot.py'),
    }
    if not allow_legacy:
        expected_hashes.add(digest(RUNS / 'likelihood_fit.py'))
        if arm != 'L0':
            expected_hashes.add(digest(RUNS / 'likelihood_kernel.py'))
        if arm == 'L1':
            expected_hashes.add(digest(RUNS / 'likelihood_fit_l1.py'))
    if not expected_hashes.issubset(set(meta['hashes'].values())):
        raise ValueError(f'Panel provenance mismatch: {directory}')
    if (
        'benchmark_labels' in meta
        and meta['benchmark_labels'] != eligibility.bench_names
    ):
        raise ValueError(f'Benchmark labels mismatch: {directory}')
    if (
        'model_labels' in meta
        and meta['model_labels'] != eligibility.model_names
    ):
        raise ValueError(f'Model labels mismatch: {directory}')
    with np.load(directory / 'posterior.npz', allow_pickle=False) as archive:
        samples = {name: archive[name] for name in archive.files}
    if any(v.shape[:2] != (4, meta['draws']) for v in samples.values()):
        raise ValueError(f'Chain/draw mismatch: {directory}')
    return samples, meta, directory / 'posterior.npz'


def score_one(
    fit_root,
    out,
    arm,
    fold,
    frame,
    eligibility,
    folds,
    indices,
    batch,
    legacy=False,
):
    targets = (
        np.arange(len(frame))
        if fold == 'full'
        else np.flatnonzero(folds == int(fold))
    )
    ntrain = len(frame) if fold == 'full' else len(frame) - len(targets)
    samples, info, path = read_samples(
        fit_root, arm, fold, ntrain, frame, eligibility, legacy
    )
    level = 'L0' if legacy else arm
    g = grouping(frame, eligibility, targets)
    nchains, ndraw = samples['general'].shape[:2]
    nrows = len(targets)
    nbench = len(g['bench_ids'])
    derived = {
        'supported_benchmark_indices': g['bench_ids'],
        'expected_zero_by_benchmark': np.zeros((nchains, ndraw, nbench)),
        'expected_one_by_benchmark': np.zeros((nchains, ndraw, nbench)),
        'expected_score_by_benchmark': np.zeros((nchains, ndraw, nbench)),
        'expected_zero_total': np.zeros((nchains, ndraw)),
        'expected_one_total': np.zeros((nchains, ndraw)),
        'expected_score_mean': np.zeros((nchains, ndraw)),
        'replicated_zero_total': np.zeros((nchains, ndraw), dtype=np.int32),
        'replicated_one_total': np.zeros((nchains, ndraw), dtype=np.int32),
        'replicated_zero_by_benchmark': np.zeros(
            (nchains, ndraw, nbench), dtype=np.int16
        ),
        'replicated_one_by_benchmark': np.zeros(
            (nchains, ndraw, nbench), dtype=np.int16
        ),
    }
    if fold == 'full':
        derived.update(
            expected_score_model_domain=np.zeros(
                (nchains, ndraw, len(g['pairs']))
            ),
            expected_score_model_overall=np.zeros(
                (nchains, ndraw, len(g['model_ids']))
            ),
        )
    y = frame.performance.to_numpy()[targets].clip(EPS, 1 - EPS)
    mean_sum, second_sum = np.zeros(nrows), np.zeros(nrows)
    p0_sum, p1_sum = np.zeros(nrows), np.zeros(nrows)
    general_sum = np.zeros(eligibility.M)
    domain_sum = np.zeros(int(indices['domain'].max()) + 1)
    count_rng = np.random.default_rng(
        26122650 + (5 if fold == 'full' else int(fold))
    )
    if fold != 'full':
        logp = np.empty((nchains, ndraw, nrows))
        left_sum = np.zeros((nchains, nrows))
        right_sum = np.zeros((nchains, nrows))
        rep = np.empty((nchains * ndraw, nrows))
        weights = np.empty_like(rep)
        # Each arm gets an identically seeded stream, with uncertainty from finite
        # predictive simulations separated from exact-CDF coverage.
        rng = np.random.default_rng(26122600 + int(fold))
    for c in range(nchains):
        for first in range(0, ndraw, batch):
            stop = min(first + batch, ndraw)
            ss = {k: v[c, first:stop] for k, v in samples.items()}
            mu, kap, d0, d1 = predict(ss, eligibility, indices, targets, level)
            v = conditional(mu, kap, d0, d1, None if fold == 'full' else y)
            for key, arr in [
                ('expected_zero_by_benchmark', v['p0']),
                ('expected_one_by_benchmark', v['p1']),
                ('expected_score_by_benchmark', v['mean']),
            ]:
                derived[key][c, first:stop] = group_mean(
                    arr, g['bench_order'], g['bench_starts'], g['bench_sizes']
                )
            # Endpoint arrays are expected counts, not average event probability.
            derived['expected_zero_by_benchmark'][c, first:stop] *= g[
                'bench_sizes'
            ]
            derived['expected_one_by_benchmark'][c, first:stop] *= g[
                'bench_sizes'
            ]
            derived['expected_zero_total'][c, first:stop] = v['p0'].sum(axis=1)
            derived['expected_one_total'][c, first:stop] = v['p1'].sum(axis=1)
            derived['expected_score_mean'][c, first:stop] = v['mean'].mean(
                axis=1
            )
            uniform = count_rng.random(v['p0'].shape)
            zero_rep, one_rep = uniform < v['p0'], uniform >= 1 - v['p1']
            for kind, indicators in [('zero', zero_rep), ('one', one_rep)]:
                derived[f'replicated_{kind}_total'][c, first:stop] = (
                    indicators.sum(axis=1)
                )
                derived[f'replicated_{kind}_by_benchmark'][c, first:stop] = (
                    np.add.reduceat(
                        indicators[:, g['bench_order']],
                        g['bench_starts'],
                        axis=1,
                    )
                )
            if fold == 'full':
                ds = group_mean(v['mean'], g['order'], g['starts'], g['sizes'])
                derived['expected_score_model_domain'][c, first:stop] = ds
                derived['expected_score_model_overall'][c, first:stop] = (
                    np.add.reduceat(ds, g['model_starts'], axis=1)
                    / g['model_sizes']
                )
            for accumulator, arr in (
                (mean_sum, v['mean']),
                (second_sum, v['second']),
                (p0_sum, v['p0']),
                (p1_sum, v['p1']),
            ):
                accumulator += arr.sum(axis=0)
            general_sum += ss['general'].sum(axis=0)
            domain_sum += (ss['domain'] * ss['domain_sd'][:, None]).sum(axis=0)
            if fold != 'full':
                logp[c, first:stop] = v['logp']
                left_sum[c] += v['left'].sum(axis=0)
                right_sum[c] += v['right'].sum(axis=0)
                simulation = rng.beta(v['a'], v['b'])
                rep[c * ndraw + first : c * ndraw + stop] = np.clip(
                    simulation, EPS, 1 - EPS
                )
                weights[c * ndraw + first : c * ndraw + stop] = np.exp(
                    np.where(
                        simulation <= EPS,
                        d0,
                        np.where(simulation >= 1 - EPS, d1, 0),
                    )
                    - v['lz']
                )
        print(f'{arm}/{fold}: chain {c + 1}/{nchains}', flush=True)
    ns = nchains * ndraw
    means, seconds = mean_sum / ns, second_sum / ns
    p0, p1 = p0_sum / ns, p1_sum / ns
    variance = np.maximum(seconds - means**2, np.finfo(float).tiny)
    out.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(out / f'derived_{arm}_{fold}.npz', **derived)
    source = dict(
        arm=arm,
        fold=fold,
        posterior=str(path.resolve()),
        posterior_sha256=digest(path),
        archive_sha256=next(
            (
                v
                for k, v in info['hashes'].items()
                if k.endswith('benchmark_data.zip')
            ),
            None,
        ),
        training_rows=ntrain,
        target_rows=targets.tolist(),
        chains=nchains,
        draws_per_chain=ndraw,
        fit_metadata=info,
        benchmark_indices=g['bench_ids'].tolist(),
        benchmark_sizes=g['bench_sizes'].tolist(),
        model_domain_labels=[
            {
                'model_index': int(m),
                'model': eligibility.model_names[m],
                'domain': d,
                'n_observed_benchmarks': int(n),
            }
            for (m, d), n in zip(g['pairs'], g['sizes'])
        ],
        model_overall_indices=g['model_ids'].tolist(),
        model_overall_domain_counts=g['model_sizes'].tolist(),
        scorer_sha256=SCORER_HASH,
    )
    (out / f'source_{arm}_{fold}.json').write_text(
        json.dumps(source, indent=2) + '\n'
    )
    table = frame.iloc[targets][
        ['model_id', 'benchmark_id', 'benchmark']
    ].copy()
    table.insert(0, 'row', targets)
    table['arm'], table['fold'], table['observed'], table['clipped_y'] = (
        arm,
        fold,
        frame.performance.to_numpy()[targets],
        y,
    )
    table['domain'] = g['domain']
    table['category'] = np.where(
        y <= EPS, 'zero', np.where(y >= 1 - EPS, 'one', 'interior')
    )
    table['predictive_mean'], table['predictive_variance'] = means, variance
    table['prob_zero'], table['prob_one'] = p0, p1
    if fold != 'full':
        lp = special.logsumexp(logp.reshape(-1, nrows), axis=0) - np.log(ns)
        lp_chain = special.logsumexp(logp, axis=1) - np.log(ndraw)
        left, right = left_sum / ndraw, right_sum / ndraw
        ml, mr = left.mean(axis=0), right.mean(axis=0)
        pit_rng = np.random.default_rng(16261226 + int(fold))
        pit = ml + pit_rng.random(nrows) * (mr - ml)
        coverage = (mr >= 0.05) & (ml <= 0.95)
        # Disagreement across independent chains measures Monte Carlo fragility,
        # not validity of an unconverged fit.
        coverage_chain = (right >= 0.05) & (left <= 0.95)
        quant = weighted_quantiles(rep, weights, [0.05, 0.95])
        table['log_score'] = lp
        for c in range(nchains):
            table[f'log_score_chain_{c}'] = lp_chain[c]
            table[f'cdf_left_chain_{c}'] = left[c]
            table[f'cdf_right_chain_{c}'] = right[c]
            chain_quant = weighted_quantiles(
                rep[c * ndraw : (c + 1) * ndraw],
                weights[c * ndraw : (c + 1) * ndraw],
                [0.05, 0.95],
            )
            table[f'mc_width90_chain_{c}'] = chain_quant[1] - chain_quant[0]
        table['cdf_left'], table['cdf_right'], table['randomized_pit'] = (
            ml,
            mr,
            pit,
        )
        table['covered90'] = coverage
        table['coverage_chain_disagreement'] = np.any(
            coverage_chain != coverage[None, :], axis=0
        )
        table['mc_lower90'], table['mc_upper90'] = quant
        table['mc_width90'] = quant[1] - quant[0]
        table['predictive_simulation_ess'] = weights.sum(axis=0) ** 2 / (
            weights**2
        ).sum(axis=0)
        table['abs_error'] = np.abs(means - y)
    else:
        rq = {
            'mubar': means,
            'v': variance,
            'chat': general_sum / ns,
            'p0': p0,
            'p1': p1,
        }
        scores, components, _ = ppc.stats(y, rq, eligibility)
        ability = (general_sum / ns)[eligibility.mi] + np.append(
            domain_sum / ns, 0
        )[indices['domain']]
        z = (y - means) / np.sqrt(variance)
        bench_stats = []
        for j, b in enumerate(eligibility.t1_bench):
            rows_b = eligibility.rows_of_bench[b]
            order = rows_b[np.argsort(ability[rows_b], kind='stable')]
            q_domain = sum(
                len(part) * z[part].mean() ** 2
                for part in np.array_split(order, 4)
            )
            bench_stats.append(
                {
                    'arm': arm,
                    'benchmark': eligibility.bench_names[b],
                    'n': len(rows_b),
                    'T1_general': components['Qb'][j],
                    'T1_domain': q_domain,
                }
            )
        pair_stats = []
        for j, (a, b, ra, rb) in enumerate(eligibility.pairs):
            same_testlet = (
                indices['group'][ra[0]] >= 0
                and indices['group'][ra[0]] == indices['group'][rb[0]]
            )
            same_domain = (
                indices['domain'][ra[0]] >= 0
                and g['domain'][ra[0]] == g['domain'][rb[0]]
            )
            category = (
                'same_testlet'
                if same_testlet
                else ('other_same_domain' if same_domain else 'cross_domain')
            )
            pair_stats.append(
                {
                    'arm': arm,
                    'benchmark_a': eligibility.bench_names[a],
                    'benchmark_b': eligibility.bench_names[b],
                    'category': category,
                    'n_shared': len(ra),
                    'signed_r': np.corrcoef(z[ra], z[rb])[0, 1],
                    'q': components['q'][j],
                }
            )
        bs, ps = pd.DataFrame(bench_stats), pd.DataFrame(pair_stats)
        scores.update(
            {
                'arm': arm,
                'draws': ns,
                'observed_zero': int((y <= EPS).sum()),
                'observed_one': int((y >= 1 - EPS).sum()),
                'expected_zero': float(p0.sum()),
                'expected_one': float(p1.sum()),
                'T1_domain': float(bs.T1_domain.mean()),
            }
        )
        for category, part in ps.groupby('category'):
            scores[f'T2_{category}'] = float(part.q.mean())
        pd.DataFrame([scores]).to_csv(out / f'ppc_{arm}_full.csv', index=False)
        bs.to_csv(out / f'ppc_benchmarks_{arm}_full.csv', index=False)
        ps.to_csv(out / f'ppc_pairs_{arm}_full.csv', index=False)
    table.to_csv(out / f'rows_{arm}_{fold}.csv', index=False)
    print(
        f'Scored {arm}/{fold}, {nrows} cells × {ns} draws -> {out}', flush=True
    )


def self_test():
    """Check integration, moments and training-kernel agreement."""
    cases = [
        (0.25, 5.0, 0.0, 0.0),
        (0.8, 3.0, 0.7, -0.6),
        (0.5, 0.01, -1.0, 0.8),
        (0.999, 800.0, -1.0, 0.7),
        (0.001, 800.0, 1.0, -0.7),
    ]
    records = []
    for mu, k, d0, d1 in cases:
        v = conditional(
            np.array([[mu]]),
            np.array([[k]]),
            np.array([[d0]]),
            np.array([[d1]]),
        )
        a, b = mu * k, (1 - mu) * k
        qi = integrate.quad(
            lambda x: stats.beta.pdf(x, a, b),
            EPS,
            1 - EPS,
            epsabs=2e-11,
            epsrel=2e-11,
            limit=300,
        )[0]
        q0, q1 = stats.beta.cdf(EPS, a, b), stats.beta.sf(1 - EPS, a, b)
        z = q0 * np.exp(d0) + qi + q1 * np.exp(d1)
        first = integrate.quad(
            lambda x: x * stats.beta.pdf(x, a, b),
            EPS,
            1 - EPS,
            epsabs=2e-11,
            epsrel=2e-11,
            limit=300,
        )[0]
        second = integrate.quad(
            lambda x: x * x * stats.beta.pdf(x, a, b),
            EPS,
            1 - EPS,
            epsabs=2e-11,
            epsrel=2e-11,
            limit=300,
        )[0]
        expected_mean = (
            EPS * q0 * np.exp(d0) + first + (1 - EPS) * q1 * np.exp(d1)
        ) / z
        expected_second = (
            EPS**2 * q0 * np.exp(d0) + second + (1 - EPS) ** 2 * q1 * np.exp(d1)
        ) / z
        np.testing.assert_allclose(
            [v['p0'][0, 0], v['pi'][0, 0], v['p1'][0, 0]],
            [q0 * np.exp(d0) / z, qi / z, q1 * np.exp(d1) / z],
            atol=1e-11,
            rtol=2e-8,
        )
        np.testing.assert_allclose(
            [v['mean'][0, 0], v['second'][0, 0]],
            [expected_mean, expected_second],
            atol=1e-11,
            rtol=2e-8,
        )
        records.append(
            {
                'mu': mu,
                'kappa': k,
                'delta0': d0,
                'delta1': d1,
                'normalization': z,
            }
        )
    import jax
    import jax.numpy as jnp
    from likelihood_kernel import log_likelihood

    jax.config.update('jax_enable_x64', True)
    mu = np.array([[0.2, 0.7, 0.5, 0.98, 0.02]])
    kap = np.array([[40.0, 25.0, 0.2, 300.0, 300.0]])
    d0 = np.array([[0.5, -0.7, 0.8, -1.0, 0.1]])
    d1 = np.array([[-0.3, 0.1, -0.4, 0.9, -1.0]])
    y = np.array([[EPS, 0.4, 0.7, 1 - EPS, EPS]])
    for level in ('L1', 'L2', 'L3'):
        dd0, dd1 = (
            (np.zeros_like(d0), np.zeros_like(d1))
            if level == 'L1'
            else (d0, d1)
        )
        actual = conditional(mu, kap, dd0, dd1, y)['logp']
        fitted = np.asarray(
            log_likelihood(
                level,
                jnp.asarray(y),
                jnp.asarray(mu),
                jnp.asarray(kap),
                jnp.asarray(dd0),
                jnp.asarray(dd1),
            )
        )
        np.testing.assert_allclose(actual, fitted, rtol=2e-9, atol=2e-9)
    print(
        json.dumps(
            {
                'status': 'passed',
                'scipy_quadrature_cases': records,
                'kernel_tests': ['L1', 'L2', 'L3'],
                'L0_scored_as': 'L1 common observation measure',
            },
            indent=2,
        )
    )


def verify_adjusted(archive, initial_root, out):
    """Cross-check adjusted endpoint masses on real-posterior predictors."""
    import jax
    import jax.numpy as jnp
    from likelihood_kernel import log_likelihood

    jax.config.update('jax_enable_x64', True)
    frame, eligibility, folds = load_panel(archive)
    indices = index_groups(frame, eligibility)
    path = initial_root / 'L1/0/posterior.npz'
    with np.load(path, allow_pickle=False) as store:
        base = {name: store[name] for name in store.files}
    ndraw = base['general'].shape[1]
    draw_indices = np.linspace(0, 4 * ndraw - 1, 16, dtype=int)
    base = {
        name: values.reshape(-1, *values.shape[2:])[draw_indices]
        for name, values in base.items()
    }
    targets = np.flatnonzero(folds == 0)
    yall = frame.performance.to_numpy().clip(EPS, 1 - EPS)
    target_y = yall[targets]
    rows = np.concatenate(
        [
            targets[target_y <= EPS][:10],
            targets[target_y >= 1 - EPS][:10],
            targets[(target_y > EPS) & (target_y < 1 - EPS)][:20],
        ]
    )
    y = yall[rows][None, :]
    rng = np.random.default_rng(26122699)
    n = len(draw_indices)
    samples = dict(
        base,
        delta0_global=rng.normal(0, 0.5, n),
        delta1_global=rng.normal(0, 0.5, n),
        delta0_sd=np.full(n, 0.4),
        delta1_sd=np.full(n, 0.7),
        delta0_z=rng.normal(size=(n, eligibility.K)),
        delta1_z=rng.normal(size=(n, eligibility.K)),
    )
    report = {}
    for level in ('L2', 'L3'):
        mu, kappa, d0, d1 = predict(samples, eligibility, indices, rows, level)
        bi = eligibility.bi[rows]
        if level == 'L2':
            np.testing.assert_allclose(
                d0, np.broadcast_to(samples['delta0_global'][:, None], d0.shape)
            )
            np.testing.assert_allclose(
                d1, np.broadcast_to(samples['delta1_global'][:, None], d1.shape)
            )
        else:
            np.testing.assert_allclose(
                d0,
                samples['delta0_global'][:, None]
                + samples['delta0_sd'][:, None] * samples['delta0_z'][:, bi],
            )
            np.testing.assert_allclose(
                d1,
                samples['delta1_global'][:, None]
                + samples['delta1_sd'][:, None] * samples['delta1_z'][:, bi],
            )
        v = conditional(mu, kappa, d0, d1, y)
        a, b = mu * kappa, (1 - mu) * kappa
        q0 = stats.beta.cdf(EPS, a, b)
        q1 = stats.beta.sf(1 - EPS, a, b)
        qi = np.maximum(1 - q0 - q1, 0)
        z = q0 * np.exp(d0) + qi + q1 * np.exp(d1)
        np.testing.assert_allclose(
            v['p0'], q0 * np.exp(d0) / z, rtol=1e-9, atol=1e-12
        )
        np.testing.assert_allclose(
            v['p1'], q1 * np.exp(d1) / z, rtol=1e-9, atol=1e-12
        )
        with np.errstate(divide='ignore'):
            reference = np.where(
                y <= EPS,
                np.log(q0) + d0 - np.log(z),
                np.where(
                    y >= 1 - EPS,
                    np.log(q1) + d1 - np.log(z),
                    stats.beta.logpdf(y, a, b) - np.log(z),
                ),
            )
        finite = np.isfinite(reference)
        np.testing.assert_allclose(
            v['logp'][finite], reference[finite], rtol=2e-8, atol=2e-8
        )
        mixture = special.logsumexp(v['logp'], axis=0) - np.log(n)
        ref_mixture = special.logsumexp(reference, axis=0) - np.log(n)
        np.testing.assert_allclose(mixture, ref_mixture, rtol=2e-8, atol=2e-8)
        jax_logp = np.asarray(
            log_likelihood(
                level,
                jnp.asarray(y),
                jnp.asarray(mu),
                jnp.asarray(kappa),
                jnp.asarray(d0),
                jnp.asarray(d1),
            )
        )
        np.testing.assert_allclose(v['logp'], jax_logp, rtol=2e-8, atol=2e-8)
        errors = []
        for draw, cell in ((0, 0), (2, len(rows) // 3), (7, len(rows) - 1)):
            interior = integrate.quad(
                lambda x: stats.beta.pdf(x, a[draw, cell], b[draw, cell]),
                EPS,
                1 - EPS,
                epsabs=1e-10,
                epsrel=1e-10,
                limit=300,
            )[0]
            integral = (
                q0[draw, cell] * np.exp(d0[draw, cell])
                + interior
                + q1[draw, cell] * np.exp(d1[draw, cell])
            ) / z[draw, cell]
            errors.append(abs(integral - 1))
        if max(errors) > 2e-8:
            raise AssertionError('Adjusted density did not integrate to one')
        report[level] = dict(
            max_scipy_log_score_difference=float(
                np.max(np.abs(v['logp'][finite] - reference[finite]))
            ),
            max_mixture_log_score_difference=float(
                np.max(np.abs(mixture - ref_mixture))
            ),
            max_jax_log_score_difference=float(
                np.max(np.abs(v['logp'] - jax_logp))
            ),
            max_quadrature_normalization_error=float(max(errors)),
            scipy_underflow_values=int((~finite).sum()),
        )
    result = dict(
        status='passed',
        posterior=str(path.resolve()),
        posterior_sha256=digest(path),
        posterior_draw_indices=draw_indices.tolist(),
        rows=rows.tolist(),
        note='real L1 predictor draws with deterministic synthetic L2/L3 shifts; no L2/L3 posterior results',
        levels=report,
        scorer_sha256=SCORER_HASH,
    )
    out.mkdir(parents=True, exist_ok=True)
    (out / 'adjusted_verification.json').write_text(
        json.dumps(result, indent=2) + '\n'
    )
    print(json.dumps(result, indent=2))


def verify_legacy(out, archive):
    """Verify the old domain fit against the archived scorer and NumPyro."""
    from repair_score import predict as jax_predict

    frame, eligibility, folds = load_panel(archive)
    indices = index_groups(frame, eligibility)
    old = pd.read_csv('eci_work/repair_pilot/score/cv_rows.csv')
    old = old[old.arm == 'domain']
    pieces = [pd.read_csv(out / f'rows_domain_{fold}.csv') for fold in range(5)]
    current = pd.concat(pieces, ignore_index=True)
    paired = current.merge(old, on=['row', 'fold'], validate='one_to_one')
    expected = np.flatnonzero(folds >= 0)
    if len(paired) != 2704 or set(paired.row) != set(expected):
        raise ValueError('Legacy W4 key reproduction failed')
    interior = paired[paired.category == 'interior']
    error = np.abs(interior.log_score - interior.log_density)
    if error.max() > 1e-8:
        raise AssertionError('Interior log-score reproduction failed')
    endpoint = paired[paired.category != 'interior']

    with np.load(
        'eci_work/repair_pilot/domain/full/posterior.npz'
    ) as posterior:
        samples = {k: posterior[k] for k in posterior.files}
    ndraw = samples['general'].shape[1]
    draw_indices = np.linspace(0, 4 * ndraw - 1, 16, dtype=int)
    selected = {
        k: v.reshape(-1, *v.shape[2:])[draw_indices] for k, v in samples.items()
    }
    selected_rows = np.linspace(0, len(frame) - 1, 100, dtype=int)
    mu, kappa, _, _ = predict(
        selected, eligibility, indices, selected_rows, 'L0'
    )
    other_mu, other_kappa = jax_predict(
        'domain', selected, eligibility, indices, selected_rows
    )
    np.testing.assert_allclose(mu, other_mu, atol=1e-12, rtol=1e-12)
    np.testing.assert_allclose(kappa, other_kappa, atol=1e-12, rtol=1e-12)
    output = dict(
        target_rows=len(paired),
        interior_rows=len(interior),
        zero_rows=int((paired.category == 'zero').sum()),
        one_rows=int((paired.category == 'one').sum()),
        max_interior_log_score_abs_difference=float(error.max()),
        summed_interior_log_score_difference=float(
            (interior.log_score - interior.log_density).sum()
        ),
        endpoint_mass_vs_archived_density_sum_difference=float(
            (endpoint.log_score - endpoint.log_density).sum()
        ),
        mean_reconstruction_max_abs_difference=float(
            np.abs(mu - other_mu).max()
        ),
        concentration_reconstruction_max_abs_difference=float(
            np.abs(kappa - other_kappa).max()
        ),
        compared_draws=len(draw_indices),
        compared_prediction_rows=len(selected_rows),
        scorer_sha256=SCORER_HASH,
    )
    (out / 'verification.json').write_text(json.dumps(output, indent=2) + '\n')
    print(json.dumps(output, indent=2))


def gate_lookup(path):
    """Read sampled and deterministic predictive convergence gates."""
    if not path.exists():
        return {}
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    df = df[df['attempt'] == 'initial']
    return {
        (row.arm, row.fold): (
            row.status == 'complete'
            and row.passed.lower() == 'true'
            and row.predictive_status == 'complete'
            and row.predictive_passed.lower() == 'true'
        )
        for row in df.itertuples()
    }


def cluster_se(values, models):
    """Compute the model-cluster standard error for a summed contrast."""
    totals = pd.Series(np.asarray(values)).groupby(np.asarray(models)).sum()
    return (
        float(np.sqrt(len(totals)) * totals.std(ddof=1))
        if len(totals) > 1
        else np.nan
    )


def chain_variance(table, prefix, *, mean=False):
    """Estimate Monte Carlo variance from the four independent chains."""
    if not len(table):
        return np.nan
    total = 0.0
    for _, fold in table.groupby('fold'):
        values = np.array([fold[f'{prefix}_{c}'].sum() for c in range(4)])
        total += values.var(ddof=1) / 4
    return total / len(table) ** 2 if mean else total


def describe_cv(table):
    coverage_chains = table.copy()
    for c in range(4):
        coverage_chains[f'coverage_chain_{c}'] = (
            (table[f'cdf_right_chain_{c}'] >= 0.05)
            & (table[f'cdf_left_chain_{c}'] <= 0.95)
        ).astype(float)
    return dict(
        n=len(table),
        n_models=table.model_id.nunique(),
        n_folds=table.fold.nunique(),
        elpd=table.log_score.sum(),
        elpd_mcse=np.sqrt(chain_variance(table, 'log_score_chain')),
        mae=table.abs_error.mean(),
        coverage90=table.covered90.mean(),
        coverage90_mcse=np.sqrt(
            chain_variance(coverage_chains, 'coverage_chain', mean=True)
        ),
        coverage_chain_disagreement_rows=int(
            table.coverage_chain_disagreement.sum()
        ),
        mean_width90=table.mc_width90.mean(),
        mean_width90_mcse=np.sqrt(
            chain_variance(table, 'mc_width90_chain', mean=True)
        ),
        min_predictive_simulation_ess=table.predictive_simulation_ess.min(),
        observed_zero=int((table.category == 'zero').sum()),
        expected_zero=table.prob_zero.sum(),
        observed_one=int((table.category == 'one').sum()),
        expected_one=table.prob_one.sum(),
    )


def paired_summary(pair, arm_a, arm_b, scope, label, gate):
    diff = pair.log_score_a - pair.log_score_b
    se_sq = 0.0
    for _, fold in pair.groupby('fold'):
        for suffix in ('a', 'b'):
            vals = np.array(
                [fold[f'log_score_chain_{c}_{suffix}'].sum() for c in range(4)]
            )
            se_sq += vals.var(ddof=1) / 4
    return dict(
        arm_a=arm_a,
        arm_b=arm_b,
        scope=scope,
        group=label,
        status=(
            'convergence_passing'
            if all(
                gate.get((arm, f), False)
                for arm in (arm_a, arm_b)
                for f in pair.fold.unique()
            )
            else 'provisional'
        ),
        n=len(pair),
        n_models=pair.model_id_a.nunique(),
        n_folds=pair.fold.nunique(),
        folds=','.join(sorted(pair.fold.unique())),
        delta_elpd=diff.sum(),
        model_cluster_se=cluster_se(diff, pair.model_id_a),
        elpd_mcse=np.sqrt(se_sq),
        delta_mae=(pair.abs_error_a - pair.abs_error_b).mean(),
        delta_coverage90=(
            pair.covered90_a.astype(float) - pair.covered90_b.astype(float)
        ).mean(),
    )


def count_summaries(out, arm, fold, table, gate):
    path = out / f'derived_{arm}_{fold}.npz'
    if not path.exists():
        return []
    source = json.loads((out / f'source_{arm}_{fold}.json').read_text())
    with np.load(path, allow_pickle=False) as d:
        if 'replicated_zero_total' not in d:
            return []
        arrays = {k: d[k] for k in d.files}
    all_groups = [('all', None, table)]
    # All labels are read from the run's exact benchmark mapping.
    fit_benches = source['fit_metadata'].get('benchmark_labels')
    if fit_benches:
        for j, b in enumerate(source['benchmark_indices']):
            all_groups.append(
                ('benchmark', j, table[table.benchmark == fit_benches[b]])
            )
    output = []
    for scope, j, part in all_groups:
        if not len(part):
            continue
        for kind in ('zero', 'one'):
            if j is None:
                expected = arrays[f'expected_{kind}_total'].ravel()
                rep = arrays[f'replicated_{kind}_total'].ravel()
                name = 'all'
            else:
                expected = arrays[f'expected_{kind}_by_benchmark'][
                    :, :, j
                ].ravel()
                rep = arrays[f'replicated_{kind}_by_benchmark'][:, :, j].ravel()
                name = part.benchmark.iloc[0]
            output.append(
                dict(
                    arm=arm,
                    fold=fold,
                    scope=scope,
                    group=name,
                    status='convergence_passing'
                    if gate.get((arm, fold), False)
                    else 'provisional',
                    category=kind,
                    n=len(part),
                    observed=int((part.category == kind).sum()),
                    expected_mean=expected.mean(),
                    expected_q05=np.quantile(expected, 0.05),
                    expected_q95=np.quantile(expected, 0.95),
                    replicated_q05=np.quantile(rep, 0.05),
                    replicated_q95=np.quantile(rep, 0.95),
                )
            )
    return output


def proxy_summary(out, gate):
    """Compare observed-support domain and overall score proxies."""
    tables = []
    for arm in LEVELS:
        path = out / f'derived_{arm}_full.npz'
        if not path.exists():
            continue
        source = json.loads((out / f'source_{arm}_full.json').read_text())
        with np.load(path, allow_pickle=False) as archive:
            dm = archive['expected_score_model_domain'].mean(axis=(0, 1)) * 100
            overall = (
                archive['expected_score_model_overall'].mean(axis=(0, 1)) * 100
            )
        model_labels = source['fit_metadata']['model_labels']
        for i, item in enumerate(source['model_domain_labels']):
            tables.append(
                dict(
                    arm=arm,
                    scope='model_domain',
                    model_index=item['model_index'],
                    model=item['model'],
                    domain=item['domain'],
                    n_observed_benchmarks=item['n_observed_benchmarks'],
                    value=dm[i],
                )
            )
        for i, m in enumerate(source['model_overall_indices']):
            tables.append(
                dict(
                    arm=arm,
                    scope='model_overall',
                    model_index=m,
                    model=model_labels[m],
                    domain='',
                    n_observed_benchmarks=np.nan,
                    n_supported_domains=source['model_overall_domain_counts'][
                        i
                    ],
                    value=overall[i],
                )
            )
    if not tables:
        return
    scores = pd.DataFrame(tables)
    scores.to_csv(out / 'score_proxies.csv', index=False)
    changes, summaries = [], []
    for arm_a, arm_b in itertools.combinations(scores.arm.unique(), 2):
        a, b = scores[scores.arm == arm_a], scores[scores.arm == arm_b]
        key = ['scope', 'model_index', 'model', 'domain']
        paired = a.merge(
            b, on=key, suffixes=('_a', '_b'), validate='one_to_one'
        )
        if len(paired) != len(a) or len(paired) != len(b):
            raise ValueError(
                f'Common observed-support mismatch for {arm_a}, {arm_b}'
            )
        paired['arm_a'], paired['arm_b'] = arm_a, arm_b
        paired['delta_a_minus_b'] = paired.value_a - paired.value_b
        paired['status'] = (
            'convergence_passing'
            if gate.get((arm_a, 'full'), False)
            and gate.get((arm_b, 'full'), False)
            else 'provisional'
        )
        changes.append(paired)
        for scope, part in paired.groupby('scope'):
            delta = part.delta_a_minus_b
            summaries.append(
                dict(
                    arm_a=arm_a,
                    arm_b=arm_b,
                    scope=scope,
                    status=part.status.iloc[0],
                    n=len(part),
                    n_models=part.model_index.nunique(),
                    mean_signed=delta.mean(),
                    median_abs=np.median(np.abs(delta)),
                    p90_abs=np.quantile(np.abs(delta), 0.9),
                    max_abs=np.max(np.abs(delta)),
                )
            )
    if changes:
        pd.concat(changes, ignore_index=True).to_csv(
            out / 'score_proxy_paired.csv', index=False
        )
        pd.DataFrame(summaries).to_csv(
            out / 'score_proxy_summary.csv', index=False
        )


def summarize(out, diagnostics):
    gate = gate_lookup(diagnostics)
    tables, full, counts = [], [], []
    for arm in LEVELS:
        for fold in FOLDS:
            path = out / f'rows_{arm}_{fold}.csv'
            if not path.exists():
                continue
            table = pd.read_csv(path, dtype={'fold': str})
            counts.extend(count_summaries(out, arm, fold, table, gate))
            if fold == 'full':
                full.append(pd.read_csv(out / f'ppc_{arm}_full.csv'))
            else:
                tables.append(table)
    if full:
        pd.concat(full, ignore_index=True).to_csv(
            out / 'ppc_summary.csv', index=False
        )
    if counts:
        pd.DataFrame(counts).to_csv(out / 'endpoint_counts.csv', index=False)
    proxy_summary(out, gate)
    if not tables:
        print('No completed held-out folds to summarize', flush=True)
        return
    rows = pd.concat(tables, ignore_index=True)
    if rows.duplicated(['arm', 'row', 'fold']).any():
        raise ValueError('Duplicate held-out row key')
    rows.to_csv(out / 'cv_rows.csv', index=False)
    cv, bench, calibration, pairs = [], [], [], []
    for arm, table in rows.groupby('arm'):
        scopes = [(str(fold), part) for fold, part in table.groupby('fold')]
        scopes.append(('all_available', table))
        passed = table[table.fold.map(lambda f: gate.get((arm, f), False))]
        if len(passed):
            scopes.append(('passing_only', passed))
        for scope, part in scopes:
            status = (
                'convergence_passing'
                if all(gate.get((arm, f), False) for f in part.fold.unique())
                else 'provisional'
            )
            cv.append(
                dict(arm=arm, scope=scope, status=status, **describe_cv(part))
            )
            for category, subset in part.groupby('category'):
                cv.append(
                    dict(
                        arm=arm,
                        scope=f'{scope}:{category}',
                        status=status,
                        **describe_cv(subset),
                    )
                )
        for b, part in table.groupby('benchmark'):
            bench.append(
                dict(
                    arm=arm,
                    benchmark=b,
                    status='convergence_passing'
                    if all(
                        gate.get((arm, f), False) for f in part.fold.unique()
                    )
                    else 'provisional',
                    **describe_cv(part),
                )
            )
        for kind in ('zero', 'one'):
            p = table[f'prob_{kind}']
            bins = pd.cut(
                p,
                [-1e-15, 0.01, 0.05, 0.1, 0.25, 0.5, 0.75, 1.0000001],
                include_lowest=True,
            )
            for label, part in table.groupby(bins, observed=True):
                calibration.append(
                    dict(
                        arm=arm,
                        category=kind,
                        probability_bin=str(label),
                        n=len(part),
                        expected=part[f'prob_{kind}'].sum(),
                        observed=int((part.category == kind).sum()),
                    )
                )
    for a, b in itertools.combinations(rows.arm.unique(), 2):
        x, y = rows[rows.arm == a], rows[rows.arm == b]
        pair = x.merge(
            y, on=['row', 'fold'], suffixes=('_a', '_b'), validate='one_to_one'
        )
        if not len(pair):
            continue
        if (
            not (pair.model_id_a == pair.model_id_b).all()
            or not (pair.benchmark_id_a == pair.benchmark_id_b).all()
        ):
            raise ValueError('Paired keys do not identify the same cells')
        groups = [('fold', str(f), part) for f, part in pair.groupby('fold')]
        groups.append(('all_available', 'all', pair))
        passing = pair[
            pair.fold.map(
                lambda f: gate.get((a, f), False) and gate.get((b, f), False)
            )
        ]
        if len(passing):
            groups.append(('passing_only', 'all', passing))
        for subset_name, subset in [
            ('all_available', pair),
            ('passing_only', passing),
        ]:
            if len(subset):
                groups.extend(
                    (f'{subset_name}:category', category, part)
                    for category, part in subset.groupby('category_a')
                )
                groups.extend(
                    (f'{subset_name}:benchmark', name, part)
                    for name, part in subset.groupby('benchmark_a')
                )
        for scope, label, part in groups:
            pairs.append(paired_summary(part, a, b, scope, label, gate))
    pd.DataFrame(cv).to_csv(out / 'cv_summary.csv', index=False)
    pd.DataFrame(bench).to_csv(out / 'cv_benchmark.csv', index=False)
    pd.DataFrame(calibration).to_csv(
        out / 'endpoint_calibration.csv', index=False
    )
    if pairs:
        pd.DataFrame(pairs).to_csv(out / 'cv_paired.csv', index=False)
    availability = [
        {
            'arm': arm,
            'fold': fold,
            'scored': (out / f'rows_{arm}_{fold}.csv').exists(),
            'convergence_passing': gate.get((arm, fold), False),
        }
        for arm in LEVELS
        for fold in FOLDS
    ]
    (out / 'availability.json').write_text(
        json.dumps(availability, indent=2) + '\n'
    )
    print(
        f'Summarized {len(rows)} scored held-out rows; {sum(x["scored"] for x in availability)}/24 fits available',
        flush=True,
    )


def source_strata(selection_root):
    """Stratify passing predictions by frozen normalization and source origin."""
    score_path = selection_root / 'cv_rows.csv'
    if not score_path.exists():
        return
    audit_path = INITIAL_ROOT / 'counts/panel_eligibility.csv'
    if not audit_path.exists():
        raise FileNotFoundError(f'Missing pinned source audit: {audit_path}')
    scores = pd.read_csv(score_path, dtype={'fold': str})
    audit = pd.read_csv(
        audit_path,
        usecols=[
            'row',
            'model_id',
            'benchmark_id',
            'fold',
            'random_baseline',
            'endpoint_origin',
            'raw_endpoint',
            'processed_score',
        ],
        dtype={'fold': str},
    )
    keys = ['row', 'model_id', 'benchmark_id', 'fold']
    merged = scores.merge(
        audit, on=keys, how='left', validate='many_to_one', indicator=True
    )
    if (
        not merged['_merge'].eq('both').all()
        or merged.random_baseline.isna().any()
    ):
        raise ValueError(
            'Frozen source audit does not cover selected held-out keys'
        )
    if not np.allclose(
        merged.observed, merged.processed_score, atol=1e-12, rtol=1e-12
    ):
        raise ValueError(
            'Frozen source audit scores disagree with selected predictions'
        )
    merged['baseline_group'] = np.where(
        merged.random_baseline > 0,
        'positive_random_baseline',
        'nonpositive_random_baseline',
    )
    baseline_rows, benchmark_rows, origin_rows = [], [], []

    def counts(part):
        return dict(
            n=len(part),
            n_models=part.model_id.nunique(),
            n_folds=part.fold.nunique(),
            folds=','.join(sorted(part.fold.unique())),
            observed_zero=int(part.category.eq('zero').sum()),
            expected_zero=part.prob_zero.sum(),
            observed_one=int(part.category.eq('one').sum()),
            expected_one=part.prob_one.sum(),
        )

    for arm, part in merged.groupby('arm'):
        for group, subset in part.groupby('baseline_group'):
            baseline_rows.append(
                dict(
                    scope='arm',
                    arm_a=arm,
                    arm_b='',
                    group=group,
                    **counts(subset),
                )
            )
        for name, subset in part.groupby('benchmark'):
            benchmark_rows.append(
                dict(
                    scope='arm',
                    arm_a=arm,
                    arm_b='',
                    group=name,
                    **counts(subset),
                )
            )
        endpoint = part[part.category.isin(('zero', 'one'))]
        for axis in ('raw_endpoint', 'endpoint_origin'):
            for group, subset in endpoint.groupby(axis):
                origin_rows.append(
                    dict(
                        scope='arm',
                        arm_a=arm,
                        arm_b='',
                        axis=axis,
                        group=group,
                        n=len(subset),
                        n_models=subset.model_id.nunique(),
                        n_folds=subset.fold.nunique(),
                        log_score=subset.log_score.sum(),
                    )
                )

    for a, b in itertools.combinations(sorted(merged.arm.unique()), 2):
        left, right = merged[merged.arm == a], merged[merged.arm == b]
        pair = left.merge(
            right, on=keys, suffixes=('_a', '_b'), validate='one_to_one'
        )
        if not len(pair):
            continue
        for col in (
            'category',
            'baseline_group',
            'endpoint_origin',
            'raw_endpoint',
            'benchmark',
        ):
            if not pair[f'{col}_a'].equals(pair[f'{col}_b']):
                raise ValueError(
                    f'Source stratum mismatch in paired cells: {col}'
                )
        for axis, output in (
            ('baseline_group', baseline_rows),
            ('benchmark', benchmark_rows),
        ):
            for group, subset in pair.groupby(f'{axis}_a'):
                output.append(
                    dict(
                        scope='matched_pair',
                        arm_a=a,
                        arm_b=b,
                        group=group,
                        n=len(subset),
                        n_models=subset.model_id.nunique(),
                        n_folds=subset.fold.nunique(),
                        folds=','.join(sorted(subset.fold.unique())),
                        observed_zero=int(subset.category_a.eq('zero').sum()),
                        expected_zero_a=subset.prob_zero_a.sum(),
                        expected_zero_b=subset.prob_zero_b.sum(),
                        observed_one=int(subset.category_a.eq('one').sum()),
                        expected_one_a=subset.prob_one_a.sum(),
                        expected_one_b=subset.prob_one_b.sum(),
                    )
                )
        endpoints = pair[pair.category_a.isin(('zero', 'one'))]
        for axis in ('raw_endpoint', 'endpoint_origin'):
            for group, subset in endpoints.groupby(f'{axis}_a'):
                diff = subset.log_score_a - subset.log_score_b
                origin_rows.append(
                    dict(
                        scope='matched_pair',
                        arm_a=a,
                        arm_b=b,
                        axis=axis,
                        group=group,
                        n=len(subset),
                        n_models=subset.model_id.nunique(),
                        n_folds=subset.fold.nunique(),
                        folds=','.join(sorted(subset.fold.unique())),
                        delta_elpd=diff.sum(),
                        model_cluster_se=cluster_se(diff, subset.model_id),
                    )
                )
    if baseline_rows:
        pd.DataFrame(baseline_rows).to_csv(
            selection_root / 'source_baseline_summary.csv', index=False
        )
    if benchmark_rows:
        pd.DataFrame(benchmark_rows).to_csv(
            selection_root / 'source_benchmark_summary.csv', index=False
        )
    if origin_rows:
        pd.DataFrame(origin_rows).to_csv(
            selection_root / 'source_endpoint_origin_summary.csv', index=False
        )


def retry_gates(path):
    """Read all attempts without discarding pending and failed rows."""
    if not path.exists():
        return {}
    table = pd.read_csv(path, dtype=str, keep_default_na=False)
    if table.duplicated(['attempt', 'arm', 'fold']).any():
        raise ValueError('Duplicate diagnostic attempt key')
    return {
        (r.attempt, r.arm, r.fold): r._asdict()
        for r in table.itertuples(index=False)
    }


def sampled_passes(row):
    return bool(
        row and row['status'] == 'complete' and row['passed'].lower() == 'true'
    )


def fully_passes(row):
    return bool(
        sampled_passes(row)
        and row['predictive_status'] == 'complete'
        and row['predictive_passed'].lower() == 'true'
    )


def definitively_failed(row):
    if not row or row['status'] != 'complete':
        return False
    if row['passed'].lower() == 'false':
        return True
    return bool(
        sampled_passes(row)
        and row['predictive_status'] == 'complete'
        and row['predictive_passed'].lower() == 'false'
    )


def verify_retry_metadata(arm, fold, meta, initial_root):
    """Bind a retry to the unchanged prespecified pilot and retry driver."""
    original = initial_root / arm / fold
    initial_meta = json.loads((original / 'run.json').read_text())
    if (meta.get('arm'), str(meta.get('fold'))) != (arm, fold):
        raise ValueError('Retry arm or fold mismatch')
    for key in (
        'training_rows',
        'panel_rows',
        'model_labels',
        'benchmark_labels',
        'structural_control',
    ):
        if meta.get(key) != initial_meta.get(key):
            raise ValueError(f'Retry changed frozen metadata: {key}')
    if meta.get('pilot_run_sha256') != digest(original / 'run.json'):
        raise ValueError('Retry does not cite this initial run metadata')
    if meta.get('pilot_posterior_sha256') != digest(original / 'posterior.npz'):
        raise ValueError('Retry does not cite this initial posterior')
    hashes = set(meta.get('hashes', {}).values())
    if digest(RUNS / 'likelihood_retry.py') not in hashes:
        raise ValueError('Retry driver hash is missing or changed')
    if not set(initial_meta.get('hashes', {}).values()).issubset(hashes):
        raise ValueError('Retry changed pilot data or likelihood source hashes')
    if (
        meta.get('adapt_mass_matrix') is not False
        or meta.get('max_tree_depth') != 12
        or meta.get('metric_diagonal_shrinkage') != 0.01
    ):
        raise ValueError('Retry metric specification is not metric_v1')


def gate_state(row):
    if fully_passes(row):
        return 'passing'
    if definitively_failed(row):
        return 'failed'
    if not row:
        return 'not_reported'
    return 'pending_or_error'


def score_binding(score_root, fit_root, arm, fold, hash_cache):
    """Require complete outputs linked to the exact posterior and metadata."""
    directory = fit_root / arm / fold
    posterior, run = directory / 'posterior.npz', directory / 'run.json'
    required = [
        score_root / f'{prefix}_{arm}_{fold}.{ext}'
        for prefix, ext in (
            ('source', 'json'),
            ('rows', 'csv'),
            ('derived', 'npz'),
        )
    ]
    if (
        not posterior.is_file()
        or not run.is_file()
        or not all(p.is_file() for p in required)
    ):
        return None
    source = json.loads(required[0].read_text())
    stat = posterior.stat()
    key = (str(posterior.resolve()), stat.st_size, stat.st_mtime_ns)
    if key not in hash_cache:
        hash_cache[key] = digest(posterior)
    if (source.get('arm'), str(source.get('fold'))) != (arm, fold):
        raise ValueError('Selected score arm or fold mismatch')
    if source.get('posterior') != str(posterior.resolve()):
        raise ValueError('Selected score posterior path mismatch')
    if source.get('posterior_sha256') != hash_cache[key]:
        raise ValueError('Selected score posterior hash mismatch')
    if source.get('fit_metadata') != json.loads(run.read_text()):
        raise ValueError('Selected score run metadata mismatch')
    try:
        scored_rows = pd.read_csv(
            required[1], usecols=['row', 'arm', 'fold'], dtype={'fold': str}
        )
    except (pd.errors.EmptyDataError, pd.errors.ParserError):
        return None
    targets = source.get('target_rows', [])
    if len(scored_rows) < len(targets):
        return None
    if (
        len(scored_rows) != len(targets)
        or scored_rows.row.duplicated().any()
        or set(scored_rows.row) != set(targets)
        or not scored_rows.arm.eq(arm).all()
        or not scored_rows.fold.eq(fold).all()
    ):
        raise ValueError('Selected score row keys disagree with source sidecar')
    if fold == 'full':
        for prefix in ('ppc', 'ppc_benchmarks', 'ppc_pairs'):
            if not (score_root / f'{prefix}_{arm}_full.csv').is_file():
                return None
    return source


def update_selection(
    gates, initial_root, retry_root, selection_root, hash_cache
):
    """Link the first passing prespecified attempt for every arm/fold."""
    selected = []
    manifest = []
    for arm in LEVELS:
        for fold in FOLDS:
            initial = gates.get(('initial', arm, fold))
            retry = gates.get(('metric_v1', arm, fold))
            istate, rstate = gate_state(initial), gate_state(retry)
            choice, reason = '', ''
            if fully_passes(initial):
                choice, reason = 'initial', 'initial passed both gates'
            elif definitively_failed(initial) and fully_passes(retry):
                choice, reason = (
                    'metric_v1',
                    'initial failed; first prespecified retry passed both gates',
                )
            elif definitively_failed(initial):
                reason = 'initial failed; retry has not passed both gates'
            else:
                reason = 'initial fit is not yet definitively passing or failed'
            source = None
            if choice:
                fit_root = initial_root if choice == 'initial' else retry_root
                score_root = fit_root / 'score'
                diag_row = initial if choice == 'initial' else retry
                if (
                    Path(diag_row['path']).resolve()
                    != (fit_root / arm / fold).resolve()
                ):
                    raise ValueError(
                        'Diagnostic fit path disagrees with attempt'
                    )
                source = score_binding(
                    score_root, fit_root, arm, fold, hash_cache
                )
                if source is None:
                    reason, choice = (
                        'passing attempt lacks complete score artifacts',
                        '',
                    )
                else:
                    if choice == 'metric_v1':
                        verify_retry_metadata(
                            arm, fold, source['fit_metadata'], initial_root
                        )
                    selected.append((arm, fold, choice, fit_root, source))
            manifest.append(
                dict(
                    arm=arm,
                    fold=fold,
                    initial_state=istate,
                    retry_state=rstate,
                    selected_attempt=choice,
                    reason=reason,
                    posterior=source['posterior'] if source else '',
                    posterior_sha256=source['posterior_sha256']
                    if source
                    else '',
                )
            )
    # Build a complete new view; source arrays remain untouched in their attempt roots.
    temporary = selection_root.with_name(selection_root.name + '.tmp')
    previous = selection_root.with_name(selection_root.name + '.previous')
    for path in (temporary, previous):
        if path.exists():
            shutil.rmtree(path)
    temporary.mkdir(parents=True)
    for arm, fold, _, fit_root, _ in selected:
        score_root = fit_root / 'score'
        prefixes = [('source', 'json'), ('rows', 'csv'), ('derived', 'npz')]
        if fold == 'full':
            prefixes += [
                ('ppc', 'csv'),
                ('ppc_benchmarks', 'csv'),
                ('ppc_pairs', 'csv'),
            ]
        for prefix, ext in prefixes:
            name = f'{prefix}_{arm}_{fold}.{ext}'
            source_path = (score_root / name).resolve()
            (temporary / name).symlink_to(
                os.path.relpath(source_path, temporary.resolve())
            )
    pd.DataFrame(manifest).to_csv(
        temporary / 'selection_manifest.csv', index=False
    )
    pd.DataFrame(
        [
            dict(
                attempt='initial',
                arm=a,
                fold=f,
                status='complete',
                passed=True,
                predictive_status='complete',
                predictive_passed=True,
            )
            for a, f, _, _, _ in selected
        ],
        columns=[
            'attempt',
            'arm',
            'fold',
            'status',
            'passed',
            'predictive_status',
            'predictive_passed',
        ],
    ).to_csv(temporary / 'selected_gate.csv', index=False)
    if selected:
        summarize(temporary, temporary / 'selected_gate.csv')
        cv_path = temporary / 'cv_rows.csv'
        if cv_path.exists():
            cv = pd.read_csv(cv_path, dtype={'fold': str})
            attempt = {(a, f): name for a, f, name, _, _ in selected}
            cv['selected_attempt'] = [
                attempt[(a, f)] for a, f in zip(cv.arm, cv.fold)
            ]
            cv.to_csv(cv_path, index=False)
            source_strata(temporary)
    info = dict(
        rule='initial if both gates pass; otherwise first prespecified retry only after initial failure and both retry gates pass',
        prespecified_retry_order=['metric_v1'],
        selected_total=len(selected),
        selected_by_attempt={
            name: sum(choice == name for _, _, choice, _, _ in selected)
            for name in ('initial', 'metric_v1')
        },
        score_sources='relative symlinks to exact attempt-specific files',
        scorer_sha256=SCORER_HASH,
    )
    (temporary / 'selection_summary.json').write_text(
        json.dumps(info, indent=2) + '\n'
    )
    if selection_root.exists():
        selection_root.rename(previous)
    temporary.rename(selection_root)
    if previous.exists():
        shutil.rmtree(previous)
    return manifest


def watch_retries(args):
    """Score qualifying retries and maintain a separate passing-only view."""
    frame, eligibility, folds = load_panel(args.archive)
    indices = index_groups(frame, eligibility)
    initial_root, retry_root = args.initial_root, args.retry_root
    out = retry_root / 'score'
    selection_root = retry_root / 'selected'
    hash_cache = {}
    verified_retries = set()
    last_signature = None
    while True:
        gates = retry_gates(args.diagnostics)
        scored = 0
        for arm in LEVELS:
            for fold in FOLDS:
                initial = gates.get(('initial', arm, fold))
                retry = gates.get(('metric_v1', arm, fold))
                if not (definitively_failed(initial) and sampled_passes(retry)):
                    continue
                directory = retry_root / arm / fold
                metadata_path, posterior = (
                    directory / 'run.json',
                    directory / 'posterior.npz',
                )
                if not metadata_path.exists() or not posterior.exists():
                    continue
                meta = json.loads(metadata_path.read_text())
                original = initial_root / arm / fold
                if (
                    not (original / 'run.json').exists()
                    or not (original / 'posterior.npz').exists()
                ):
                    continue
                provenance_key = (
                    arm,
                    fold,
                    metadata_path.stat().st_mtime_ns,
                    (original / 'run.json').stat().st_mtime_ns,
                    (original / 'posterior.npz').stat().st_mtime_ns,
                    (original / 'posterior.npz').stat().st_size,
                )
                if provenance_key not in verified_retries:
                    verify_retry_metadata(arm, fold, meta, initial_root)
                    verified_retries.add(provenance_key)
                binding = score_binding(out, retry_root, arm, fold, hash_cache)
                if binding is not None:
                    continue
                print(f'Scoring eligible retry {arm}/{fold}', flush=True)
                score_one(
                    retry_root,
                    out,
                    arm,
                    fold,
                    frame,
                    eligibility,
                    folds,
                    indices,
                    args.batch,
                )
                scored += 1
        # A gate digest and score sidecars trigger selection updates; failed runs never enter it.
        files = [args.diagnostics]
        files += sorted((initial_root / 'score').glob('source_L*_*.json'))
        files += sorted(out.glob('source_L*_*.json')) if out.exists() else []
        signature = tuple(
            (str(p), p.stat().st_mtime_ns, p.stat().st_size)
            for p in files
            if p.exists()
        )
        if signature != last_signature or scored:
            manifest = update_selection(
                gates, initial_root, retry_root, selection_root, hash_cache
            )
            print(
                'Selected passing attempts:',
                sum(bool(x['selected_attempt']) for x in manifest),
                '/24;',
                'new retry scores:',
                scored,
                flush=True,
            )
            last_signature = signature
        if not args.watch:
            break
        time.sleep(args.poll_seconds)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        '--archive',
        type=Path,
        default=Path('eci_work/v11/ext/epoch_zip/benchmark_data.zip'),
    )
    parser.add_argument(
        '--fits', type=Path, default=Path('eci_work/likelihood_pilot')
    )
    parser.add_argument(
        '--out', type=Path, default=Path('eci_work/likelihood_pilot/score')
    )
    parser.add_argument('--arms', nargs='+', default=list(LEVELS))
    parser.add_argument(
        '--folds', nargs='+', default=list(FOLDS), choices=FOLDS
    )
    parser.add_argument('--batch', type=int, default=128)
    parser.add_argument('--legacy-domain', action='store_true')
    parser.add_argument('--self-test', action='store_true')
    parser.add_argument('--verify-adjusted', action='store_true')
    parser.add_argument('--verify-legacy', action='store_true')
    parser.add_argument('--summarize', action='store_true')
    parser.add_argument('--retry-watch', action='store_true')
    parser.add_argument('--initial-root', type=Path, default=INITIAL_ROOT)
    parser.add_argument('--retry-root', type=Path, default=RETRY_ROOT)
    parser.add_argument('--watch', action='store_true')
    parser.add_argument('--poll-seconds', type=int, default=30)
    parser.add_argument(
        '--diagnostics',
        type=Path,
        default=Path('eci_work/likelihood_pilot/diagnostics/run_summary.csv'),
    )
    args = parser.parse_args()
    if args.self_test:
        self_test()
        return
    if args.verify_adjusted:
        verify_adjusted(args.archive, args.initial_root, args.retry_root)
        return
    if args.verify_legacy:
        verify_legacy(args.out, args.archive)
        return
    if args.retry_watch:
        watch_retries(args)
        return
    if args.summarize:
        summarize(args.out, args.diagnostics)
        return
    frame, eligibility, folds = load_panel(args.archive)
    indices = index_groups(frame, eligibility)
    while True:
        pending = 0
        newly_scored = 0
        for arm in args.arms:
            if arm not in (('domain',) if args.legacy_domain else LEVELS):
                raise ValueError(f'Unknown arm {arm}')
            for fold in args.folds:
                directory = args.fits / arm / fold
                posterior = directory / 'posterior.npz'
                metadata_path = directory / 'run.json'
                if not (posterior.is_file() and metadata_path.is_file()):
                    pending += 1
                    if not args.watch:
                        print(f'Pending {arm}/{fold}', flush=True)
                    continue
                try:
                    metadata = json.loads(metadata_path.read_text())
                except json.JSONDecodeError:
                    if not args.watch:
                        raise
                    pending += 1
                    continue
                if arm == 'L1' and 'likelihood_evaluation' not in metadata:
                    pending += 1
                    continue
                source_path = args.out / f'source_{arm}_{fold}.json'
                rows_path = args.out / f'rows_{arm}_{fold}.csv'
                derived_path = args.out / f'derived_{arm}_{fold}.npz'
                if args.watch and all(
                    p.is_file() for p in (source_path, rows_path, derived_path)
                ):
                    source = json.loads(source_path.read_text())
                    if (
                        source['posterior'] == str(posterior.resolve())
                        and source['fit_metadata'] == metadata
                        and source['scorer_sha256'] == SCORER_HASH
                    ):
                        continue
                score_one(
                    args.fits,
                    args.out,
                    arm,
                    fold,
                    frame,
                    eligibility,
                    folds,
                    indices,
                    args.batch,
                    args.legacy_domain,
                )
                newly_scored += 1
        if args.watch and newly_scored and not args.legacy_domain:
            summarize(args.out, args.diagnostics)
        if not args.watch or not pending:
            break
        print(f'Waiting for {pending} fits', flush=True)
        time.sleep(args.poll_seconds)


if __name__ == '__main__':
    main()
