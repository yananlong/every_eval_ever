"""Run a structural fit with all full-precision draws streamed to RAM only."""

from pathlib import Path

import numpy as np
import structural_fit as driver
from repair_pilot import digest


def main():
    save = np.savez
    atomic = driver.atomic_json

    def compact(stream, **arrays):
        if str(getattr(stream, 'name', '')).endswith('/combined/full/posterior.tmp'):
            arrays = {k: v[:, ::10].astype(np.float32) for k, v in arrays.items()}
        return save(stream, **arrays)

    def record(path, info):
        info['compact_wrapper_sha256'] = digest(Path(__file__))
        if info.get('fold') == 'full' and 'saved_draws_per_chain' in info:
            info['saved_draws_per_chain'] = (info['draws'] + 9) // 10
            info['saved_draws_note'] = ('every tenth draw, float32; full precision draws '
                                        'streamed to RAM and used for scoring and convergence')
        return atomic(path, info)

    np.savez = compact
    driver.atomic_json = record
    driver.main()


if __name__ == '__main__':
    main()
