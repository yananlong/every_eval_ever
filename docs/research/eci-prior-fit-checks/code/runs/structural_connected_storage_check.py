"""Check compact connected fits retain the entire RAM checkpoint stream."""

import io
from pathlib import Path

import numpy as np
import structural_connected_compact as wrapper


def main():
    base = Path('eci_work/structural_repairs/connected/validation/storage/combined')
    for fold in ('full', '0'):
        (base / fold).mkdir(parents=True, exist_ok=True)
    draws = np.arange(4 * 20 * 3, dtype=np.float64).reshape(4, 20, 3)
    stream = io.BytesIO()
    full_meta, fold_meta = {'fold': 'full', 'draws': 20, 'saved_draws_per_chain': 20}, {
        'fold': '0', 'draws': 200, 'saved_draws_per_chain': 20}

    def fake_connected_driver():
        for fold in ('full', '0'):
            with (base / fold / 'posterior.tmp').open('wb') as dest:
                np.savez(dest, sample=draws)
        np.savez(stream, sample=draws)
        wrapper.driver.atomic_json(base / 'full/status.json', full_meta)
        wrapper.driver.atomic_json(base / '0/status.json', fold_meta)

    wrapper.connected.main = fake_connected_driver
    wrapper.main()
    with np.load(base / 'full/posterior.tmp') as saved:
        assert saved['sample'].shape == (4, 2, 3) and saved['sample'].dtype == np.float32
    with np.load(base / '0/posterior.tmp') as saved:
        assert saved['sample'].shape == draws.shape and saved['sample'].dtype == np.float64
    stream.seek(0)
    with np.load(stream) as saved:
        np.testing.assert_array_equal(saved['sample'], draws)
    assert full_meta['saved_draws_per_chain'] == 2 and fold_meta['saved_draws_per_chain'] == 20
    print('Connected compact storage and full RAM stream verified', flush=True)


if __name__ == '__main__':
    main()
