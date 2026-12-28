"""Run likelihood fits using the prior-preserving location coordinates."""

import argparse
import json
from pathlib import Path

import likelihood_fit as driver
from likelihood_reparam import model


def main():
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument('level', choices=driver.LEVELS)
    parser.add_argument('fold', choices=['full', *map(str, range(5))])
    parser.add_argument(
        '--out', type=Path, default=Path('eci_work/likelihood_pilot')
    )
    args, _ = parser.parse_known_args()
    original_nuts = driver.NUTS

    def transformed_nuts(*args, **kwargs):
        if kwargs['dense_mass']:
            kwargs['dense_mass'] = [
                (
                    'general_mean_z',
                    'general_contrast',
                    'intercept_centered',
                    'log_slope',
                )
            ]
        return original_nuts(*args, **kwargs)

    driver.NUTS = transformed_nuts
    driver.likelihood_model = model
    driver.main()
    record_path = args.out / args.level / args.fold / 'run.json'
    record = json.loads(record_path.read_text())
    record['parameterization'] = (
        'orthogonal general location, centered intercept'
    )
    if record['mass'] == 'dense':
        record['mass_block'] = [
            'general_mean_z',
            'general_contrast',
            'intercept_centered',
            'log_slope',
        ]
    for path in (
        Path(__file__),
        Path(__file__).with_name('likelihood_reparam.py'),
    ):
        record['hashes'][str(path.resolve())] = driver.digest(path)
    record_path.write_text(json.dumps(record, indent=2) + '\n')


if __name__ == '__main__':
    main()
