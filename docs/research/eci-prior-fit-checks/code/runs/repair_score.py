"""Score completed November ECI repair fits on the frozen full panel and W4 folds."""

import argparse
import itertools
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import jax
import numpy as np
import pandas as pd
import xarray as xr
from lib import ppc_checks as ppc
from numpyro import handlers
from repair_pilot import ARMS, TAX, W4, digest, index_groups, load_panel, model
from scipy.special import betainc, betaln, logsumexp

ARCHIVE_ROOT = Path('eci_work/v11')
FIT_ROOT = Path('eci_work/repair_pilot')
F0_SITES = ('capability', 'difficulty', 'slope', 'sigma')
F0_ARCHIVE = ARCHIVE_ROOT / 'runs/W'


def repair_posterior(roots, arm, fold, n_train, hashes, n_thin=None):
    candidates = [root / arm / fold for root in roots]
    directory = next(
        (
            d
            for d in candidates
            if (d / 'run.json').is_file() and (d / 'posterior.npz').is_file()
        ),
        None,
    )
    if directory is None:
        print(f'Skip incomplete {arm}/{fold}', flush=True)
        return None, None
    done = directory / 'run.json'
    path = directory / 'posterior.npz'
    info = json.loads(done.read_text())
    if (info['arm'], str(info['fold']), info['training_rows']) != (
        arm,
        fold,
        n_train,
    ):
        raise ValueError(f'Unexpected training split at {done}')
    if sorted(info['hashes'].values()) != hashes:
        raise ValueError(f'Unexpected input or model hash at {done}')
    with np.load(path) as arrays:
        samples = {name: arrays[name] for name in arrays.files}
    if any(v.shape[:2] != (4, info['draws']) for v in samples.values()):
        raise ValueError(f'Unexpected posterior shape at {path}')
    if n_thin is not None:
        per_chain = n_thin // 4
        if info['draws'] < per_chain:
            print(f'Skip {directory}: fewer than {n_thin} draws', flush=True)
            return None, None
        draw = np.linspace(0, info['draws'] - 1, per_chain, dtype=int)
        samples = {name: v[:, draw] for name, v in samples.items()}
    pooled = {name: v.reshape(-1, *v.shape[2:]) for name, v in samples.items()}
    return pooled, str(path)


def f0_posterior(path, frame, thin=False):
    with xr.open_dataset(path, group='posterior') as post:
        names = frame.drop_duplicates('model_id').Model.to_list()
        benches = frame.drop_duplicates('benchmark_id').benchmark.to_list()
        ordered = post[list(F0_SITES)].sel(model=names, benchmark=benches)
        samples = {
            name: ordered[name]
            .stack(s=('chain', 'draw'))
            .transpose('s', ...)
            .to_numpy()
            for name in F0_SITES
        }
    return (
        {name: ppc.thin(v) for name, v in samples.items()} if thin else samples
    )


def predict(arm, posterior, eligibility, groups, rows):
    if arm == 'F0':
        eta = posterior['slope'][:, eligibility.bi[rows]] * (
            posterior['capability'][:, eligibility.mi[rows]]
            - posterior['difficulty'][:, eligibility.bi[rows]]
        )
        mu = np.clip(
            1 / (1 + np.exp(-np.clip(eta, -700, 700))),
            ppc.MU_EPS,
            1 - ppc.MU_EPS,
        )
        kap = (1 / (4 * posterior['sigma'] ** 2) - 1)[:, eligibility.bi[rows]]
    else:

        def one(draw):
            with handlers.substitute(data=draw):
                return model(arm, eligibility, groups, rows)

        mu, kap = map(np.asarray, jax.jit(jax.vmap(one))(posterior))
    if not (
        np.isfinite(mu).all() and np.isfinite(kap).all() and (kap > 0).all()
    ):
        raise ValueError(f'Invalid beta mixture for {arm}')
    return mu, kap


