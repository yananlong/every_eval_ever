"""Offline numerical checks of the exploratory clipped-Beta likelihood."""

import hashlib
import json
import time
from pathlib import Path

import jax
import jax.numpy as jnp
import mpmath as mp
import numpy as np
from likelihood_kernel import log_likelihood
from scipy.integrate import quad
from scipy.special import betainc, betaln, log_ndtr

jax.config.update('jax_enable_x64', True)
mp.mp.dps = 80
EPS = 0.001


def mp_logp(level, y, mu, kappa, d0, d1):
    """Reference likelihood in arbitrary precision."""
    is_zero, is_one = y <= EPS, y >= 1 - EPS
    y, mu, kappa, d0, d1 = map(mp.mpf, (y, mu, kappa, d0, d1))
    x = mp.mpf(EPS)
    a, b = mu * kappa, (1 - mu) * kappa
    density = (a - 1) * mp.log(y) + (b - 1) * mp.log1p(-y) - mp.log(mp.beta(a, b))
    if level == 'L0':
        return density
    q0 = mp.betainc(a, b, 0, x, regularized=True)
    q1 = mp.betainc(b, a, 0, x, regularized=True)
    if level == 'L1':
        return mp.log(q0) if is_zero else mp.log(q1) if is_one else density
    z = q0 * mp.exp(d0) + (1 - q0 - q1) + q1 * mp.exp(d1)
    return (mp.log(q0) + d0 if is_zero else
            mp.log(q1) + d1 if is_one else density) - mp.log(z)


def check_high_precision():
    cases = [
        (0.5, 30.0, EPS, 0.4, -0.7),
        (0.02, 100.0, 1 - EPS, -1.2, 0.5),
        (0.98, 100.0, EPS, 0.5, -1.2),
        (1e-6, 1e-4, 0.5, -15.0, -15.0),
        (0.5, 1e-4, 0.5, -25.0, -25.0),
        (0.0003, 30.0, 0.5, -8.0, -8.0),
        (0.001, 1000.0, EPS, -0.4, 1.1),
        (1 - 1e-6, 1e4, 1 - EPS, 0.7, -0.9),
        (0.002, 1e4, EPS, -3.0, 0.2),
        (0.99, 1e4, 1 - EPS, 0.1, -0.6),
        (0.5, 200.0, EPS, 0.5, 0.7),
        (0.5, 1000.0, EPS, 0.5, 0.7),
        (0.75, 0.001, 1 - EPS, -100.0, -100.0),
    ]
    max_lp, max_gradient_scaled = 0.0, 0.0
    for level in ('L0', 'L1', 'L2'):
        fn = jax.jit(jax.value_and_grad(
            lambda y, mu, k, d0, d1: log_likelihood(level, y, mu, k, d0, d1),
            argnums=(1, 2, 3, 4),
        ))
        for mu, k, y, d0, d1 in cases:
            actual, grad = fn(y, mu, k, d0, d1)
            actual, grad = float(actual), np.asarray(grad, dtype=float)
            reference = float(mp_logp(level, y, mu, k, d0, d1))
            derivatives = np.array([
                float(mp.diff(lambda z: mp_logp(level, y, z, k, d0, d1), mu)),
                float(mp.diff(lambda z: mp_logp(level, y, mu, z, d0, d1), k)),
                float(mp.diff(lambda z: mp_logp(level, y, mu, k, z, d1), d0)),
                float(mp.diff(lambda z: mp_logp(level, y, mu, k, d0, z), d1)),
            ])
            err = abs(actual - reference)
            scaled = np.max(abs(grad - derivatives) / (1 + abs(derivatives)))
            max_lp, max_gradient_scaled = max(max_lp, err), max(max_gradient_scaled, scaled)
            if err > 2e-8 or scaled > 2e-7 or not np.isfinite(grad).all():
                raise AssertionError((level, mu, k, y, d0, d1, actual, reference, grad, derivatives))
        print(f'High-precision {level} passed', flush=True)
    return {'cases_per_level': len(cases), 'levels': 3, 'mp_dps': mp.mp.dps,
            'max_absolute_logp_error': max_lp, 'max_scaled_gradient_error': max_gradient_scaled}


