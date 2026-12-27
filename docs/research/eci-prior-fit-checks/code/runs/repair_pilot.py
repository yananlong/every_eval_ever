"""Exploratory structural repairs on the frozen November ECI panel.

Run from the repo root with the original ZIP, NumPyro and the audit environment.
The historical W4 folds test interpolation. They share the panel used for
diagnosis, so they cannot serve as independent confirmation of a repair.
"""

import argparse
import hashlib
import json
import time
from pathlib import Path

import jax
import jax.numpy as jnp
import numpy as np
import numpyro as npy
import numpyro.distributions as dist
import pandas as pd
from lib import data
from lib import ppc_checks as ppc
from numpyro.infer import MCMC, NUTS, init_to_median

RESULTS = Path(__file__).resolve().parents[2] / 'results'
W4 = RESULTS / 'W/W4'
TAX = RESULTS / 'TAX/combined_eci_map.csv'
ZIP_HASH = '9d728f9f8635069812530a157aef7a6cec935fffc93f33d3031bad5c6888b1d5'
ARMS = ('scalar', 'domain', 'testlet', 'curved', 'combined')
# December EvalGap testlet assignments. A shared label is a covariance hypothesis.
GROUPS = (
    ('ARC-AGI', 'ARC-AGI-2'),
    ('WeirdML', 'WeirdML v3'),
    ('OSWorld', 'OSWorld 2.0'),
    ('CL-bench', 'CL-bench Life'),
    ('DTBench', 'LMCA'),
    ('OTIS Mock AIME 2024-2025', 'MATH level 5'),
    ('ARC AI2', 'OpenBookQA'),
    ('HellaSwag', 'PIQA', 'Winogrande', 'TriviaQA', 'GSM8K'),
)


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load_panel(archive):
    if digest(archive) != ZIP_HASH:
        raise ValueError('Expected the November Epoch ZIP')
    frame = data.fit_input(archive)
    eligibility = ppc.Elig(frame, data.read_member(data.SCORES, archive))
    split = pd.read_csv(W4 / 'folds.csv')
    keys = ['model_id', 'benchmark_id']
    if not split[keys].equals(frame[keys]) or not np.array_equal(
        split.row, frame.index
    ):
        raise ValueError('W4 row keys disagree with the input panel')
    return frame, eligibility, split.fold.to_numpy()


def index_groups(frame, eligibility):
    taxonomy = pd.read_csv(TAX).set_index('benchmark').primary_domain
    domains = frame.benchmark.map(taxonomy)
    if domains.isna().any():
        raise ValueError('Incomplete taxonomy')
    eligible = ~domains.str.startswith(('Unclassified', 'No specific subject'))
    eligible &= domains.map(taxonomy.value_counts()) >= 2
    frontier = tuple(
        b for b in eligibility.bench_names if b.startswith('FrontierMath')
    )
    groups = (*GROUPS, frontier)
    membership = {b: i for i, group in enumerate(groups) for b in group}
    if len(frontier) != 4 or not membership.keys() <= set(frame.benchmark):
        raise ValueError('Testlet mapping disagrees with this vintage')
    testlets = frame.benchmark.map(membership)
    org = np.full(len(frame), -1)
    for cell, (_, rows) in enumerate(eligibility.cells):
        org[rows] = cell

    def by_model(labels):
        keys = frame.model_id + ':' + labels.astype('string')
        return pd.factorize(keys)[0]

    # Multi-test groups can support signed loadings. Fix the first loading
    # to one for orientation. Pairs share a single scale.
    free = [b for group in groups if len(group) > 2 for b in group[1:]]
    loadings = frame.benchmark.map({b: i for i, b in enumerate(free)})
    return {
        'dev': org,
        'domain': by_model(domains.where(eligible)),
        'testlet': by_model(testlets),
        'group': testlets.fillna(-1).to_numpy(int),
        'loading': loadings.fillna(-1).to_numpy(int),
    }


