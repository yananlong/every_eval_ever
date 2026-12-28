"""Fit and score one structural arm on one frozen L3 training mask."""

import argparse
import hashlib
import io
import json
import os
import sys
import time
from pathlib import Path

import jax
import jax.numpy as jnp
import numpy as np
import numpyro as npy
import pandas as pd
from scipy.special import expit

import likelihood_diagnostics as ld
import likelihood_score as ls
from lib import ppc_checks as ppc
from likelihood_retry import BLOCK, SHRINK, metric_and_start
from numpyro.infer import MCMC, NUTS
from repair_pilot import TAX, W4, digest, load_panel
from structural_model import (ARMS, CURVE_BOUND, CURVE_RAW_SD, LOADING_SD,
                              TESTLET_SD, indices_for, model)


OUT = Path('eci_work/structural_repairs')
SELECTED = Path('eci_work/likelihood_pilot_retries/metric_v1/selected')
ARCHIVE = Path('eci_work/v11/ext/epoch_zip/benchmark_data.zip')


def atomic_json(path, data):
    temp = path.with_suffix('.tmp')
    temp.write_text(json.dumps(data, indent=2, allow_nan=False) + '\n')
    os.replace(temp, path)


def get_selected(fold):
    manifest = pd.read_csv(SELECTED / 'selection_manifest.csv', dtype={'fold': str})
    record = manifest[(manifest.arm == 'L3') & (manifest.fold == fold)].iloc[0]
    path = Path(record.posterior)
    if digest(path) != record.posterior_sha256:
        raise ValueError('Selected control posterior hash mismatch')
    return path, record.posterior_sha256


def setup_metric(arm, elig, indices, control, seed):
    base, initial = metric_and_start(control)
    rng = np.random.default_rng(seed)
    variances = {}
    if arm in ('curve', 'combined'):
        for name in ('curve_even', 'curve_odd'):
            initial[name] = jnp.asarray(rng.normal(0, .025, size=(4, elig.K)))
            variances[name] = np.full(elig.K, CURVE_RAW_SD**2)
    if arm in ('testlet', 'combined'):
        n = int(indices['testlet'].max()) + 1
        k = len(indices['signed_loading_names'])
        initial['testlet'] = jnp.asarray(rng.normal(0, .1, size=(4, n)))
        initial['testlet_loading'] = jnp.asarray(rng.normal(0, .2, size=(4, k)))
        initial['testlet_sd'] = jnp.log(jnp.asarray([.20, .23, .26, .29]))
        variances.update(testlet=np.ones(n), testlet_loading=np.full(k, LOADING_SD**2),
                         testlet_sd=np.ones(1))
    old_rest = next(key for key in base if key != BLOCK)
    diag = np.asarray(base[old_rest])
    by_site = {}
    cursor = 0
    for name in old_rest:
        size = int(np.prod(np.shape(initial[name])[1:], dtype=int))
        by_site[name] = diag[cursor:cursor + size]
        cursor += size
    assert cursor == len(diag)
    by_site.update(variances)
    rest = tuple(sorted(by_site))
    metric = {BLOCK: base[BLOCK], rest: jnp.asarray(np.concatenate([by_site[k] for k in rest]))}
    return metric, initial


