"""Exercise the endpoint generator and its extreme-tail calculations."""

import numpy as np
from scipy import special

from boundary_ppc import sample_observations
from likelihood_score import conditional


def main():
    rng = np.random.default_rng(7771926)
    results = []
    n = 50000
    for a, b, d0, d1 in [(0.15, 2.5, 1.4, -0.6), (2.5, 0.15, -1.2, 0.8),
                          (1.5, 1.2, 1.7, 1.1), (30., 80., 0., 0.),
                          (.00001, .00001, 0.8, -0.4),
                          (.00001, .00001, -20., -20.), (500., 3., -1., 1.)]:
        mu, kap = a / (a + b), a + b
        m = np.full(n, mu); k = np.full(n, kap)
        dd0, dd1 = np.full(n, d0), np.full(n, d1)
        draw, _, corrected = sample_observations(m, k, dd0, dd1, rng)
        v = conditional(m[:1], k[:1], dd0[:1], dd1[:1])
        z, o = (draw == .001).mean(), (draw == .999).mean()
        expected0, expected1, mean = float(v['p0'][0]), float(v['p1'][0]), float(v['mean'][0])
        for observed, expected in [(z, expected0), (o, expected1), (draw.mean(), mean)]:
            # The bounded-outcome Hoeffding scale is deliberately conservative.
            assert abs(observed - expected) < 6 / np.sqrt(n), (a, b, observed, expected)
        interior = draw[(draw > .001) & (draw < .999)]
        if len(interior) > 200:
            q0 = special.betainc(a, b, .001)
            qi = np.exp(v['li'][0])
            transformed = (special.betainc(a, b, interior) - q0) / qi
            if qi > 1e-8 and q0 < .99:
                assert abs(transformed.mean() - .5) < .035, (a, b, transformed.mean())
        results.append(dict(a=a, b=b, observed_zero=z, observed_one=o,
                            expected_zero=expected0, expected_one=expected1,
                            observed_mean=float(draw.mean()), expected_mean=mean,
                            numerical_endpoint_corrections=corrected))
    print(results, flush=True)


if __name__ == '__main__':
    main()
