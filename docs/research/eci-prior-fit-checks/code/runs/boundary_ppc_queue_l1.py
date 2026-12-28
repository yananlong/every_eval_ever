"""Run the optional L1 refits on spare CPUs without delaying the main queue."""

import fcntl
import json
import shutil
import subprocess
import sys
import time

import boundary_ppc as bp
import boundary_ppc_queue as q


def main():
    lock = (bp.ROOT / 'boundary_ppc_queue_L1.lock').open('a')
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        raise SystemExit('L1 queue is already running')
    slots = [list(range(8, 16)), *q.SLOTS]
    running = {}
    start = time.monotonic()
    while True:
        for slot, job in list(running.items()):
            proc = job['process']
            expired = time.monotonic() - job['started'] > q.TIMEOUT
            if expired and proc.poll() is None:
                proc.terminate()
            code = proc.poll()
            if code is None:
                continue
            job['log'].close()
            result = q.path_for('L1', job['r'])
            if not result.exists():
                result.write_text(json.dumps(dict(arm='L1', r=job['r'], R=199,
                    status='error', converged=False, smoke=False, returncode=code,
                    error='timeout' if expired else 'worker exited without a result'), indent=2) + '\n')
            print('finished L1', job['r'], 'exit', code, flush=True)
            del running[slot]
        counts = q.status_counts('L1')
        pilot = q.path_for('L1', 0)
        pilot_record = json.loads(pilot.read_text()) if pilot.exists() else None
        pilot_error = pilot_record is not None and pilot_record['status'] != 'complete'
        primary_path = bp.ROOT / 'boundary_ppc_queue_status.json'
        primary = json.loads(primary_path.read_text()) if primary_path.exists() else {}
        primary_done = bool(primary.get('counts')) and all(
            x['finished'] == 199 for x in primary['counts'].values()) and not primary.get('running')
        active_locks = {q.path_for('L1', j['r'], '.lock') for j in running.values()}
        orphans = [str(p) for p in bp.ROOT.glob('boundary_ppc_refit_L1_[0-9][0-9][0-9].lock')
                   if p not in active_locks and q.locked(p)]
        used = q.disk_bytes()
        free = shutil.disk_usage(bp.ROOT).free
        rss = sum(q.rss(j['process'].pid) for j in running.values())
        primary_rss = primary.get('own_worker_rss_bytes', 0)
        safe = (used < 340*1024**2 and free > 600*1024**2
                and rss + primary_rss < 110*1024**3 and q.memory_available() > 30*1024**3)
        reason = ('pilot_error_paused' if pilot_error else
                  'stop_file' if (bp.ROOT / 'boundary_ppc_queue_stop').exists() else
                  'resource_limit_paused' if not safe else
                  'waiting_for_workers_from_previous_queue' if orphans else 'running')
        if reason == 'running':
            for slot in range(len(slots) if primary_done and pilot_record else 1):
                if slot in running:
                    continue
                r = q.choose('L1', running)
                if r is None:
                    continue
                log = (bp.ROOT / f'boundary_ppc_refit_L1_{r:03d}.log').open('a')
                cpu = ','.join(map(str, slots[slot]))
                proc = subprocess.Popen(['taskset', '-c', cpu, sys.executable, '-u',
                    str(q.DRIVER), 'L1', '--r', str(r)], stdout=log, stderr=subprocess.STDOUT,
                    stdin=subprocess.DEVNULL)
                running[slot] = dict(process=proc, log=log, started=time.monotonic(), arm='L1', r=r)
                print('started L1', r, 'slot', slot, 'cpu', cpu, 'pid', proc.pid, flush=True)
        status = dict(reason=reason, counts=counts, primary_complete=primary_done,
                      running=[dict(slot=s, r=j['r'], pid=j['process'].pid,
                                    cpus=slots[s], elapsed_seconds=round(time.monotonic()-j['started']),
                                    rss_bytes=q.rss(j['process'].pid)) for s, j in running.items()],
                      orphan_worker_locks=orphans, output_bytes=used, filesystem_free_bytes=free,
                      uptime_seconds=round(time.monotonic()-start),
                      note='L1 uses spare CPUs until both priority arms finish; fewer than 150 converged is interim.')
        path = bp.ROOT / 'boundary_ppc_queue_L1_status.json'
        tmp = path.with_suffix('.tmp')
        tmp.write_text(json.dumps(status, indent=2) + '\n')
        tmp.replace(path)
        if reason in ('stop_file', 'pilot_error_paused') and not running:
            break
        if counts['finished'] == 199 and not running:
            break
        time.sleep(15)


if __name__ == '__main__':
    main()