def predict(samples, eligibility, indices, rows, arm):
    bi, mi = eligibility.bi[rows], eligibility.mi[rows]
    def access(name, ix):
        return np.pad(samples[name], ((0, 0), (0, 1)))[:, ix]
    x = samples['general'][:, mi] + samples['domain_sd'][:, None] * access('domain', indices['domain'][rows])
    if arm in ('curve', 'combined'):
        even = np.tanh(samples['curve_even'][:, bi])
        odd = np.tanh(samples['curve_odd'][:, bi])
        x = x + CURVE_BOUND * (even * (2 * (np.logaddexp(0, x) - np.log(2)) - x)
                               + odd * (x - 2 * np.tanh(x / 2)))
    eta = samples['intercept'][:, bi] + np.exp(samples['log_slope'][:, bi]) * x
    eta += samples['dev_sd'][:, None] * access('dev', indices['dev'][rows])
    if arm in ('testlet', 'combined'):
        weights = np.pad(samples['testlet_loading'], ((0, 0), (0, 1)), constant_values=1)[:, indices['signed_loading'][rows]]
        eta += samples['testlet_sd'][:, None] * weights * access('testlet', indices['testlet'][rows])
    mu = np.clip(expit(eta), ppc.MU_EPS, 1 - ppc.MU_EPS)
    kap = np.exp(samples['log_precision'][:, bi])
    d0 = samples['delta0_global'][:, None] + samples['delta0_sd'][:, None] * samples['delta0_z'][:, bi]
    d1 = samples['delta1_global'][:, None] + samples['delta1_sd'][:, None] * samples['delta1_z'][:, bi]
    return mu, kap, d0, d1


def diagnostics(samples, arm, fold, extras, directory):
    effective = ld.effective_samples(samples, 'L3')
    if arm in ('curve', 'combined'):
        effective['curve_even_coefficient'] = CURVE_BOUND * np.tanh(samples['curve_even'])
        effective['curve_odd_coefficient'] = CURVE_BOUND * np.tanh(samples['curve_odd'])
    if arm in ('testlet', 'combined'):
        effective['testlet_effect'] = samples['testlet'] * samples['testlet_sd'][..., None]
        effective['testlet_covariance'] = samples['testlet_loading'] * samples['testlet_sd'][..., None] ** 2
    summaries = []
    for label, data in [('sampled', samples), ('effective', effective)]:
        summary, variables, coordinates = ld.statistics(data, arm, fold, 'first', label)
        pd.DataFrame(variables).to_csv(directory / f'diagnostics_{label}_variables.csv', index=False)
        pd.DataFrame(coordinates).to_csv(directory / f'diagnostics_{label}_coordinates.csv', index=False)
        summaries.append(summary)
    passed = all(s['failed_coordinates'] == 0 and not s['metric_errors'] for s in summaries)
    passed &= extras['divergences'] == 0 and extras['depth_hits'] == 0
    return summaries, bool(passed)


def score(samples, arm, fold, frame, elig, folds, indices, directory, info, posterior):
    ls.read_samples = lambda *args, **kwargs: (samples, info, posterior)
    ls.predict = lambda s, e, i, r, level: predict(s, e, i, r, arm)
    original = np.savez_compressed
    def compact(path, **arrays):
        for key in ('expected_score_model_domain', 'expected_score_model_overall'):
            if key in arrays:
                values = arrays.pop(key)
                arrays[key + '_mean'] = values.mean(axis=(0, 1))
                arrays[key + '_chain_mean'] = values.mean(axis=1)
        original(path, **arrays)
    np.savez_compressed = compact
    try:
        ls.score_one(directory, directory, arm, fold, frame, elig, folds, indices, batch=48)
    finally:
        np.savez_compressed = original
    derived = directory / f'derived_{arm}_{fold}.npz'
    with np.load(derived) as a:
        pred = {name: a[name] for name in ld.PREDICTIVE_REQUIRED}
    summary, variables, coordinates = ld.statistics(pred, arm, fold, 'first', 'predictive')
    pd.DataFrame(variables).to_csv(directory / 'diagnostics_predictive_variables.csv', index=False)
    pd.DataFrame(coordinates).to_csv(directory / 'diagnostics_predictive_coordinates.csv', index=False)
    return summary


def array_hash(samples):
    checksum = hashlib.sha256()
    for k in sorted(samples):
        checksum.update(k.encode())
        checksum.update(samples[k].tobytes())
    return checksum.hexdigest()