def full_panel(arm, posterior, eligibility, groups, y, domains, named_pairs):
    rows = np.arange(len(y))
    mu, kap = predict(arm, posterior, eligibility, groups, rows)
    general = posterior['capability' if arm == 'F0' else 'general'].mean(0)
    a, b = mu * kap, (1 - mu) * kap
    rq = {
        'mubar': mu.mean(0),
        'v': (mu * (1 - mu) / (kap + 1)).mean(0) + mu.var(0),
        'chat': general,
        'p0': betainc(a, b, ppc.EPS).mean(0),
        'p1': (1 - betainc(a, b, 1 - ppc.EPS)).mean(0),
    }
    scores, components, _ = ppc.stats(y, rq, eligibility)
    z = (y - rq['mubar']) / np.sqrt(rq['v'])
    ability = general[eligibility.mi]
    if 'domain' in posterior:
        offset = (posterior['domain'] * posterior['domain_sd'][:, None]).mean(0)
        ability = ability + np.append(offset, 0.0)[groups['domain']]

    benchmarks = []
    for j, bench in enumerate(eligibility.t1_bench):
        rows = eligibility.rows_of_bench[bench]
        ordered = rows[np.argsort(ability[rows], kind='stable')]
        q_domain = sum(
            len(bin_rows) * z[bin_rows].mean() ** 2
            for bin_rows in np.array_split(ordered, 4)
        )
        name = eligibility.bench_names[bench]
        benchmarks.append(
            dict(
                arm=arm,
                benchmark=name,
                domain=domains[name],
                n=len(rows),
                q_general=components['Qb'][j],
                q_domain=q_domain,
            )
        )

    pairs = []
    for j, (a, b, ra, rb) in enumerate(eligibility.pairs):
        name_a, name_b = (eligibility.bench_names[k] for k in (a, b))
        group = groups['group'][ra[0]]
        same_testlet = group >= 0 and group == groups['group'][rb[0]]
        same_domain = (
            groups['domain'][ra[0]] >= 0 and domains[name_a] == domains[name_b]
        )
        category = (
            'same_testlet'
            if same_testlet
            else ('other_same_domain' if same_domain else 'cross_domain')
        )
        pairs.append(
            dict(
                arm=arm,
                benchmark_a=name_a,
                benchmark_b=name_b,
                n_shared=len(ra),
                category=category,
                same_domain=same_domain,
                named=same_testlet
                or frozenset((name_a, name_b)) in named_pairs,
                signed_r=np.corrcoef(z[ra], z[rb])[0, 1],
                q=components['q'][j],
            )
        )
    benchmark_table, pair_table = pd.DataFrame(benchmarks), pd.DataFrame(pairs)
    summary = dict(arm=arm, draws=len(mu), **scores)
    summary['T1_domain'] = benchmark_table.q_domain.mean()
    for category, table in pair_table.groupby('category'):
        summary[f'T2_{category}'] = table.q.mean()
        summary[f'n_{category}'] = len(table)
    return summary, benchmark_table, pair_table


def fold_scores(arm, frame, fold, targets, y, mu, kap):
    rows = targets.row.to_numpy()
    obs = y[rows]
    a, b = mu * kap, (1 - mu) * kap
    lp = (a - 1) * np.log(obs) + (b - 1) * np.log1p(-obs) - betaln(a, b)
    log_density = logsumexp(lp, axis=0) - np.log(len(lp))
    cdf = betainc(a, b, obs).mean(0)
    # Coverage uses the mixture CDF. Interval endpoints use Monte Carlo quantiles.
    replications = np.random.default_rng(20261113 + fold).beta(a, b)
    lo, hi = np.quantile(replications, [0.05, 0.95], axis=0)
    mean = mu.mean(0)
    return targets.assign(
        arm=arm,
        draws=len(mu),
        observed=frame.performance.to_numpy()[rows],
        clipped_y=obs,
        predictive_mean=mean,
        abs_error=np.abs(mean - obs),
        log_density=log_density,
        pit=cdf,
        covered=(cdf >= 0.05) & (cdf <= 0.95),
        mc_lower90=lo,
        mc_upper90=hi,
        mc_width90=hi - lo,
    )


def score_folds(
    arm, frame, eligibility, groups, targets, y, f0_ppc, roots, hashes
):
    pending = []
    with ThreadPoolExecutor(max_workers=5) as workers:
        for fold, heldout in targets.groupby('fold'):
            if arm == 'F0':
                source = f0_ppc / f'fold{fold}.nc'
                samples = f0_posterior(source, frame)
            else:
                samples, source = repair_posterior(
                    roots, arm, str(fold), len(frame) - len(heldout), hashes
                )
            if samples is None:
                continue
            mu, kap = predict(
                arm, samples, eligibility, groups, heldout.row.to_numpy()
            )
            job = workers.submit(
                fold_scores, arm, frame, fold, heldout, y, mu, kap
            )
            pending.append((fold, source, job))

    tables = []
    for fold, source, job in pending:
        scored = job.result()
        scored['posterior'] = str(source)
        if arm == 'F0':
            np.testing.assert_allclose(
                scored.log_density, scored.logdens_F0, rtol=1e-8, atol=1e-9
            )
            scored['log_density'] = scored.logdens_F0
        tables.append(scored)
        print(
            f'Scored {arm} fold {fold}: {len(scored)} rows × {scored.draws.iloc[0]} draws',
            flush=True,
        )
    return tables