def model(arm, eligibility, indices, rows, observations=None):
    """A regularized scalar control and nested domain, testlet and curve effects."""

    def normal(name, size, scale=1.0, loc=0.0):
        return npy.sample(
            name, dist.Normal(loc, scale).expand([size]).to_event(1)
        )

    def effect(key, scale):
        codes = indices[key]
        z = normal(key, int(codes.max()) + 1)
        return jnp.append(z, 0.0)[codes[rows]] * scale

    bench = eligibility.bi[rows]
    count = eligibility.K
    general = normal('general', eligibility.M)
    x = general[eligibility.mi[rows]]
    if arm != 'scalar':
        x = x + effect('domain', npy.sample('domain_sd', dist.HalfNormal(0.5)))
    intercept = normal('intercept', count, 2.0)
    log_slope = normal('log_slope', count, 0.6)
    # Piecewise linear on the latent scale, with smooth transitions at the
    # three knots. The derivative is a convex combination of positive slopes.
    curve = x
    if arm in ('curved', 'combined'):
        shape = normal('shape', 4 * count, 0.35).reshape(count, 4)
        slopes = jnp.exp(shape - shape.mean(axis=1, keepdims=True))[bench]
        knots = jnp.array([-1.0, 0.0, 1.0])
        bends = (
            jax.nn.softplus(5 * (x[:, None] - knots))
            - jax.nn.softplus(-5 * knots)
        ) / 5
        curve = x * slopes[:, 0] + (bends * jnp.diff(slopes, axis=1)).sum(
            axis=1
        )
    eta = intercept[bench] + jnp.exp(log_slope[bench]) * curve
    eta += effect('dev', npy.sample('dev_sd', dist.HalfNormal(0.5)))
    if arm in ('testlet', 'combined'):
        group_sd = npy.sample(
            'testlet_sd',
            dist.HalfNormal(0.5).expand([len(GROUPS) + 1]).to_event(1),
        )
        loading = normal('loading', int(indices['loading'].max()) + 1, 0.8, 0.5)
        weight = jnp.append(loading, 1.0)[indices['loading'][rows]]
        sd = jnp.append(group_sd, 0.0)[indices['group'][rows]]
        eta += weight * effect('testlet', sd)
    mean = jnp.clip(jax.nn.sigmoid(eta), 1e-6, 1 - 1e-6)
    concentration = jnp.exp(
        normal('log_precision', count, 1.25, np.log(30.0))[bench]
    )
    if observations is None:
        return mean, concentration
    npy.sample(
        'observed',
        dist.Beta(mean * concentration, (1 - mean) * concentration),
        obs=observations,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('arm', choices=ARMS)
    parser.add_argument('fold', choices=['full', *map(str, range(5))])
    parser.add_argument(
        '--archive',
        type=Path,
        default=Path('eci_work/v11/ext/epoch_zip/benchmark_data.zip'),
    )
    parser.add_argument(
        '--out', type=Path, default=Path('eci_work/repair_pilot')
    )
    parser.add_argument('--draws', type=int, default=1000)
    parser.add_argument('--warmup', type=int, default=1000)
    parser.add_argument('--accept', type=float, default=0.95)
    parser.add_argument('--seed', type=int, default=24122026)
    args = parser.parse_args()
    npy.enable_x64()
    npy.set_host_device_count(4)
    start = time.monotonic()
    frame, eligibility, folds = load_panel(args.archive)
    indices = index_groups(frame, eligibility)
    rows = (
        np.arange(len(frame))
        if args.fold == 'full'
        else np.flatnonzero(folds != int(args.fold))
    )
    observations = frame.performance.to_numpy().clip(ppc.EPS, 1 - ppc.EPS)
    seed = args.seed + (5 if args.fold == 'full' else int(args.fold))
    directory = args.out / args.arm / args.fold
    directory.mkdir(parents=True, exist_ok=True)
    if (directory / 'run.json').exists():
        raise FileExistsError(
            'Choose another --out to preserve previous attempts'
        )

    def fit_model():
        model(args.arm, eligibility, indices, rows, observations[rows])

    sampler = NUTS(
        fit_model,
        target_accept_prob=args.accept,
        init_strategy=init_to_median(num_samples=7),
    )
    fit = MCMC(
        sampler,
        num_chains=4,
        num_warmup=args.warmup,
        num_samples=args.draws,
        progress_bar=False,
    )
    print(args.arm, args.fold, len(rows), jax.devices(), flush=True)
    fit.run(jax.random.key(seed), extra_fields=('num_steps', 'accept_prob'))
    extras = fit.get_extra_fields(group_by_chain=True)
    samples = fit.get_samples(group_by_chain=True)
    details = dict(
        arm=args.arm,
        fold=args.fold,
        seed=seed,
        warmup=args.warmup,
        draws=args.draws,
        target_accept=args.accept,
        numpyro=npy.__version__,
        jax=jax.__version__,
        hashes={
            str(path): digest(path)
            for path in [args.archive, TAX, W4 / 'folds.csv', __file__]
        },
        training_rows=len(rows),
        divergences=int(extras['diverging'].sum()),
        depth_hits=int((extras['num_steps'] >= 1023).sum()),
        steps=float(extras['num_steps'].mean()),
        acceptance=float(extras['accept_prob'].mean()),
        seconds=time.monotonic() - start,
    )
    np.savez(directory / 'posterior.npz', **samples)
    (directory / 'run.json').write_text(json.dumps(details, indent=2) + '\n')
    print(details, flush=True)


if __name__ == '__main__':
    main()
