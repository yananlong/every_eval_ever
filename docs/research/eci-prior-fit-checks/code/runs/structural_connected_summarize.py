"""Summarize the intact curve fits and the connected-testlet replacement."""

from pathlib import Path

import structural_summarize as summary


def main():
    root = Path('eci_work/structural_repairs/merged')
    fits = root / 'fits'
    fits.mkdir(parents=True, exist_ok=True)
    links = {fits / 'curve': '../../fits/curve',
             fits / 'testlet': '../../connected/fits/testlet',
             fits / 'combined': '../../connected/fits/combined',
             root / 'smoke': '../connected/smoke'}
    for path, target in links.items():
        if path.is_symlink():
            if str(path.readlink()) != target:
                raise RuntimeError(f'Unexpected existing link {path}')
        elif path.exists():
            raise RuntimeError(f'Unexpected existing path {path}')
        else:
            path.symlink_to(target, target_is_directory=True)
    summary.ROOT = root
    summary.main()


if __name__ == '__main__':
    main()
