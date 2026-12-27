"""An exact location reparameterization of the domain-control likelihood."""

import jax
import jax.numpy as jnp
import numpy as np
import numpyro as npy
import numpyro.distributions as dist
from lib import ppc_checks as ppc


def model(level, eligibility, indices, rows, observations):
    """Sample centered benchmark intercepts and orthogonal ability coordinates."""

    def normal(name, size, scale=1.0, loc=0.0):
        return npy.sample(
            name, dist.Normal(loc, scale).expand([size]).to_event(1)
        )

    def effect(key, scale):
        codes = indices[key]
        z = normal(key, int(codes.max()) + 1)
        return jnp.append(z, 0.0)[codes[rows]] * scale

    count, nmodels = eligibility.K, eligibility.M
    first = npy.sample('general_mean_z', dist.Normal(0, 1))
    contrast = normal('general_contrast', nmodels - 1)
    z = jnp.concatenate((jnp.atleast_1d(first), contrast))
    v = jnp.full(nmodels, -1 / jnp.sqrt(nmodels))
    v = v.at[0].add(1.0)
    general = npy.deterministic(
        'general', z - 2 * v * jnp.dot(v, z) / jnp.dot(v, v)
    )
    mean_general = first / jnp.sqrt(nmodels)
    log_slope = normal('log_slope', count, 0.6)
    slope = jnp.exp(log_slope)
    intercept_centered = normal(
        'intercept_centered', count, 2, slope * mean_general
    )
    npy.deterministic('intercept', intercept_centered - slope * mean_general)
    domain_sd = npy.sample('domain_sd', dist.HalfNormal(0.5))
    ability = (
        general[eligibility.mi[rows]]
        - mean_general
        + effect('domain', domain_sd)
    )
    bench = eligibility.bi[rows]
    eta = intercept_centered[bench] + slope[bench] * ability
    eta += effect('dev', npy.sample('dev_sd', dist.HalfNormal(0.5)))
    mu = jnp.clip(jax.nn.sigmoid(eta), 1e-6, 1 - 1e-6)
    kappa = jnp.exp(normal('log_precision', count, 1.25, np.log(30.0))[bench])
    y = jnp.clip(observations, ppc.EPS, 1 - ppc.EPS)
    if level == 'L0':
        npy.sample('observed', dist.Beta(mu * kappa, (1 - mu) * kappa), obs=y)
        return
    from likelihood_kernel import log_likelihood

    delta0 = delta1 = 0.0
    if level in ('L2', 'L3'):
        delta0 = npy.sample('delta0_global', dist.Normal(0, 0.35))
        delta1 = npy.sample('delta1_global', dist.Normal(0, 0.35))
    if level == 'L3':
        sd0 = npy.sample('delta0_sd', dist.HalfNormal(0.5))
        sd1 = npy.sample('delta1_sd', dist.HalfNormal(0.5))
        z0 = normal('delta0_z', count)
        z1 = normal('delta1_z', count)
        delta0 = delta0 + sd0 * z0[bench]
        delta1 = delta1 + sd1 * z1[bench]
    npy.factor(
        'observed',
        log_likelihood(level, y, mu, kappa, delta0, delta1, ppc.EPS).sum(),
    )