def finish(samples, args, frame, elig, folds, indices, directory, meta, start):
    summaries, sampled_passed = diagnostics(samples, args.arm, args.fold, meta, directory)
    meta.update(status='scoring', sampled_gate_passed=sampled_passed,
                sampled_diagnostics=summaries)
    atomic_json(directory / 'status.json', meta)
    print('SAMPLED GATE', sampled_passed, json.dumps(summaries), flush=True)
    pred = score(samples, args.arm, args.fold, frame, elig, folds, indices, directory, meta,
                 directory / 'posterior.npz')
    pred_passed = pred['failed_coordinates'] == 0 and not pred['metric_errors']
    meta.update(status='complete', predictive_diagnostics=pred,
                predictive_gate_passed=bool(pred_passed),
                passed=bool(sampled_passed and pred_passed),
                finishing_seconds=time.monotonic()-start)
    atomic_json(directory / 'status.json', meta)
    print('COMPLETE', 'passed', meta['passed'], 'predictive', json.dumps(pred), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('arm', choices=ARMS)
    parser.add_argument('fold', choices=['full', *map(str, range(5))])
    parser.add_argument('--smoke', action='store_true')
    parser.add_argument('--stream-full', action='store_true',
                        help='Stream a full precision NPZ checkpoint on stdout; logs go to stderr')
    parser.add_argument('--resume-stream', action='store_true',
                        help='Restore a complete streamed NPZ checkpoint from stdin')
    args = parser.parse_args()
    if args.stream_full and args.resume_stream:
        parser.error('Use only one streaming mode')
    binary_stdout = sys.stdout.buffer
    if args.stream_full:
        sys.stdout = sys.stderr
    if not (OUT / 'validation' / 'identity.json').exists():
        raise RuntimeError('Run structural_validate.py successfully first')
    npy.enable_x64()
    npy.set_host_device_count(4)
    seed = 27123000 + 100 * ARMS.index(args.arm) + (5 if args.fold == 'full' else int(args.fold))
    control, control_hash = get_selected(args.fold)
    frame, elig, folds = load_panel(ARCHIVE)
    indices = indices_for(frame, elig)
    rows = np.arange(len(frame)) if args.fold == 'full' else np.flatnonzero(folds != int(args.fold))
    y = frame.performance.to_numpy()[rows].clip(ppc.EPS, 1 - ppc.EPS)
    directory = OUT / ('smoke' if args.smoke else 'fits') / args.arm / args.fold
    if args.resume_stream:
        if args.smoke:
            parser.error('Resume is intended for full runs')
        meta = json.loads((directory / 'status.json').read_text())
        if meta['status'] == 'complete':
            print('Already complete; nothing to resume', flush=True)
            return
        if meta['status'] not in ('sampled', 'scoring'):
            raise RuntimeError('No completed sampling checkpoint to resume')
        if meta['driver_sha256'] != digest(__file__) or meta['control_sha256'] != control_hash:
            raise RuntimeError('Source or selected-control mismatch for checkpoint')
        with np.load(io.BytesIO(sys.stdin.buffer.read()), allow_pickle=False) as archive:
            samples = {k: archive[k] for k in archive.files}
        if array_hash(samples) != meta['full_draw_arrays_sha256']:
            raise RuntimeError('Streamed draw checkpoint checksum mismatch')
        print('Resuming with verified full precision checkpoint', flush=True)
        finish(samples, args, frame, elig, folds, indices, directory, meta, time.monotonic())
        return
    directory.mkdir(parents=True, exist_ok=False)
    meta = dict(arm=args.arm, fold=args.fold, status='initializing', seed=seed,
                control=str(control), control_sha256=control_hash, training_rows=len(rows),
                mask='all' if args.fold == 'full' else f'W4 fold != {args.fold}',
                warmup=30 if args.smoke else 750, draws=20 if args.smoke else 2000,
                chains=4, target_accept=.99, max_tree_depth=12, fixed_control_metric=True,
                metric_diagonal_shrinkage=SHRINK, mass_block=list(BLOCK),
                model_sha256=digest(Path(__file__).with_name('structural_model.py')),
                driver_sha256=digest(__file__), scorer_sha256=digest(Path(ls.__file__)),
                likelihood_kernel_sha256=digest(Path(__file__).with_name('likelihood_kernel.py')),
                validation_sha256=digest(OUT / 'validation' / 'identity.json'),
                archive_sha256=digest(ARCHIVE), taxonomy_sha256=digest(TAX), folds_sha256=digest(W4 / 'folds.csv'),
                hashes={str(ARCHIVE): digest(ARCHIVE), str(TAX): digest(TAX),
                        str(W4 / 'folds.csv'): digest(W4 / 'folds.csv')},
                model_labels=frame.drop_duplicates('model_id').Model.to_list(),
                benchmark_labels=elig.bench_names,
                jax=jax.__version__, numpyro=npy.__version__)
    atomic_json(directory / 'status.json', meta)
    metric, initial = setup_metric(args.arm, elig, indices, control, seed)
    def target():
        model(args.arm, elig, indices, rows, y)
    sampler = NUTS(target, target_accept_prob=.99, max_tree_depth=12,
                   inverse_mass_matrix=metric, dense_mass=[BLOCK],
                   adapt_mass_matrix=False, adapt_step_size=True, step_size=.05)
    fit = MCMC(sampler, num_chains=4, num_warmup=meta['warmup'],
               num_samples=meta['draws'], progress_bar=False)
    start = time.monotonic()
    meta['status'] = 'sampling'
    atomic_json(directory / 'status.json', meta)
    print('SAMPLING', args.arm, args.fold, 'rows', len(rows), 'devices', jax.devices(), flush=True)
    fit.run(jax.random.key(seed), init_params=initial, extra_fields=('num_steps', 'accept_prob'))
    extra, samples = fit.get_extra_fields(group_by_chain=True), fit.get_samples(group_by_chain=True)
    samples = {k: np.asarray(v) for k, v in samples.items()}
    assert set(samples) == set(initial) and all(np.isfinite(v).all() for v in samples.values())
    for k, v in metric.items():
        np.testing.assert_allclose(fit.last_state.adapt_state.inverse_mass_matrix[k], np.broadcast_to(v, (4, *v.shape)))
    meta.update(sampling_seconds=time.monotonic()-start,
                divergences=int(extra['diverging'].sum()),
                depth_hits=int((extra['num_steps'] >= 2**12-1).sum()),
                mean_steps=float(extra['num_steps'].mean()),
                mean_acceptance=float(extra['accept_prob'].mean()), status='sampled')
    meta['full_draw_arrays_sha256'] = array_hash(samples)
    save = samples if args.fold == 'full' else {k: v[:, ::10].astype(np.float32) for k, v in samples.items()}
    meta['saved_draws_per_chain'] = meta['draws'] if args.fold == 'full' else len(next(iter(save.values()))[0])
    meta['saved_draws_note'] = 'full precision' if args.fold == 'full' else 'every tenth draw, float32; scoring and convergence use all full precision draws in memory'
    with (directory / 'posterior.tmp').open('wb') as stream:
        np.savez(stream, **save)
    os.replace(directory / 'posterior.tmp', directory / 'posterior.npz')
    del save
    atomic_json(directory / 'status.json', meta)
    if args.stream_full:
        np.savez(binary_stdout, **samples)
        binary_stdout.flush()
        print('FULL DRAW CHECKPOINT STREAMED', flush=True)
    print('SAMPLED', json.dumps({k: meta[k] for k in ('sampling_seconds','divergences','depth_hits','mean_steps','mean_acceptance')}), flush=True)
    if args.smoke:
        meta['status'] = 'smoke_complete'
        atomic_json(directory / 'status.json', meta)
        return
    finish(samples, args, frame, elig, folds, indices, directory, meta, time.monotonic())


if __name__ == '__main__':
    main()
