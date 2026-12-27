"""Differentiable clipped-Beta likelihoods for the exploratory pilot."""

import jax
import jax.numpy as jnp
import jax.scipy.special as jsp
import numpy as np

# Fixed Gauss-Legendre rule for the exceptional, two-tailed cancellation case.
_QUAD_X, _QUAD_W = np.polynomial.legendre.leggauss(64)


def _betaln(a, b):
    # The direct log-gamma formula is more accurate for moderate JAX shapes;
    # the library formula avoids cancellation for highly unequal large shapes.
    direct = jsp.gammaln(a) + jsp.gammaln(b) - jsp.gammaln(a + b)
    return jnp.where(jnp.maximum(a, b) < 256.0, direct, jsp.betaln(a, b))


def _log1mexp(z):
    """Compute log(1 - exp(z)) for z <= 0."""
    return jnp.where(z < -jnp.log(2.0), jnp.log1p(-jnp.exp(z)), jnp.log(-jnp.expm1(z)))


def _nonzero(x):
    # Only guard exact floating-point zeros in Lentz's continued fraction.
    return jnp.where(x == 0.0, jnp.finfo(x.dtype).tiny, x)


def _lower_cf(a, b, x):
    """Log I_x(a,b) when x is on the convergence side of the beta mean."""
    qab = a + b
    qap = a + 1.0
    qam = a - 1.0
    c = jnp.ones_like(a)
    d = 1.0 / _nonzero(1.0 - qab * x / qap)
    h = d

    def cond(state):
        n, _, _, _, error = state
        return (n < 512) & jnp.any(error > 1e-14)

    def step(state):
        n, c, d, h, _ = state
        m = n.astype(a.dtype)
        m2 = 2.0 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 / _nonzero(1.0 + aa * d)
        c = _nonzero(1.0 + aa / c)
        h = h * d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 / _nonzero(1.0 + aa * d)
        c = _nonzero(1.0 + aa / c)
        correction = d * c
        h = h * correction
        return n + 1, c, d, h, jnp.abs(correction - 1.0)

    _, _, _, h, _ = jax.lax.while_loop(
        cond, step, (jnp.array(1), c, d, h, jnp.full_like(a, jnp.inf))
    )
    return a * jnp.log(x) + b * jnp.log1p(-x) - _betaln(a, b) + jnp.log(h) - jnp.log(a)


def _log_beta_pair_raw(a, b, x):
    a, b, x = jnp.broadcast_arrays(a, b, x)
    direct = x < (a + 1.0) / (a + b + 2.0)
    aa = jnp.where(direct, a, b)
    bb = jnp.where(direct, b, a)
    xx = jnp.where(direct, x, 1.0 - x)
    small = _lower_cf(aa, bb, xx)
    large = _log1mexp(small)
    return jnp.where(direct, small, large), jnp.where(direct, large, small)


@jax.custom_jvp
def _log_beta_pair(a, b, x):
    return _log_beta_pair_raw(a, b, x)


@_log_beta_pair.defjvp
def _log_beta_pair_jvp(primals, tangents):
    a, b, x = jnp.broadcast_arrays(*primals)
    da, db, dx = jnp.broadcast_arrays(*tangents)
    zero = jnp.zeros_like(a)
    one = jnp.ones_like(a)

    def direction(ta, tb):
        return jax.jvp(_log_beta_pair_raw, (a, b, x), (ta, tb, zero))

    values, derivatives = jax.vmap(direction)(
        jnp.stack((one, zero)), jnp.stack((zero, one))
    )
    logp, logq = (value[0] for value in values)
    (pa, pb), (qa, qb) = derivatives
    logpdf = (a - 1.0) * jnp.log(x) + (b - 1.0) * jnp.log1p(-x) - _betaln(a, b)
    return (logp, logq), (
        pa * da + pb * db + jnp.exp(logpdf - logp) * dx,
        qa * da + qb * db - jnp.exp(logpdf - logq) * dx,
    )


def _log_interior(a, b, x, lq0, lq1, lc0, lc1):
    """Log probability between x and 1-x."""
    # Choose the subtraction with the better relative conditioning.
    d0 = lq1 - lc0
    d1 = lq0 - lc1
    use0 = d0 < d1
    d = jnp.where(use0, d0, d1)
    base = jnp.where(use0, lc0, lc1)
    direct0 = x < (a + 1.0) / (a + b + 2.0)
    direct1 = x < (b + 1.0) / (a + b + 2.0)
    use_quad = (d > -0.01) | (use0 & direct0 & (lq0 > -0.1))
    use_quad |= (~use0 & direct1 & (lq1 > -0.1))
    safe_d = jnp.where(use_quad, -1.0, d)
    difference = base + _log1mexp(safe_d)

    def quadrature(_):
        nodes = jnp.asarray(_QUAD_X)
        weights = jnp.asarray(_QUAD_W)
        bound = jnp.log1p(-x) - jnp.log(x)
        t = bound[..., None] * nodes
        log_integrand = a[..., None] * t - (a + b)[..., None] * jax.nn.softplus(t)
        return (jnp.log(bound) - _betaln(a, b)
                + jsp.logsumexp(log_integrand + jnp.log(weights), axis=-1))

    integral = jax.lax.cond(jnp.any(use_quad), quadrature, lambda _: jnp.zeros_like(a), None)
    return jnp.where(use_quad, integral, difference)


def log_likelihood(level, y, mu, kappa, delta0=0.0, delta1=0.0, eps=0.001):
    """Return per-observation log likelihood for L0, L1, L2, or L3.

    Inputs broadcast. ``y`` must already be clipped to [eps, 1-eps], and
    positive ``kappa`` and 0 < ``mu`` < 1 are required. Use JAX x64.
    """
    if level not in ('L0', 'L1', 'L2', 'L3'):
        raise ValueError(f'Unknown likelihood level: {level}')
    y, mu, kappa, delta0, delta1 = jnp.broadcast_arrays(y, mu, kappa, delta0, delta1)
    a = mu * kappa
    b = (1.0 - mu) * kappa
    log_density = (a - 1.0) * jnp.log(y) + (b - 1.0) * jnp.log1p(-y) - _betaln(a, b)
    if level == 'L0':
        return log_density
    x = jnp.broadcast_to(jnp.asarray(eps, dtype=mu.dtype), a.shape)
    lq0, lc0 = _log_beta_pair(a, b, x)
    lq1, lc1 = _log_beta_pair(b, a, x)
    if level == 'L1':
        return jnp.where(y <= x, lq0, jnp.where(y >= 1.0 - x, lq1, log_density))

    def ordinary_normalizer(_):
        adjustment = jnp.exp(lq0) * jnp.expm1(delta0) + jnp.exp(lq1) * jnp.expm1(delta1)
        return jnp.log1p(adjustment)

    def extreme_normalizer(_):
        lqi = _log_interior(a, b, x, lq0, lq1, lc0, lc1)
        return jsp.logsumexp(jnp.stack((lq0 + delta0, lqi, lq1 + delta1)), axis=0)

    ordinary = jnp.all((delta0 >= -5.0) & (delta1 >= -5.0)
                       & (delta0 <= 20.0) & (delta1 <= 20.0))
    log_z = jax.lax.cond(ordinary, ordinary_normalizer, extreme_normalizer, None)
    return jnp.where(y <= x, lq0 + delta0 - log_z,
                     jnp.where(y >= 1.0 - x, lq1 + delta1 - log_z, log_density - log_z))
