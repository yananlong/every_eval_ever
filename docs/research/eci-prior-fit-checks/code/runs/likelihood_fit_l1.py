"""Fit L1 while evaluating Beta tails only for the fixed endpoint rows."""

import argparse
import json
from pathlib import Path

import jax.numpy as jnp
import likelihood_fit as driver
import numpy as np
import numpyro as npy
from lib import ppc_checks as ppc
from likelihood_kernel import log_likelihood
from repair_pilot import model as structural_model


def model(level, eligibility, indices, rows, observations):
    """Compute the same censored log likelihood on disjoint row subsets."""
    if level != 'L1':
        raise ValueError('This runner is specific to L1')
    mu, kappa = structural_model('domain', eligibility, indices, rows)
    interior = np.flatnonzero(
        (observations > ppc.EPS) & (observations < 1 - ppc.EPS)
    )
    boundary = np.flatnonzero(
        (observations <= ppc.EPS) | (observations >= 1 - ppc.EPS)
    )
    interior_lp = log_likelihood(
        'L0', observations[interior], mu[interior], kappa[interior], eps=ppc.EPS
    )
    boundary_lp = log_likelihood(
        'L1', observations[boundary], mu[boundary], kappa[boundary], eps=ppc.EPS
    )
    npy.factor('observed', jnp.sum(interior_lp) + jnp.sum(boundary_lp))


def main():
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument('level', choices=['L1'])
    parser.add_argument('fold', choices=['full', *map(str, range(5))])
    parser.add_argument(
        '--out', type=Path, default=Path('eci_work/likelihood_pilot')
    )
    args, _ = parser.parse_known_args()
    driver.likelihood_model = model
    driver.main()
    record_path = args.out / args.level / args.fold / 'run.json'
    record = json.loads(record_path.read_text())
    record['likelihood_evaluation'] = (
        'interior density and endpoint tail subsets'
    )
    path = Path(__file__).resolve()
    record['hashes'][str(path)] = driver.digest(path)
    record_path.write_text(json.dumps(record, indent=2) + '\n')


if __name__ == '__main__':
    main()
