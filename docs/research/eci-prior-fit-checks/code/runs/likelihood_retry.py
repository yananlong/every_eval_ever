"""Refit one arm and training mask with a fixed pilot-derived HMC metric."""

import argparse
import json
import os
import time
from pathlib import Path

import jax
import jax.numpy as jnp
import numpy as np
import numpyro as npy
from lib import ppc_checks as ppc
from likelihood_fit import LEVELS, RUNS, likelihood_model
from likelihood_fit_l1 import model as split_model
from numpyro.infer import MCMC, NUTS
from repair_pilot import TAX, W4, digest, index_groups, load_panel

PILOT = Path('eci_work/likelihood_pilot')
RETRY = Path('eci_work/likelihood_pilot_retries/metric_v1')
BLOCK = ('general', 'intercept', 'log_slope', 'dev_sd', 'domain_sd')
SHRINK = 0.01


def metric_and_start(path):
    """Build a block covariance in NumPyro unconstrained site order."""
    with np.load(path) as data:
        latent = {
            k: np.log(data[k]) if k.endswith('_sd') else data[k]
            for k in data.files
        }
    if not all(
        v.shape[:2] == (4, 2000) and np.isfinite(v).all()
        for v in latent.values()
    ):
        raise ValueError('Invalid initial posterior')
    flat = {k: v.reshape(8000, -1) for k, v in latent.items()}
    remainder = tuple(sorted(set(latent) - set(BLOCK)))
    covariance = np.cov(
        np.concatenate([flat[k] for k in BLOCK], axis=1), rowvar=False
    )
    covariance = (1 - SHRINK) * covariance + SHRINK * np.diag(
        np.diag(covariance)
    )
    np.linalg.cholesky(covariance)
    diag = np.concatenate([flat[k].var(axis=0, ddof=1) for k in remainder])
    if not np.all(diag > 0):
        raise ValueError('Nonpositive residual variance')
    metric = {BLOCK: jnp.asarray(covariance), remainder: jnp.asarray(diag)}
    return metric, {k: jnp.asarray(v[:, -1]) for k, v in latent.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('level', choices=LEVELS)
    parser.add_argument('fold', choices=['full', *map(str, range(5))])
    parser.add_argument('--smoke', action='store_true')
    args = parser.parse_args()
    npy.enable_x64()
    npy.set_host_device_count(4)
    level, fold = args.level, args.fold
    original = PILOT / level / fold
    out = RETRY / level / fold
    if not args.smoke:
        out.mkdir(parents=True, exist_ok=False)
    meta = json.loads((original / 'run.json').read_text())
    assert (meta['arm'], str(meta['fold'])) == (level, fold)
    archive = Path('eci_work/v11/ext/epoch_zip/benchmark_data.zip')
    paths = [
        archive,
        TAX,
        W4 / 'folds.csv',
        RUNS / 'repair_pilot.py',
        RUNS / 'likelihood_fit.py',
    ]
    if level != 'L0':
        paths.append(RUNS / 'likelihood_kernel.py')
    if level == 'L1':
        paths.append(RUNS / 'likelihood_fit_l1.py')
    hashes = {str(p): digest(p) for p in paths}
    if not set(hashes.values()).issubset(meta['hashes'].values()):
        raise ValueError('Pilot source or data changed')
    hashes[str(Path(__file__).resolve())] = digest(__file__)
    frame, eligibility, folds = load_panel(archive)
    indices = index_groups(frame, eligibility)
    rows = (
        np.arange(len(frame))
        if fold == 'full'
        else np.flatnonzero(folds != int(fold))
    )
    assert len(rows) == meta['training_rows']
    y = frame.performance.to_numpy()[rows].clip(ppc.EPS, 1 - ppc.EPS)
    model = split_model if level == 'L1' else likelihood_model

    def target():
        model(level, eligibility, indices, rows, y)

    metric, init = metric_and_start(original / 'posterior.npz')
    seed = meta['seed'] + (10000 if args.smoke else 20000)
    warmup, draws = (35, 20) if args.smoke else (750, 2000)
    depth = 12
    sampler = NUTS(
        target,
        target_accept_prob=0.99,
        max_tree_depth=depth,
        inverse_mass_matrix=metric,
        dense_mass=[BLOCK],
        adapt_mass_matrix=False,
        adapt_step_size=True,
        step_size=0.05,
    )
    fit = MCMC(
        sampler,
        num_chains=4,
        num_warmup=warmup,
        num_samples=draws,
        progress_bar=False,
    )
    start = time.monotonic()
    print(level, fold, jax.devices(), warmup, draws, flush=True)
    fit.run(
        jax.random.key(seed),
        init_params=init,
        extra_fields=('num_steps', 'accept_prob'),
    )
    extras = fit.get_extra_fields(group_by_chain=True)
    samples = fit.get_samples(group_by_chain=True)
    assert set(samples) == set(init) and all(
        np.isfinite(v).all() for v in samples.values()
    )
    for k, v in metric.items():
        np.testing.assert_allclose(
            fit.last_state.adapt_state.inverse_mass_matrix[k],
            np.broadcast_to(v, (4, *v.shape)),
        )
    meta.update(
        seed=seed,
        hashes=hashes,
        warmup=warmup,
        draws=draws,
        max_tree_depth=depth,
        numpyro=npy.__version__,
        jax=jax.__version__,
        mass_block=list(BLOCK),
        target_accept=0.99,
        metric_diagonal_shrinkage=SHRINK,
        adapt_mass_matrix=False,
        initialization='last unconstrained draw per pilot chain',
        initial_step_size=0.05,
        pilot_run_sha256=digest(original / 'run.json'),
        pilot_posterior_sha256=digest(original / 'posterior.npz'),
        divergences=int(extras['diverging'].sum()),
        depth_hits=int((extras['num_steps'] >= 2**depth - 1).sum()),
        steps=float(extras['num_steps'].mean()),
        max_steps=int(extras['num_steps'].max()),
        acceptance=float(extras['accept_prob'].mean()),
        seconds=time.monotonic() - start,
    )
    print(
        {
            k: meta[k]
            for k in [
                'steps',
                'max_steps',
                'acceptance',
                'divergences',
                'depth_hits',
                'seconds',
            ]
        },
        flush=True,
    )
    if not args.smoke:
        with (out / 'posterior.tmp').open('wb') as handle:
            np.savez(handle, **samples)
        os.replace(out / 'posterior.tmp', out / 'posterior.npz')
        (out / 'run.tmp').write_text(json.dumps(meta, indent=2) + '\n')
        os.replace(out / 'run.tmp', out / 'run.json')


if __name__ == '__main__':
    main()
