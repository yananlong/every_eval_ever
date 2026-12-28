"""Simulate and refit one own-model frozen-panel replicate in memory."""

import argparse
import fcntl
import json
import os
import time
import traceback

import jax
import numpy as np
import numpyro as npy
from numpyro.infer import MCMC, NUTS

import boundary_ppc as bp
import likelihood_diagnostics as diag
import likelihood_score as scorer
from lib import ppc_checks as ppc
from likelihood_fit import likelihood_model
from likelihood_fit_l1 import model as l1_model
from likelihood_retry import BLOCK, metric_and_start
from repair_pilot import digest

R = 199
SAVED_FIT = bp.Path('eci_work/likelihood_pilot')


def write_json(path, value):
    def clean(x):
        if isinstance(x, dict):
            return {k: clean(v) for k, v in x.items()}
        if isinstance(x, (list, tuple)):
            return [clean(v) for v in x]
        if isinstance(x, np.generic):
            return clean(x.item())
        if isinstance(x, float) and not np.isfinite(x):
            return None
        return x

    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(clean(value), indent=2, allow_nan=False) + '\n')
    os.replace(tmp, path)


def score(samples, arm, y, frame, el, indices, *, predictive_gate=True, batch=40):
    chains, draws = samples['general'].shape[:2]
    n = len(frame)
    rows = np.arange(n)
    g = scorer.grouping(frame, el, rows)
    keep = np.linspace(0, chains * draws - 1, min(400, chains * draws)).astype(int)
    accum = {k: np.zeros(n) for k in ('mean', 'second', 'p0', 'p1')}
    chat = np.zeros(el.M)
    if predictive_gate:
        pred = {
            'expected_zero_by_benchmark': np.zeros((chains, draws, len(g['bench_ids']))),
            'expected_one_by_benchmark': np.zeros((chains, draws, len(g['bench_ids']))),
            'expected_score_by_benchmark': np.zeros((chains, draws, len(g['bench_ids']))),
            'expected_zero_total': np.zeros((chains, draws)),
            'expected_one_total': np.zeros((chains, draws)),
            'expected_score_mean': np.zeros((chains, draws)),
            'expected_score_model_domain': np.zeros((chains, draws, len(g['pairs']))),
            'expected_score_model_overall': np.zeros((chains, draws, len(g['model_ids']))),
        }
    for c in range(chains):
        for first in range(0, draws, batch):
            stop = min(first + batch, draws)
            s = {key: val[c, first:stop] for key, val in samples.items()}
            mu, kap, d0, d1 = scorer.predict(s, el, indices, rows, arm)
            v = scorer.conditional(mu, kap, d0, d1)
            chosen = keep[(keep >= c*draws+first) & (keep < c*draws+stop)] - (c*draws+first)
            for key in accum:
                accum[key] += v[key][chosen].sum(axis=0)
            chat += s['general'][chosen].sum(0)
            if predictive_gate:
                sl = (c, slice(first, stop))
                for dst, key in [('expected_zero_by_benchmark', 'p0'),
                                 ('expected_one_by_benchmark', 'p1'),
                                 ('expected_score_by_benchmark', 'mean')]:
                    arr = scorer.group_mean(v[key], g['bench_order'], g['bench_starts'], g['bench_sizes'])
                    if key != 'mean':
                        arr *= g['bench_sizes']
                    pred[dst][sl] = arr
                pred['expected_zero_total'][sl] = v['p0'].sum(1)
                pred['expected_one_total'][sl] = v['p1'].sum(1)
                pred['expected_score_mean'][sl] = v['mean'].mean(1)
                ds = scorer.group_mean(v['mean'], g['order'], g['starts'], g['sizes'])
                pred['expected_score_model_domain'][sl] = ds
                pred['expected_score_model_overall'][sl] = (
                    np.add.reduceat(ds, g['model_starts'], axis=1) / g['model_sizes'])
    m = accum['mean'] / len(keep)
    rq = dict(mubar=m, v=np.maximum(accum['second']/len(keep) - m*m, np.finfo(float).tiny),
              p0=accum['p0']/len(keep), p1=accum['p1']/len(keep), chat=chat/len(keep))
    values, components, maxima = ppc.stats(y, rq, el)
    if not np.isfinite(list(values.values())).all():
        raise ArithmeticError('Nonfinite check statistic')
    gate = None
    if predictive_gate:
        gate = concise_gate(pred, arm, 'predictive')
    return values, maxima, gate, dict(expected_zero=float(rq['p0'].sum()),
                                      expected_one=float(rq['p1'].sum()),
                                      mean_score=float(m.mean()), n_draws=len(keep))


