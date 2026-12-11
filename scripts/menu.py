#!/usr/bin/env python3
"""Interactive frontend. All execution is delegated to the existing EMBS CLI."""
import csv
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys

from installer import PROFILES, NAMES

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / 'config/local.json'
TESTS = {
    'pingpong':'Ping-Pong Latency', 'bandwidth':'Sequential Bandwidth',
    'multipair':'Multi-Pair Bandwidth', 'extended':'Extended Scalability',
    'nonblocking':'Nonblocking Communication', 'broadcast':'Broadcast',
    'allgather':'Allgather', 'alltoall':'Alltoall', 'alltoallv':'Alltoallv',
    'wait':'Nonblocking Wait',
}

class Back(Exception):
    pass

def choose(title, options, multiple=False):
    while True:
        print('\n'+title)
        for i, (_, label) in enumerate(options, 1):
            print(f'[{i:02d}] {label}')
        if multiple:
            print(f'[{len(options)+1:02d}] All')
        print('[00] Back / Exit')
        raw = input('Enter choices (comma separated): ' if multiple else 'Enter choice: ').strip()
        if raw in ('0','00'):
            raise Back()
        if multiple and raw.lower() in ('all', str(len(options)+1)):
            return [k for k,_ in options]
        try:
            ids = list(dict.fromkeys(int(x.strip()) for x in raw.split(',')))
            if ids and all(1 <= i <= len(options) for i in ids) and (multiple or len(ids)==1):
                values = [options[i-1][0] for i in ids]
                return values if multiple else values[0]
        except ValueError:
            pass
        print('Invalid selection. Try again.')

def ask(label, default, convert=str, valid=lambda x:True):
    while True:
        raw = input(f'{label} [{default}]: ').strip()
        if raw.lower() == 'back':
            raise Back()
        try:
            value = convert(raw or str(default))
            if valid(value):
                return value
        except (ValueError, TypeError):
            pass
        print('Invalid value. Type back to return.')

def confirm(message):
    return input(message+' [y/N]: ').strip().lower() in ('y','yes')

def path_value(value):
    return str(Path(value).expanduser().resolve())

def defaults():
    old=ROOT.parent.parent
    return dict(current_root=str(old), optimization_root=str(old.parent/'Encrypted_MPI_Optimization_Lab'),
                source_root=str(old.parent/'encrypted-mvapich2-2.3'),
                baseline_source=str(old/'01_Baseline/sources/mvapich2-2.3'),
                jobs=min(40,len(os.sched_getaffinity(0))), max_size=65536,
                ranks='2,4,8', warmup=20, iterations=100, repetitions=3, frequency=999)

def load_config():
    data=defaults()
    if CONFIG.exists():
        saved=json.loads(CONFIG.read_text())
        if not isinstance(saved,dict):
            raise ValueError('local.json must contain a JSON object')
        data.update(saved)
    return data

def setup(c):
    print('\nLOCAL CONFIGURATION (saved only on this machine)')
    print('Press Enter to accept a value; type back to cancel.')
    old=ask('Existing installations root',c['current_root'],path_value)
    changed=old!=c['current_root']
    new=ask('Optimization installation root',c['optimization_root'],path_value)
    source=ask('Original encrypted MPI source',str(Path(old).parent/'encrypted-mvapich2-2.3') if changed else c['source_root'],path_value)
    baseline=ask('Original normal MPI source',str(Path(old)/'01_Baseline/sources/mvapich2-2.3') if changed else c['baseline_source'],path_value)
    n=dict(c,current_root=old,optimization_root=new,source_root=source,baseline_source=baseline)
    n['jobs']=ask('Compilation jobs',c['jobs'],int,lambda x:1<=x<=len(os.sched_getaffinity(0)))
    n['max_size']=ask('Default maximum message bytes',c['max_size'],int,lambda x:1<=x<=1048576)
    n['warmup']=ask('Default warmup',c['warmup'],int,lambda x:x>=0)
    n['iterations']=ask('Default iterations',c['iterations'],int,lambda x:x>0)
    n['repetitions']=ask('Default repetitions',c['repetitions'],int,lambda x:x>0)
    if not Path(old).is_dir():
        print('Warning: existing installation root does not exist.')
    for key in ('source_root','baseline_source'):
        if not Path(n[key]).is_dir(): print('Warning: missing source:',n[key])
    if not confirm('Save configuration'):
        return c
    CONFIG.parent.mkdir(parents=True,exist_ok=True)
    temp=CONFIG.with_suffix('.json.tmp')
    temp.write_text(json.dumps(n,indent=2)+'\n')
    temp.replace(CONFIG)
    print('Saved:',CONFIG)
    return n

