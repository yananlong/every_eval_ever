"""Run a short finite-state check of the connected testlet model."""

from pathlib import Path

import structural_connected_fit as connected
import structural_fit as driver
from repair_pilot import digest


def main():
    nuts = driver.NUTS
    atomic = driver.atomic_json
    def short_nuts(*args, **kwargs):
        kwargs['max_tree_depth'] = 6
        return nuts(*args, **kwargs)
    def record(path, data):
        data.update(warmup=8, draws=8, max_tree_depth=6,
                    connected_smoke_sha256=digest(Path(__file__)),
                    depth_hits_not_measured_for_fast_smoke=True)
        return atomic(path, data)
    driver.NUTS = short_nuts
    driver.atomic_json = record
    connected.main()


if __name__ == '__main__':
    main()
