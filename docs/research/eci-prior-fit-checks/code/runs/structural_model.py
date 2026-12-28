"""Nested monotone-curve and signed-testlet versions of the frozen L3 model."""

import jax
import jax.numpy as jnp
import numpy as np
import numpyro as npy
import numpyro.distributions as dist

from lib import ppc_checks as ppc
from likelihood_kernel import log_likelihood
from repair_pilot import GROUPS, index_groups


ARMS = ('curve', 'testlet', 'combined')
CURVE_BOUND = 0.45
CURVE_RAW_SD = 0.7
TESTLET_SD = 0.35
LOADING_SD = 0.7


def indices_for(frame, eligibility):
    indices = index_groups(frame, eligibility)
    frontier = tuple(b for b in eligibility.bench_names if b.startswith('FrontierMath'))
    groups = (*GROUPS, frontier)
    # Each declared group has one +1 anchor and a signed loading for every other item.
    free = [b for group in groups for b in group[1:]]
    mapping = {b: i for i, b in enumerate(free)}
    indices['signed_loading'] = frame.benchmark.map(mapping).fillna(-1).to_numpy(int)
    indices['signed_loading_names'] = free
    indices['declared_groups'] = groups
    return indices


def curve(x, raw_even, raw_odd):
    """Transform ability with f(0)=0, f'(0)=1 and positive derivative."""
    even = 2 * (jax.nn.softplus(x) - jnp.log(2.0)) - x
    odd = x - 2 * jnp.tanh(x / 2)
    return x + CURVE_BOUND * (
        jnp.tanh(raw_even) * even + jnp.tanh(raw_odd) * odd
    )


def model(arm, eligibility, indices, rows, observations=None):
    """Evaluate the original L3 observation likelihood for a nested structural arm."""
    def normal(name, size, scale=1.0, loc=0.0):
        return npy.sample(name, dist.Normal(loc, scale).expand([size]).to_event(1))

    def effect(key, scale):
        codes = indices[key]
        z = normal(key, int(codes.max()) + 1)
        return jnp.append(z, 0.0)[codes[rows]] * scale

    count = eligibility.K
    bench = eligibility.bi[rows]
    general = normal('general', eligibility.M)
    x = general[eligibility.mi[rows]]
    x = x + effect('domain', npy.sample('domain_sd', dist.HalfNormal(0.5)))
    intercept = normal('intercept', count, 2.0)
    log_slope = normal('log_slope', count, 0.6)
    if arm in ('curve', 'combined'):
        even = normal('curve_even', count, CURVE_RAW_SD)
        odd = normal('curve_odd', count, CURVE_RAW_SD)
        x = curve(x, even[bench], odd[bench])
    eta = intercept[bench] + jnp.exp(log_slope[bench]) * x
    eta += effect('dev', npy.sample('dev_sd', dist.HalfNormal(0.5)))
    if arm in ('testlet', 'combined'):
        scale = npy.sample('testlet_sd', dist.HalfNormal(TESTLET_SD))
        load = normal('testlet_loading', len(indices['signed_loading_names']), LOADING_SD)
        weights = jnp.append(load, 1.0)[indices['signed_loading'][rows]]
        eta += weights * effect('testlet', scale)
    mu = jnp.clip(jax.nn.sigmoid(eta), ppc.MU_EPS, 1 - ppc.MU_EPS)
    kappa = jnp.exp(normal('log_precision', count, 1.25, np.log(30.0))[bench])
    delta0_global = npy.sample('delta0_global', dist.Normal(0, 0.35))
    delta1_global = npy.sample('delta1_global', dist.Normal(0, 0.35))
    delta0_sd = npy.sample('delta0_sd', dist.HalfNormal(0.5))
    delta1_sd = npy.sample('delta1_sd', dist.HalfNormal(0.5))
    z0 = normal('delta0_z', count)
    z1 = normal('delta1_z', count)
    d0 = delta0_global + delta0_sd * z0[bench]
    d1 = delta1_global + delta1_sd * z1[bench]
    if observations is None:
        return mu, kappa, d0, d1
    y = jnp.clip(observations, ppc.EPS, 1 - ppc.EPS)
    npy.factor('observed', log_likelihood('L3', y, mu, kappa, d0, d1, ppc.EPS).sum())
