"""Run a bounded, resumable queue of boundary refit experiments."""

import fcntl
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import boundary_ppc as bp

DRIVER = Path(__file__).with_name('boundary_ppc_refit.py')
ARMS = ('L3', 'L0')
SLOTS = [list(range(16 + 8*i, 24 + 8*i)) for i in range(12)]
TIMEOUT = 4 * 60 * 60


def path_for(arm, r, suffix='.json'):
    return bp.ROOT / f'boundary_ppc_refit_{arm}_{r:03d}{suffix}'


def locked(path):
    with path.open('a') as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return True
        fcntl.flock(f, fcntl.LOCK_UN)
        return False


def disk_bytes():
    return sum(p.stat().st_size for p in bp.ROOT.rglob('*') if p.is_file())


def rss(pid):
    try:
        for line in Path(f'/proc/{pid}/status').read_text().splitlines():
            if line.startswith('VmRSS:'):
                return int(line.split()[1]) * 1024
    except FileNotFoundError:
        pass
    return 0


def memory_available():
    for line in Path('/proc/meminfo').read_text().splitlines():
        if line.startswith('MemAvailable:'):
            return int(line.split()[1]) * 1024
    return 0


def status_counts(arm):
    completed = errors = converged = 0
    for r in range(199):
        path = path_for(arm, r)
        if path.exists():
            item = json.loads(path.read_text())
            if item['status'] == 'complete':
                completed += 1
                converged += bool(item['converged'])
            else:
                errors += 1
    return dict(finished=completed+errors, completed=completed, converged=converged,
                nonconverged=completed-converged, errors=errors, target=199)


def choose(arm, active):
    assigned = {(v['arm'], v['r']) for v in active.values()}
    for r in range(199):
        if not path_for(arm, r).exists() and (arm, r) not in assigned:
            if not locked(path_for(arm, r, '.lock')):
                return r
    return None


def save(value):
    path = bp.ROOT / 'boundary_ppc_queue_status.json'
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(value, indent=2) + '\n')
    tmp.replace(path)


def main():
    bp.ROOT.mkdir(parents=True, exist_ok=True)
    lock = (bp.ROOT / 'boundary_ppc_queue.lock').open('a')
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        raise SystemExit('Queue is already running')
    running = {}
    start = time.monotonic()
    reason = 'running'
    while True:
        for slot, job in list(running.items()):
            proc = job['process']
            expired = time.monotonic() - job['started'] > TIMEOUT
            if expired and proc.poll() is None:
                proc.terminate()
            code = proc.poll()
            if code is None:
                continue
            job['log'].close()
            result = path_for(job['arm'], job['r'])
            if not result.exists():
                result.write_text(json.dumps(dict(arm=job['arm'], r=job['r'], R=199,
                    status='error', converged=False, smoke=False, returncode=code,
                    error='timeout' if expired else 'worker exited without a result'), indent=2) + '\n')
            print('finished', job['arm'], job['r'], 'exit', code, flush=True)
            del running[slot]
        counts = {arm: status_counts(arm) for arm in ARMS}
        pilots = {arm: path_for(arm, 0) for arm in ARMS}
        pilot_error = any(p.exists() and json.loads(p.read_text())['status'] != 'complete' for p in pilots.values())
        pilot_done = all(p.exists() and json.loads(p.read_text())['status'] == 'complete' for p in pilots.values())
        own_memory = sum(rss(x['process'].pid) for x in running.values())
        active_locks = {path_for(j['arm'], j['r'], '.lock') for j in running.values()}
        orphans = [str(p) for p in bp.ROOT.glob('boundary_ppc_refit_L[03]_[0-9][0-9][0-9].lock')
                   if p not in active_locks and locked(p)]
        used = disk_bytes()
        free = shutil.disk_usage(bp.ROOT).free
        safe = used < 340 * 1024**2 and free > 600 * 1024**2 and own_memory < 110 * 1024**3 and memory_available() > 30 * 1024**3
        if pilot_error:
            reason = 'pilot_error_paused'
        elif (bp.ROOT / 'boundary_ppc_queue_stop').exists():
            reason = 'stop_file'
        elif not safe:
            reason = 'resource_limit_paused'
        elif orphans:
            reason = 'waiting_for_workers_from_previous_queue'
        else:
            reason = 'running'
            for slot in range(len(SLOTS)):
                if slot in running:
                    continue
                if not pilot_done and slot > 1:
                    continue
                arm = ('L3' if slot == 0 else 'L0') if not pilot_done else ('L3' if slot < 9 else 'L0')
                r = choose(arm, running)
                if r is None and pilot_done:
                    arm = 'L0' if arm == 'L3' else 'L3'
                    r = choose(arm, running)
                if r is None or (not pilot_done and r != 0):
                    continue
                log_path = bp.ROOT / f'boundary_ppc_refit_{arm}_{r:03d}.log'
                log = log_path.open('a')
                cpu = ','.join(map(str, SLOTS[slot]))
                proc = subprocess.Popen(['taskset', '-c', cpu, sys.executable, '-u', str(DRIVER), arm, '--r', str(r)],
                                        stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
                running[slot] = dict(process=proc, log=log, started=time.monotonic(), arm=arm, r=r)
                print('started', arm, r, 'slot', slot, 'cpu', cpu, 'pid', proc.pid, flush=True)
        snapshot = dict(reason=reason, pilot_complete=pilot_done, counts=counts,
                        running=[dict(slot=s, arm=j['arm'], r=j['r'], pid=j['process'].pid,
                                      elapsed_seconds=round(time.monotonic()-j['started']),
                                      cpus=SLOTS[s], rss_bytes=rss(j['process'].pid))
                                 for s, j in running.items()],
                        output_bytes=used, filesystem_free_bytes=free,
                        orphan_worker_locks=orphans,
                        own_worker_rss_bytes=own_memory, memory_available_bytes=memory_available(),
                        uptime_seconds=round(time.monotonic()-start),
                        note='Refit references are interim until at least 150 converged per arm.')
        save(snapshot)
        if reason in ('stop_file', 'pilot_error_paused') and not running:
            print('stopped', reason, flush=True)
            break
        if all(v['finished'] == 199 for v in counts.values()) and not running:
            print('finished queue', flush=True)
            break
        time.sleep(15)


if __name__ == '__main__':
    main()
