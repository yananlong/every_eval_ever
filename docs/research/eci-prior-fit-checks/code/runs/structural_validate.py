"""Check nested-model identities, monotonicity and prior-predictive implications."""

import json
from pathlib import Path

import jax
import jax.numpy as jnp
import numpy as np
import numpyro as npy
import pandas as pd
from likelihood_fit import likelihood_model
from numpyro import handlers
from repair_pilot import digest, load_panel
from scipy.special import betainc, expit
from structural_model import (
    ARMS,
    CURVE_BOUND,
    CURVE_RAW_SD,
    LOADING_SD,
    TESTLET_SD,
    curve,
    indices_for,
    model,
)

OUT = Path('eci_work/structural_repairs/validation')
SELECTED = Path('eci_work/likelihood_pilot_retries/metric_v1/selected')
ARCHIVE = Path('eci_work/v11/ext/epoch_zip/benchmark_data.zip')


def likelihood(fn, values):
    trace = handlers.trace(handlers.substitute(fn, data=values)).get_trace()
    return trace['observed']['fn'].log_prob(trace['observed']['value']).sum()


def validate_identity(frame, elig, indices):
    from structural_fit import predict

    selected = pd.read_csv(SELECTED / 'selection_manifest.csv')
    selected = selected[(selected.arm == 'L3') & (selected.fold == 'full')].iloc[0]
    path = Path(selected.posterior)
    assert digest(path) == selected.posterior_sha256
    with np.load(path) as a:
        values = {k: jnp.asarray(a[k][0, -1]) for k in a.files}
    # Include all boundary observations as well as a spread of interior rows.
    y = frame.performance.to_numpy().clip(.001, .999)
    rows = np.unique(np.r_[np.flatnonzero((y <= .001) | (y >= .999)),
                           np.linspace(0, len(y) - 1, 240, dtype=int)])
    obs = y[rows]
    def base():
        return likelihood_model('L3', elig, indices, rows, obs)
    reference = likelihood(base, values)
    fields = ('general', 'intercept', 'log_slope', 'domain', 'dev', 'log_precision',
              'delta0_global', 'delta1_global', 'delta0_sd', 'delta1_sd',
              'delta0_z', 'delta1_z', 'domain_sd', 'dev_sd')

    def evaluate(arm, varying):
        d = dict(values)
        d.update(varying)
        if arm != 'L3':
            d.update(curve_even=jnp.zeros(elig.K), curve_odd=jnp.zeros(elig.K),
                     testlet_sd=jnp.asarray(.25),
                     testlet=jnp.zeros(int(indices['testlet'].max()) + 1),
                     testlet_loading=jnp.ones(len(indices['signed_loading_names'])) * .3)
            def fn():
                return model(arm, elig, indices, rows, obs)
        else:
            fn = base
        return likelihood(fn, d)

    variables = {k: values[k] for k in fields}
    grad0 = jax.grad(lambda d: evaluate('L3', d))(variables)
    comparisons = []
    prediction_comparisons = []
    rng = np.random.default_rng(27122600)
    for arm in ARMS:
        val = evaluate(arm, variables)
        grad = jax.grad(lambda d: evaluate(arm, d))(variables)
        max_gradient = max(float(jnp.max(jnp.abs(grad[k] - grad0[k]))) for k in fields)
        comparisons.append(dict(arm=arm, n_rows=len(rows),
                                loglik_abs_error=float(abs(val - reference)),
                                max_common_gradient_abs_error=max_gradient))
        assert float(abs(val - reference)) < 1e-9 and max_gradient < 2e-8
        nonzero = dict(values)
        if arm in ('curve', 'combined'):
            nonzero['curve_even'] = jnp.asarray(rng.normal(0, .7, elig.K))
            nonzero['curve_odd'] = jnp.asarray(rng.normal(0, .7, elig.K))
        if arm in ('testlet', 'combined'):
            nonzero['testlet_sd'] = jnp.asarray(.3)
            nonzero['testlet'] = jnp.asarray(rng.normal(size=int(indices['testlet'].max()) + 1))
            nonzero['testlet_loading'] = jnp.asarray(rng.normal(size=len(indices['signed_loading_names'])))
        actual = handlers.substitute(model, data=nonzero)(arm, elig, indices, rows)
        as_draws = {k: np.asarray(v)[None, ...] for k, v in nonzero.items()}
        reconstructed = predict(as_draws, elig, indices, rows, arm)
        error = max(float(np.max(np.abs(np.asarray(a) - np.asarray(b)[0])))
                    for a, b in zip(actual, reconstructed))
        assert error < 1e-10
        prediction_comparisons.append(dict(arm=arm, max_abs_error=error))
    rng = np.random.default_rng(27122601)
    x = rng.uniform(-15, 15, 10000)
    a = rng.normal(0, 6, len(x))
    b = rng.normal(0, 6, len(x))
    t = np.tanh(x / 2)
    derivative = 1 + CURVE_BOUND * (np.tanh(a) * t + np.tanh(b) * t**2)
    assert np.min(derivative) >= 1 - 2 * CURVE_BOUND - 1e-12
    assert np.max(np.abs(np.asarray(curve(jnp.asarray(x), jnp.zeros(len(x)),
                                          jnp.zeros(len(x)))) - x)) < 1e-12
    assert np.max(np.abs(np.asarray(curve(jnp.zeros(len(a)), jnp.asarray(a),
                                          jnp.asarray(b))))) < 1e-12
    return dict(comparisons=comparisons, prediction_comparisons=prediction_comparisons,
                min_tested_curve_derivative=float(derivative.min()),
                analytic_global_derivative_lower_bound=1 - 2 * CURVE_BOUND,
                zero_curve_identity=True, zero_anchor=True)