def check_scipy_grid():
    rng = np.random.default_rng(5823)
    n = 10000
    mu = np.r_[rng.uniform(1e-6, 1 - 1e-6, n // 2),
               np.exp(rng.uniform(np.log(1e-6), np.log(.1), n // 4)),
               1 - np.exp(rng.uniform(np.log(1e-6), np.log(.1), n // 4))]
    k = np.exp(rng.uniform(np.log(1e-4), np.log(1e6), n))
    a, b = mu * k, (1 - mu) * k
    q0, q1 = betainc(a, b, EPS), betainc(b, a, EPS)
    err = []
    for y, q in ((EPS, q0), (1 - EPS, q1)):
        got = np.asarray(jax.jit(lambda m, kap: log_likelihood('L1', y, m, kap))(mu, k))
        valid = q > 1e-250
        err.append(np.max(np.abs(got[valid] - np.log(q[valid]))))
        if not np.isfinite(got).all():
            raise AssertionError('Non-finite broad-grid log probability')
    if max(err) > 1e-8:
        raise AssertionError(err)
    y = rng.choice([EPS, .5, 1 - EPS], n)
    for level, delta in (('L1', 0.), ('L2', .7), ('L2', -25.)):
        fn = jax.jit(jax.value_and_grad(
            lambda m, p: log_likelihood(level, y, m, p, delta, delta).sum(),
            argnums=(0, 1),
        ))
        value, gradients = fn(mu, k)
        if not np.isfinite(value) or not all(np.isfinite(g).all() for g in gradients):
            raise AssertionError(f'{level}, delta={delta}: non-finite grid gradient')
    switch = jax.jit(lambda delta: log_likelihood('L2', y, mu, k, delta, -.2))
    continuity = float(np.max(abs(np.asarray(switch(-5.)) - np.asarray(switch(-5. - 1e-12)))))
    if not np.isfinite(continuity) or continuity > 1e-8:
        raise AssertionError(('normalizer switch discontinuity', continuity))
    return {'rows': n, 'mu_min': float(mu.min()), 'mu_max': float(mu.max()),
            'kappa_min': float(k.min()), 'kappa_max': float(k.max()),
            'max_absolute_log_tail_error': float(max(err)),
            'comparison_min_probability': 1e-250,
            'finite_gradients': ['L1', 'L2 ordinary delta', 'L2 extreme delta'],
            'max_normalizer_switch_difference': continuity}


def check_normalization():
    results = []
    likelihood2 = jax.jit(lambda y, mu, k, d0, d1: log_likelihood('L2', y, mu, k, d0, d1))
    cases = [
        (.5, 30., 1.2, -.8), (.001, 1000., -1., 2.),
        (.999999, 10000., -8., -2.), (.5, .0001, -25., -25.),
        (.02, 100., .7, -.2), (.9, 500., -3., 4.),
    ]
    for mu, k, d0, d1 in cases:
        a, b = mu * k, (1 - mu) * k
        p0 = np.exp(float(likelihood2(EPS, mu, k, d0, d1)))
        p1 = np.exp(float(likelihood2(1 - EPS, mu, k, d0, d1)))
        mid_density = (a - 1) * np.log(.5) + (b - 1) * np.log(.5) - betaln(a, b)
        log_z = mid_density - float(likelihood2(.5, mu, k, d0, d1))

        def interior(y):
            return np.exp((a - 1) * np.log(y) + (b - 1) * np.log1p(-y)
                          - betaln(a, b) - log_z)

        for y in (.1, .5, .9):
            expected = ((a - 1) * np.log(y) + (b - 1) * np.log1p(-y)
                        - betaln(a, b) - log_z)
            if abs(float(likelihood2(y, mu, k, d0, d1)) - expected) > 2e-8:
                raise AssertionError(('interior density', mu, k, y))
        pmid = quad(interior, EPS, 1 - EPS, epsabs=1e-12, limit=300,
                    points=[mu] if EPS < mu < 1 - EPS else None)[0]
        total = p0 + pmid + p1
        results.append(abs(total - 1))
        if abs(total - 1) > 2e-8:
            raise AssertionError((mu, k, d0, d1, p0, pmid, p1, total))
    y = np.array([EPS, .0011, .1, .5, .9, .9989, 1 - EPS])
    mu = np.array([.00001, .01, .1, .5, .9, .99, .99999])
    k = np.array([.001, .1, 1., 30., 100., 1000., 10000.])
    l1 = np.asarray(log_likelihood('L1', y, mu, k))
    l2 = np.asarray(log_likelihood('L2', y, mu, k))
    zero_delta = float(np.max(abs(l1 - l2)))
    if zero_delta > 2e-8:
        raise AssertionError(('zero delta', l1, l2))
    l3 = np.asarray(log_likelihood('L3', y, mu, k, .4, -.7))
    l2 = np.asarray(log_likelihood('L2', y, mu, k, .4, -.7))
    if not np.array_equal(l2, l3):
        raise AssertionError('L2 and L3 likelihood forms differ')
    return {'quadrature_cases': len(cases), 'max_normalization_error': max(results),
            'max_zero_delta_difference': zero_delta}


def check_convergence_limit():
    """Record the continued-fraction limit along one near-cutoff parameter path."""
    kappa = 10.0 ** np.arange(3, 13)
    mu = np.full_like(kappa, EPS)
    expected = np.log(betainc(mu * kappa, (1 - mu) * kappa, EPS))
    actual = np.asarray(jax.jit(
        lambda p: log_likelihood('L1', np.full_like(kappa, EPS), mu, p)
    )(kappa))
    rows = []
    for concentration, got, reference in zip(kappa, actual, expected, strict=True):
        a, b, x = EPS * concentration, (1 - EPS) * concentration, EPS
        if x >= (a + 1) / (a + b + 2):
            a, b, x = b, a, 1 - x
        qab, qap, qam = a + b, a + 1, a - 1
        c, d = 1.0, 1.0 / (1.0 - (a + b) * x / qap)
        for n in range(1, 513):
            n2 = 2 * n
            aa = n * (b - n) * x / ((qam + n2) * (a + n2))
            d, c = 1.0 / (1.0 + aa * d), 1.0 + aa / c
            aa = -(a + n) * (qab + n) * x / ((a + n2) * (qap + n2))
            d, c = 1.0 / (1.0 + aa * d), 1.0 + aa / c
            error = abs(d * c - 1.0)
            if error <= 1e-14:
                break
        if concentration <= 1e8 and abs(got - reference) > 1e-8:
            raise AssertionError(('convergence grid', concentration, got, reference))
        rows.append({'kappa': float(concentration), 'iterations': n,
                     'last_correction_error': float(error),
                     'absolute_logp_error_vs_scipy': float(abs(got - reference))})
    z = (np.log(1e9) - np.log(30.0)) / 1.25
    return {
        'path': 'mu=eps=0.001; fixed cutoff mean, varying kappa',
        'limitation': ('The continued fraction stops at 512 iterations without a '
                       'nonconvergence flag; accuracy is not established beyond the '
                       'tested region, and this grid demonstrates material error.'),
        'log_precision_prior': 'Normal(log(30), 1.25)',
        'prior_probability_kappa_above_1e9': float(np.exp(log_ndtr(-z))),
        'grid': rows,
    }


def check_timings():
    rng = np.random.default_rng(8528)
    n = 2879
    mu = np.clip(np.asarray(jax.nn.sigmoid(rng.normal(0, 3, n))), 1e-6, 1 - 1e-6)
    k = np.exp(rng.normal(np.log(30), 1.25, n))
    y = rng.choice([EPS, .5, 1 - EPS], n)
    times = {}
    for level in ('L0', 'L1', 'L2', 'L3'):
        fn = jax.jit(jax.value_and_grad(
            lambda m, p: log_likelihood(level, y, m, p, .4, -.7).sum(),
            argnums=(0, 1),
        ))
        start = time.perf_counter()
        value, gradients = fn(mu, k)
        value.block_until_ready()
        compile_and_first = time.perf_counter() - start
        if not np.isfinite(value) or not all(np.isfinite(g).all() for g in gradients):
            raise AssertionError(f'{level} non-finite realistic-grid value or gradient')
        durations = []
        for _ in range(5):
            start = time.perf_counter()
            value, _ = fn(mu, k)
            value.block_until_ready()
            durations.append(time.perf_counter() - start)
        times[level] = {'compile_and_first_seconds': compile_and_first,
                        'median_value_and_gradient_seconds': float(np.median(durations))}
    return {'rows': n, 'timing_by_level': times}


def main():
    kernel_path = Path(__file__).with_name('likelihood_kernel.py')
    result = {'jax': jax.__version__, 'devices': [str(d) for d in jax.devices()],
              'dtype': str(jnp.asarray(1.0).dtype),
              'kernel_sha256': hashlib.sha256(kernel_path.read_bytes()).hexdigest(),
              'scipy_grid': check_scipy_grid(),
              'high_precision': check_high_precision(),
              'normalization': check_normalization(),
              'convergence_limit': check_convergence_limit(),
              'jit_timings': check_timings()}
    out = Path('eci_work/likelihood_pilot/kernel/validation.json')
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2, allow_nan=False) + '\n')
    print(json.dumps(result, indent=2, allow_nan=False), flush=True)


if __name__ == '__main__':
    main()