def concise_gate(samples, arm, category):
    summary, variables, coords = diag.statistics(samples, arm, 'full', 'replicate', category)
    failed = [r for r in coords if r['failed']]
    summary['failures_total'] = len(failed)
    summary['first_32_failures'] = failed[:32]
    summary['failure_counts_by_variable'] = {
        x['variable']: x['failed_coordinates'] for x in variables if x['failed_coordinates']}
    return summary


def gate_ok(gate):
    return (gate['chain_counts'] == '[4]' and gate['failed_coordinates'] == 0
            and gate['nonfinite_coordinates'] == 0 and not gate['metric_errors'])


def observed(arm):
    frame, el, indices, _ = bp.frozen()
    samples, row = bp.selected(arm)
    y = np.clip(frame.performance.to_numpy(), ppc.EPS, 1-ppc.EPS)
    values, maxima, _, rq = score(samples, arm, y, frame, el, indices, predictive_gate=False)
    out = dict(arm=arm, T=values, maxima=maxima, residual_quantities=rq,
               posterior_sha256=row.posterior_sha256, definition='400 evenly spaced joint draws across four chains')
    path = bp.ROOT / f'boundary_ppc_refit_{arm}_observed.json'
    write_json(path, out)
    print(json.dumps(out), flush=True)


def replicate(arm, r, smoke):
    frame, el, indices, _ = bp.frozen()
    samples, selected = bp.selected(arm)
    position = r * (4*2000) // R
    chain, draw = divmod(position, 2000)
    gen = {k: v[chain, draw][None] for k, v in samples.items()}
    rows = np.arange(len(frame))
    mu, kap, d0, d1 = scorer.predict(gen, el, indices, rows, arm)
    seed = bp.SEEDS[arm] + 10000 + r
    y, v, corrected = bp.sample_observations(mu, kap, d0, d1, np.random.default_rng(seed))
    y = y[0]
    if not np.isfinite(y).all() or np.any((y < ppc.EPS) | (y > 1-ppc.EPS)):
        raise ArithmeticError('Invalid generated dataset')
    generator = dict(position=position, chain=chain, draw=draw, seed=seed,
                     expected_zero=float(v['p0'].sum()), expected_one=float(v['p1'].sum()),
                     simulated_zero=int((y <= ppc.EPS).sum()), simulated_one=int((y >= 1-ppc.EPS).sum()),
                     simulated_mean=float(y.mean()), mean_mu=float(mu.mean()),
                     max_kappa=float(kap.max()), endpoint_roundoff_corrections=corrected,
                     shift0_mean=float(d0.mean()), shift1_mean=float(d1.mean()))
    tag = f'boundary_ppc_refit_{arm}_{r:03d}' + ('_smoke' if smoke else '')
    data_path = bp.ROOT / f'{tag}_data.npz'
    with data_path.open('wb') as f:
        np.savez_compressed(f, y=y)
    generator['dataset_sha256'] = digest(data_path)
    write_json(bp.ROOT / f'{tag}_generator.json',
               dict(arm=arm, r=r, smoke=smoke, generator=generator,
                    posterior_sha256=selected.posterior_sha256))
    print('generated', arm, r, generator, flush=True)
    metric, init = metric_and_start(SAVED_FIT / arm / 'full/posterior.npz')
    del samples
    method = l1_model if arm == 'L1' else likelihood_model

    def target():
        method(arm, el, indices, rows, y)

    nuts = NUTS(target, target_accept_prob=0.99, max_tree_depth=12,
                inverse_mass_matrix=metric, dense_mass=[BLOCK], adapt_mass_matrix=False,
                adapt_step_size=True, step_size=0.05)
    warmup, draws = (35, 20) if smoke else (750, 2000)
    fit = MCMC(nuts, num_chains=4, num_warmup=warmup, num_samples=draws, progress_bar=False)
    start = time.monotonic()
    fit.run(jax.random.key(seed + 500000), init_params=init, extra_fields=('num_steps', 'accept_prob'))
    extras = fit.get_extra_fields(group_by_chain=True)
    post = {k: np.asarray(v) for k, v in fit.get_samples(group_by_chain=True).items()}
    health = dict(divergences=int(extras['diverging'].sum()),
                  depth_hits=int((extras['num_steps'] >= 4095).sum()),
                  mean_steps=float(extras['num_steps'].mean()), max_steps=int(extras['num_steps'].max()),
                  acceptance=float(extras['accept_prob'].mean()),
                  fitting_seconds=time.monotonic()-start, warmup=warmup, draws=draws, chains=4)
    print('sampled', arm, r, health, flush=True)
    param = concise_gate(post, arm, 'posterior')
    effective = concise_gate(diag.effective_samples(post, arm), arm, 'effective_effects_and_geometry')
    values, maxima, predictive, rq = score(post, arm, y, frame, el, indices)
    passed = (not smoke and health['divergences'] == 0 and health['depth_hits'] == 0
              and gate_ok(param) and gate_ok(effective) and gate_ok(predictive))
    result = dict(arm=arm, r=r, R=R, status='complete', smoke=smoke, converged=passed,
                  generator=generator, posterior_sha256=selected.posterior_sha256,
                  fit=health, posterior_gate=param, effective_gate=effective,
                  predictive_gate=predictive, T=values, maxima=maxima,
                  residual_quantities=rq, elapsed_seconds=time.monotonic()-start,
                  settings=dict(target_accept=.99, max_depth=12, adapt_mass_matrix=False,
                                mass_block=list(BLOCK), initial_step_size=.05,
                                jax=jax.__version__, numpyro=npy.__version__,
                                metric_source=str(SAVED_FIT / arm / 'full/posterior.npz'),
                                metric_sha256=digest(SAVED_FIT / arm / 'full/posterior.npz')),
                  hashes={str(path): digest(path) for path in [
                      bp.ARCHIVE, bp.AUDIT, bp.Path(__file__), bp.Path(bp.__file__),
                      bp.Path(scorer.__file__), bp.Path(likelihood_model.__code__.co_filename),
                      bp.Path(ppc.__file__), bp.Path(__file__).with_name('likelihood_kernel.py')]})
    write_json(bp.ROOT / f'{tag}.json', result)
    print('complete', arm, r, 'converged', passed, 'T', values, flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('arm', choices=['L0', 'L1', 'L3'])
    p.add_argument('--r', type=int)
    p.add_argument('--observed', action='store_true')
    p.add_argument('--smoke', action='store_true')
    a = p.parse_args()
    bp.ROOT.mkdir(parents=True, exist_ok=True)
    npy.enable_x64()
    npy.set_host_device_count(4)
    if a.observed:
        observed(a.arm)
        return
    if a.r is None or not 0 <= a.r < R:
        p.error('--r must be between 0 and 198')
    tag = f'boundary_ppc_refit_{a.arm}_{a.r:03d}' + ('_smoke' if a.smoke else '')
    path = bp.ROOT / f'{tag}.json'
    lock = (bp.ROOT / f'{tag}.lock').open('a')
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        print('already running', tag, flush=True)
        return
    if path.exists():
        print('existing result', path, flush=True)
        return
    start = time.monotonic()
    try:
        replicate(a.arm, a.r, a.smoke)
    except Exception as exc:
        err = dict(arm=a.arm, r=a.r, R=R, smoke=a.smoke, status='error', converged=False,
                   error=f'{type(exc).__name__}: {exc}', traceback=traceback.format_exc(),
                   elapsed_seconds=time.monotonic()-start)
        write_json(path, err)
        print(json.dumps(err), flush=True)
        raise


if __name__ == '__main__':
    main()