def summarize_cv(rows):
    summaries, comparisons = [], []
    grouped = dict(tuple(rows.groupby('arm', sort=False)))
    for arm, table in grouped.items():
        for fold, part in [('all', table), *table.groupby('fold')]:
            summaries.append(
                dict(
                    arm=arm,
                    fold=fold,
                    n=len(part),
                    n_folds=part.fold.nunique(),
                    elpd=part.log_density.sum(),
                    mae=part.abs_error.mean(),
                    coverage90=part.covered.mean(),
                    mc_width90=part.mc_width90.mean(),
                    delta_elpd_F0=(part.log_density - part.logdens_F0).sum(),
                )
            )
    for a, b in itertools.combinations(grouped, 2):
        paired = grouped[a].merge(
            grouped[b][['row', 'fold', 'log_density']],
            on=['row', 'fold'],
            suffixes=('_a', '_b'),
            validate='one_to_one',
        )
        if paired.empty:
            continue
        difference = paired.log_density_a - paired.log_density_b
        by_model = difference.groupby(paired.model_id).sum()
        comparisons.append(
            dict(
                arm_a=a,
                arm_b=b,
                n=len(paired),
                n_folds=paired.fold.nunique(),
                delta_elpd_a_minus_b=difference.sum(),
                row_se=np.sqrt(len(difference)) * difference.std(),
                model_cluster_se=np.sqrt(len(by_model)) * by_model.std(),
            )
        )
    columns = (
        'arm_a',
        'arm_b',
        'n',
        'n_folds',
        'delta_elpd_a_minus_b',
        'row_se',
        'model_cluster_se',
    )
    return (
        pd.DataFrame(summaries),
        pd.DataFrame.from_records(comparisons, columns=columns),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        '--archive',
        type=Path,
        default=ARCHIVE_ROOT / 'ext/epoch_zip/benchmark_data.zip',
    )
    parser.add_argument('--f0-root', type=Path, default=F0_ARCHIVE)
    parser.add_argument(
        '--fits',
        type=Path,
        action='append',
        help=f'Fit root, repeat in order of preference. Default: {FIT_ROOT}.',
    )
    parser.add_argument('--out', type=Path, default=FIT_ROOT / 'score')
    args = parser.parse_args()
    jax.config.update('jax_enable_x64', True)
    frame, eligibility, folds = load_panel(args.archive)
    roots = args.fits or [FIT_ROOT]
    hashes = sorted(
        digest(path)
        for path in (
            args.archive,
            TAX,
            W4 / 'folds.csv',
            Path(__file__).with_name('repair_pilot.py'),
        )
    )
    groups = index_groups(frame, eligibility)
    y = frame.performance.to_numpy().clip(ppc.EPS, 1 - ppc.EPS)
    f0_ppc = args.f0_root / 'W4'
    reference = json.loads((f0_ppc / 'ppc.json').read_text())['W4b'][
        'T_observed'
    ]
    localisation = json.loads((f0_ppc / 'localisation.json').read_text())
    named_pairs = {
        frozenset((p['a'], p['b'])) for p in localisation['T2_top_pairs']
    }
    domains = pd.read_csv(TAX).set_index('benchmark').primary_domain
    targets = (
        frame[['model_id', 'benchmark_id', 'benchmark']]
        .assign(row=np.arange(len(frame)), fold=folds)
        .query('fold >= 0')
    )
    baseline = pd.read_csv(
        f0_ppc / 'fold_logdens_F0.csv', float_precision='round_trip'
    )
    targets = targets.merge(
        baseline, on=['row', 'fold'], how='outer', validate='one_to_one'
    )
    if len(targets) != 2704 or targets.isna().any().any():
        raise ValueError('Archived F0 and W4 target keys disagree')

    summaries, benchmarks, pairs, cv = [], [], [], []
    for arm in ('F0', *ARMS):
        if arm == 'F0':
            source = args.f0_root / 'W2/seed12345.nc'
            full = f0_posterior(source, frame, thin=True)
        else:
            full, source = repair_posterior(
                roots, arm, 'full', len(frame), hashes, ppc.N_DRAWS
            )
        if full is not None:
            summary, bench, pair = full_panel(
                arm, full, eligibility, groups, y, domains, named_pairs
            )
            for name, archived in reference.items():
                summary[f'delta_{name}_F0'] = summary[name] - archived
            summary['posterior'] = str(source)
            if arm == 'F0':
                np.testing.assert_allclose(
                    [summary[k] for k in reference],
                    list(reference.values()),
                    rtol=1e-8,
                    atol=1e-10,
                )
            summaries.append(summary)
            benchmarks.append(bench)
            pairs.append(pair)
            print(f'Scored {arm} full: {ppc.N_DRAWS} draws', flush=True)

        cv.extend(
            score_folds(
                arm,
                frame,
                eligibility,
                groups,
                targets,
                y,
                f0_ppc,
                roots,
                hashes,
            )
        )

    args.out.mkdir(parents=True, exist_ok=True)
    full_benchmarks = pd.concat(benchmarks, ignore_index=True)
    full_pairs = pd.concat(pairs, ignore_index=True)
    cv_rows = pd.concat(cv, ignore_index=True)
    cv_summary, cv_paired = summarize_cv(cv_rows)
    for name, table in {
        'ppc_summary': pd.DataFrame(summaries),
        'ppc_benchmarks': full_benchmarks,
        'ppc_pairs': full_pairs,
        'ppc_named_pairs': full_pairs.loc[full_pairs.named],
        'cv_rows': cv_rows,
        'cv_summary': cv_summary,
        'cv_paired': cv_paired,
    }.items():
        table.to_csv(args.out / f'{name}.csv', index=False)
    print(f'Wrote scoring tables to {args.out}', flush=True)


if __name__ == '__main__':
    main()