def call(args, confirm_run=True):
    cmd=[str(ROOT/'embs.sh'),*map(str,args)]
    print('\nCommand:',shlex.join(cmd),flush=True)
    if confirm_run and not confirm('Proceed'):
        return None
    rc=subprocess.call(['bash',*cmd])
    print('Exit status:',rc,flush=True)
    return rc

def install_args(c):
    return ['--current-root',c['current_root'],'--optimization-root',c['optimization_root'],
            '--source-root',c['source_root'],'--baseline-source',c['baseline_source'],
            '--jobs',str(c['jobs'])]

def install_menu(c):
    while True:
        try:
            mode=choose('INSTALLATION MANAGER',[
                ('install','Select profiles and install'),('current','Inspect current compilation'),
                ('dry','Preview installation (dry run)'),('retry','Retry incomplete/failed installations'),
                ('status','Installation status'),('report','Compilation summary')])
            if mode in ('status','report'):
                call(['--install-status' if mode=='status' else '--compilation-report',
                      '--optimization-root',c['optimization_root']],False)
                continue
            profiles=['current'] if mode=='current' else choose('SELECT COMPILATION PROFILES',
                [(k,v[0]+' ('+(' '.join(v[2]) or 'inspect existing')+')') for k,v in PROFILES.items()],True)
            names=choose('SELECT MPI IMPLEMENTATIONS',list(NAMES.items()),True)
            jobs=ask('Parallel compilation jobs',c['jobs'],int,lambda x:1<=x<=len(os.sched_getaffinity(0)))
            args=['--install-resume' if mode=='retry' else '--install',*install_args(dict(c,jobs=jobs)),
                  '--profiles',','.join(profiles),'--backends',','.join(names),'--yes']
            if mode=='dry': args.append('--dry-run')
            call(args,mode!='dry')
        except Back:
            return

def available(c):
    p=Path(c['optimization_root'])/'config/installations.json'
    return json.loads(p.read_text()) if p.is_file() else {}

def benchmark_menu(c,command):
    registry=available(c)
    opts=[('legacy','Existing installations (original EMBS mode)')]
    for k,v in PROFILES.items():
        count=sum(b.get('status')=='PASS' for b in registry.get(k,{}).values())
        if count: opts.append((k,f'{v[0]} ({count} verified)'))
    profiles=choose('SELECT AVAILABLE COMPILATION PROFILES',opts,True)
    allowed=[n for n in NAMES if all(p=='legacy' or registry[p].get(n,{}).get('status')=='PASS' for p in profiles)]
    if not allowed:
        print('No common verified backends; select profiles separately.'); return
    names=choose('SELECT MPI IMPLEMENTATIONS',[(n,NAMES[n]) for n in allowed],True)
    tests=choose('SELECT TESTS',[(k,v) for k,v in TESTS.items() if command!='profile' or k in ('pingpong','bandwidth')],True)
    jobs=[]
    for test in tests:
        if test in ('nonblocking','wait','pingpong','bandwidth') or command=='profile':
            ranks='2'
        else:
            default='16,24,32,48' if test=='extended' else c['ranks']
            def valid_ranks(s):
                vals=[int(x) for x in s.split(',')]
                if not vals or len(set(vals))!=len(vals): return False
                if not all(2<=x<=len(os.sched_getaffinity(0)) and x%2==0 for x in vals): return False
                if test in ('broadcast','allgather','alltoall','alltoallv'): return all(x in (2,4,8) for x in vals)
                return test!='extended' or max(vals)>8
            ranks=ask(f'{test}: MPI ranks',default,str,valid_ranks)
        cap=65536 if test in ('nonblocking','wait','broadcast','allgather','alltoall','alltoallv') else 1048576
        size=ask(f'{test}: maximum message bytes',min(c['max_size'],cap),int,lambda x:1<=x<=cap)
        common=['--test',test,'--ranks',ranks,'--max-size',str(size)]
        if command!='verify':
            for key,low in (('warmup',0),('iterations',1),('repetitions',1)):
                val=ask(f'{test}: {key}',c[key],int,lambda x:x>=low)
                common+=['--'+key,str(val)]
        if command=='profile':
            freq=ask('Sampling frequency (Hz)',c['frequency'],int,lambda x:x>0)
            common+=['--frequency',str(freq)]
        for p in profiles:
            args=[command,*common,'--backend',','.join(names)]
            if p=='legacy': args+=['--root',c['current_root']]
            else: args+=['--profile',p,'--optimization-root',c['optimization_root']]
            jobs.append(args)
    print(f'\n{len(jobs)} independent campaigns; results remain separate.')
    for args in jobs: print(shlex.join(args))
    if not confirm('Start selected campaigns'):
        return
    for args in jobs:
        rc=call(args,False)
        if rc and not confirm('Campaign returned nonzero. Continue remaining campaigns'):
            break