def prior_predictive(frame, elig, indices, n=512):
    rng = np.random.default_rng(27122602)
    rows = len(frame)
    b, m = elig.bi, elig.mi
    def sample(*dims):
        return rng.normal(size=dims)
    general = sample(n, elig.M)[:, m]
    domain = sample(n, int(indices['domain'].max()) + 1)
    dev = sample(n, int(indices['dev'].max()) + 1)
    def access(a, ix):
        return np.pad(a, ((0, 0), (0, 1)))[:, ix]
    domain = access(domain, indices['domain']) * np.abs(sample(n, 1)) * .5
    dev = access(dev, indices['dev']) * np.abs(sample(n, 1)) * .5
    x = general + domain
    intercept = sample(n, elig.K)[:, b] * 2
    slope = np.exp(sample(n, elig.K)[:, b] * .6)
    kap = np.exp(np.log(30) + sample(n, elig.K)[:, b] * 1.25)
    d0 = sample(n, 1) * .35 + np.abs(sample(n, 1)) * .5 * sample(n, elig.K)[:, b]
    d1 = sample(n, 1) * .35 + np.abs(sample(n, 1)) * .5 * sample(n, elig.K)[:, b]
    e = CURVE_BOUND * np.tanh(sample(n, elig.K)[:, b] * CURVE_RAW_SD)
    o = CURVE_BOUND * np.tanh(sample(n, elig.K)[:, b] * CURVE_RAW_SD)
    transformed = x + e * (2 * (np.logaddexp(0, x) - np.log(2)) - x) + o * (x - 2 * np.tanh(x / 2))
    testlet = access(sample(n, int(indices['testlet'].max()) + 1), indices['testlet'])
    testlet *= np.abs(sample(n, 1)) * TESTLET_SD
    loadings = sample(n, len(indices['signed_loading_names'])) * LOADING_SD
    loadings = np.concatenate((loadings, np.ones((n, 1))), axis=1)[:, indices['signed_loading']]
    testlet *= loadings
    result = []
    for arm in ('control', *ARMS):
        xc = transformed if arm in ('curve', 'combined') else x
        eta = intercept + slope * xc + dev
        if arm in ('testlet', 'combined'):
            eta += testlet
        mu = np.clip(expit(eta), 1e-6, 1 - 1e-6)
        a, beta = mu * kap, (1 - mu) * kap
        q0, q1 = betainc(a, beta, .001), betainc(beta, a, .001)
        middle = np.maximum(0, 1 - q0 - q1)
        norm = q0 * np.exp(d0) + middle + q1 * np.exp(d1)
        p0, p1 = q0 * np.exp(d0) / norm, q1 * np.exp(d1) / norm
        mid = np.maximum(0, betainc(a, beta, .9) - betainc(a, beta, .1)) / norm
        for key, arr in [('zero_mass', p0), ('one_mass', p1), ('midrange_mass', mid),
                         ('mean_mu', mu), ('mu_outside_001_999', (mu < .001) | (mu > .999))]:
            per = arr.mean(axis=1)
            result.append(dict(arm=arm, measure=key, draws=n, n_rows=rows,
                               mean=float(per.mean()), median=float(np.median(per)),
                               q05=float(np.quantile(per, .05)), q95=float(np.quantile(per, .95))))
        assert np.isfinite(mu).all() and np.isfinite(norm).all() and np.all(norm > 0)
    return result


def main():
    npy.enable_x64()
    OUT.mkdir(parents=True, exist_ok=True)
    frame, elig, folds = load_panel(ARCHIVE)
    indices = indices_for(frame, elig)
    identity = validate_identity(frame, elig, indices)
    (OUT / 'identity.json').write_text(json.dumps(identity, indent=2) + '\n')
    prior = prior_predictive(frame, elig, indices)
    pd.DataFrame(prior).to_csv(OUT / 'prior_predictive.csv', index=False)
    print(json.dumps(identity, indent=2), flush=True)
    print(pd.DataFrame(prior).to_string(index=False), flush=True)


if __name__ == '__main__':
    main()
