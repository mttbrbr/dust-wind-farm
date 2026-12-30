#!/usr/bin/env python3
"""Run the long DUST cases sequentially and keep a readable campaign status."""
import argparse
import csv
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
DIRECTORY=ROOT/'runs/campaign-workstation'
CASES=('staggered-workstation','isolated-workstation','aligned-workstation')

def save(state):
    state['updated_utc']=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime())
    temporary=DIRECTORY/'status.json.tmp'
    temporary.write_text(json.dumps(state,indent=2)+'\n')
    temporary.replace(DIRECTORY/'status.json')

def worker(a):
    DIRECTORY.mkdir(parents=True,exist_ok=True)
    lock=DIRECTORY/'worker.lock'
    try:
        fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY)
    except FileExistsError:
        raise SystemExit('Campaign already started; check status and lock before trying again.')
    os.write(fd,str(os.getpid()).encode());os.close(fd)
    state={'state':'running','threads':a.threads,'profile':'workstation','case_order':list(CASES),'completed_cases':[]}
    save(state)
    process=None
    def stop_handler(signum,frame):
        (DIRECTORY/'stop-requested').touch()
    signal.signal(signal.SIGTERM,stop_handler)
    signal.signal(signal.SIGINT,stop_handler)
    try:
        for case in CASES:
            dest=ROOT/'runs'/case
            if (dest/'execution.json').exists() and json.loads((dest/'execution.json').read_text()).get('state')=='complete':
                state['completed_cases'].append(case);save(state);continue
            if any((dest/'Output').iterdir()):
                raise RuntimeError(f'{case}: partial results present; kept for restart, nothing overwritten')
            state.update(active_case=case,case_status={});save(state)
            with (dest/'logs/campaign-runner.log').open('w') as log:
                process=subprocess.Popen([sys.executable,str(ROOT/'scripts/study.py'),'run',case,'--threads',str(a.threads),
                                          '--memory-gib','54','--min-free-disk-gib','16'],cwd=ROOT,
                                         stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
                while process.poll() is None:
                    status=dest/'status.json'
                    if status.exists():
                        try:state['case_status']=json.loads(status.read_text())
                        except json.JSONDecodeError:pass
                    save(state)
                    if (DIRECTORY/'stop-requested').exists():
                        os.killpg(process.pid,signal.SIGTERM)
                        try:process.wait(timeout=20)
                        except subprocess.TimeoutExpired:os.killpg(process.pid,signal.SIGKILL);process.wait()
                        state['state']='stopped';state['note']='Results and checkpoints kept';save(state)
                        return
                    time.sleep(2)
                if process.returncode:
                    raise RuntimeError(f'{case}: code {process.returncode}, see logs/campaign-runner.log')
                state['completed_cases'].append(case);save(state)
        subprocess.run([sys.executable,str(ROOT/'scripts/study.py'),'compare',CASES[0],CASES[2],CASES[1],
                        '--output','workstation-comparison.md'],cwd=ROOT,check=True)
        export=ROOT/'reports/workstation-results'
        export.mkdir(exist_ok=True)
        for case in CASES:
            dest=ROOT/'runs'/case
            for name in ('metrics.csv','summary.json','execution.json','case.json'):
                shutil.copyfile(dest/name,export/f'{case}-{name}')
        state.update(state='complete',active_case=None,report='reports/workstation-comparison.md');save(state)
    except Exception as error:
        state.update(state='failed',error=str(error));save(state)
        raise
    finally:
        lock.unlink(missing_ok=True)

def status():
    path=DIRECTORY/'status.json'
    if not path.exists():raise SystemExit('Campaign not started yet')
    print(path.read_text())

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest='command',required=True)
    run=sub.add_parser('worker');run.add_argument('--threads',type=int,default=12)
    sub.add_parser('status');sub.add_parser('stop')
    a=parser.parse_args()
    if a.command=='worker':worker(a)
    elif a.command=='status':status()
    else:
        if not (DIRECTORY/'worker.lock').exists():raise SystemExit('No active campaign')
        (DIRECTORY/'stop-requested').touch();print('Stop requested; checkpoints will be kept')

if __name__=='__main__':main()