def reports(c):
    folder=Path(ask('Result directory',str(Path(c['optimization_root'])/'results'),path_value))
    if not (folder/'measurements.csv').is_file():
        print('Select a specific run directory containing measurements.csv.'); return
    call(['report','--input',str(folder)])

def comparison(c):
    # Summarize matched throughput measurements only, using per-configuration medians.
    from statistics import median
    import datetime
    groups={}
    for p in choose('SELECT PROFILES FOR COMPARISON',[(k,v[0]) for k,v in PROFILES.items()],True):
        d=Path(ask(f'{p}: exact run directory',str(Path(c['optimization_root'])/'results'/PROFILES[p][0]),path_value))
        file=d/'measurements.csv'
        if not file.is_file(): print('Missing:',file); return
        with file.open(newline='') as f:
            reader=csv.DictReader(f)
            rows=list(reader)
        if not rows: print('No measurements:',file); return
        # Preserve complete source rows for review, rather than infer unknown metric columns.
        groups[p]=(d,rows)
    print('Selected run directories:')
    for p,(d,rows) in groups.items(): print(p,d,len(rows),'rows')
    print('Cross-profile speedups require matched test settings and successful status.')
    print('Use Report Generation for each selected run; no automatic cross-profile speedup is claimed.')

def main():
    c=load_config()
    print('\nEncrypted MPI Benchmark Suite (EMBS)')
    if not CONFIG.exists():
        print('First run: configure paths once. Type back to use inferred defaults temporarily.')
        try: c=setup(c)
        except Back: pass
    while True:
        try:
            print('\n'+'='*54+'\n       ENCRYPTED MPI BENCHMARK SUITE (EMBS)\n'+'='*54)
            action=choose('MAIN MENU',[
                ('install','Installation Manager'),('verify','Correctness Verification'),
                ('run','Performance Benchmarking'),('profile','Hardware Profiling'),
                ('flags','Compilation Analysis'),('compare','Comparative Performance Analysis (run selection)'),
                ('report','Report Generation'),('status','Installation Status'),
                ('system','System Information'),('setup','Configuration / Settings')])
        except (Back,EOFError,KeyboardInterrupt):
            print('\nExiting EMBS.'); return 0
        try:
            if action=='install': install_menu(c)
            elif action in ('verify','run','profile'): benchmark_menu(c,action)
            elif action in ('flags','status'):
                call(['--compilation-report' if action=='flags' else '--install-status',
                      '--optimization-root',c['optimization_root']],False)
            elif action=='report': reports(c)
            elif action=='compare': comparison(c)
            elif action=='system':
                subprocess.call(['lscpu']); subprocess.call(['free','-h'])
                subprocess.call(['gcc','--version'])
            elif action=='setup': c=setup(c)
        except Back:
            pass
        except (EOFError,KeyboardInterrupt):
            print('\nReturning to main menu.')
        except (OSError,ValueError,KeyError,TypeError) as e:
            print('Error:',e)

if __name__=='__main__':
    try:
        sys.exit(main())
    except (EOFError,KeyboardInterrupt):
        sys.exit(0)
    except (OSError,ValueError) as e:
        print('Configuration error:',e,file=sys.stderr)
        sys.exit(1)
