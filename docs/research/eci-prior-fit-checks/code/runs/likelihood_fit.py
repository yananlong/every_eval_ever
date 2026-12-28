"""Fit controlled endpoint-likelihood variants to the frozen November panel."""

import argparse
import json
import os
import time
from pathlib import Path

import jax
import jax.numpy as jnp
import numpy as np
import numpyro as npy
import numpyro.distributions as dist
from lib import ppc_checks as ppc
from numpyro.infer import MCMC, NUTS, init_to_median
from repair_pilot import TAX, W4, digest, index_groups, load_panel, model

LEVELS = ('L0', 'L1', 'L2', 'L3')
RUNS = Path(__file__).resolve().parent


def likelihood_model(level, eligibility, indices, rows, observations):
    """Use the domain control with one specified endpoint likelihood."""
    mu, kappa = model('domain', eligibility, indices, rows)
    if level == 'L0':
        npy.sample(
            'observed',
            dist.Beta(mu * kappa, (1 - mu) * kappa),
            obs=jnp.clip(observations, ppc.EPS, 1 - ppc.EPS),
        )
        return
    from likelihood_kernel import log_likelihood

    delta0 = delta1 = 0.0
    if level in ('L2', 'L3'):
        delta0 = npy.sample('delta0_global', dist.Normal(0, 0.35))
        delta1 = npy.sample('delta1_global', dist.Normal(0, 0.35))
    if level == 'L3':
        sd0 = npy.sample('delta0_sd', dist.HalfNormal(0.5))
        sd1 = npy.sample('delta1_sd', dist.HalfNormal(0.5))
        z0 = npy.sample(
            'delta0_z', dist.Normal(0, 1).expand([eligibility.K]).to_event(1)
        )
        z1 = npy.sample(
            'delta1_z', dist.Normal(0, 1).expand([eligibility.K]).to_event(1)
        )
        delta0 = delta0 + sd0 * z0[eligibility.bi[rows]]
        delta1 = delta1 + sd1 * z1[eligibility.bi[rows]]
    npy.factor(
        'observed',
        log_likelihood(
            level, observations, mu, kappa, delta0, delta1, ppc.EPS
        ).sum(),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('level', choices=LEVELS)
    parser.add_argument('fold', choices=['full', *map(str, range(5))])
    parser.add_argument(
        '--archive',
        type=Path,
        default=Path('eci_work/v11/ext/epoch_zip/benchmark_data.zip'),
    )
    parser.add_argument(
        '--out', type=Path, default=Path('eci_work/likelihood_pilot')
    )
    parser.add_argument('--draws', type=int, default=2000)
    parser.add_argument('--warmup', type=int, default=1500)
    parser.add_argument('--accept', type=float, default=0.99)
    parser.add_argument('--max-depth', type=int, default=10)
    parser.add_argument('--seed', type=int, default=26122026)
    parser.add_argument(
        '--mass', choices=('dense', 'diagonal'), default='dense'
    )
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
    observations = frame.performance.to_numpy()[rows].clip(ppc.EPS, 1 - ppc.EPS)
    seed = (
        args.seed
        + 100 * LEVELS.index(args.level)
        + (5 if args.fold == 'full' else int(args.fold))
    )
    directory = args.out / args.level / args.fold
    directory.mkdir(parents=True, exist_ok=True)
    if any(
        (directory / name).exists()
        for name in ('run.json', 'posterior.npz', 'posterior.tmp')
    ):
        raise FileExistsError(
            'Choose another --out to preserve previous attempts'
        )

    def fit_model():
        likelihood_model(args.level, eligibility, indices, rows, observations)

    block = (
        [('general', 'intercept', 'log_slope')]
        if args.mass == 'dense'
        else False
    )
    sampler = NUTS(
        fit_model,
        target_accept_prob=args.accept,
        init_strategy=init_to_median(num_samples=7),
        dense_mass=block,
        max_tree_depth=args.max_depth,
    )
    fit = MCMC(
        sampler,
        num_chains=4,
        num_warmup=args.warmup,
        num_samples=args.draws,
        progress_bar=False,
    )
    print(args.level, args.fold, len(rows), jax.devices(), flush=True)
    fit.run(jax.random.key(seed), extra_fields=('num_steps', 'accept_prob'))
    extras = fit.get_extra_fields(group_by_chain=True)
    samples = fit.get_samples(group_by_chain=True)
    source_paths = [
        args.archive,
        TAX,
        W4 / 'folds.csv',
        RUNS / 'repair_pilot.py',
        Path(__file__),
    ]
    if args.level != 'L0':
        source_paths.append(RUNS / 'likelihood_kernel.py')
    details = dict(
        arm=args.level,
        level=args.level,
        structural_control='domain',
        fold=args.fold,
        seed=seed,
        warmup=args.warmup,
        draws=args.draws,
        chains=4,
        target_accept=args.accept,
        max_tree_depth=args.max_depth,
        mass=args.mass,
        mass_block=['general', 'intercept', 'log_slope']
        if args.mass == 'dense'
        else [],
        numpyro=npy.__version__,
        jax=jax.__version__,
        hashes={str(path): digest(path) for path in source_paths},
        training_rows=len(rows),
        panel_rows=len(frame),
        model_labels=frame.drop_duplicates('model_id').Model.to_list(),
        benchmark_labels=eligibility.bench_names,
        divergences=int(extras['diverging'].sum()),
        depth_hits=int((extras['num_steps'] >= 2**args.max_depth - 1).sum()),
        steps=float(extras['num_steps'].mean()),
        max_steps=int(extras['num_steps'].max()),
        acceptance=float(extras['accept_prob'].mean()),
        seconds=time.monotonic() - start,
    )
    with (directory / 'posterior.tmp').open('wb') as handle:
        np.savez(handle, **samples)
    os.replace(directory / 'posterior.tmp', directory / 'posterior.npz')
    (directory / 'run.json').write_text(json.dumps(details, indent=2) + '\n')
    print(details, flush=True)


if __name__ == '__main__':
    main()
