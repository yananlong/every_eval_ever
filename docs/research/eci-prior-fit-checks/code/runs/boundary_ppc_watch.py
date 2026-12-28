"""Refresh interim calibration summaries as refit attempts finish."""

import json
import subprocess
import sys
import time
from pathlib import Path

import boundary_ppc as bp


def main():
    previous = {}
    driver = Path(__file__).with_name('boundary_ppc_calibrate.py')
    while True:
        done = {}
        for arm in ('L0', 'L1', 'L3'):
            files = [bp.ROOT / f'boundary_ppc_refit_{arm}_{r:03d}.json' for r in range(199)]
            signature = tuple((p.name, p.stat().st_mtime_ns) for p in files if p.exists())
            done[arm] = len(signature)
            result = bp.ROOT / f'boundary_ppc_refit_{arm}_calibration.json'
            observed = bp.ROOT / f'boundary_ppc_refit_{arm}_observed.json'
            if observed.exists() and (signature != previous.get(arm) or not result.exists()):
                run = subprocess.run(['taskset', '-c', '0-1', sys.executable, str(driver), arm],
                                     stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
                if run.returncode == 0:
                    previous[arm] = signature
                    print('updated', arm, len(signature), flush=True)
                else:
                    print('calibration error', arm, run.stderr, flush=True)
        status = bp.ROOT / 'boundary_ppc_watch_status.json'
        status.write_text(json.dumps(dict(finished=done, target=199,
            note='Summaries update after results change; each remains interim until 150 converged.'), indent=2) + '\n')
        if all(n == 199 for n in done.values()):
            break
        time.sleep(60)


if __name__ == '__main__':
    main()
