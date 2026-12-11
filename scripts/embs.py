#!/usr/bin/env python3
"""Local-only EMBS runner. Python 3.9+, no third-party dependencies."""
import argparse,csv,datetime,json,os,pathlib,re,subprocess,sys,signal,hashlib,fcntl
from campaign import Campaign, TESTS, result_directory, test_folder
ROOT=pathlib.Path(__file__).resolve().parents[1]
BACKENDS=json.loads((ROOT/'config/backends.json').read_text())
PROFILE=None
BIN_ROOT=ROOT/'bin'
def run(cmd,env,log,timeout=180):
    with log.open('a') as f:
        f.write('\n$ '+repr([str(x) for x in cmd])+'\n');f.flush()
        try:
            p=subprocess.Popen([str(x) for x in cmd],env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,start_new_session=True)
            try:
                out,_=p.communicate(timeout=timeout)
            except BaseException:
                try:os.killpg(p.pid,signal.SIGKILL)
                except ProcessLookupError:pass
                out,_=p.communicate();f.write(out or '');raise
        except OSError:raise
        f.write(out)
    if p.returncode:raise RuntimeError(f'exit {p.returncode}: {cmd[0]}')
    return out
def environment(base,b):
    prefix=(base/b['directory']).resolve();mpi=prefix/b.get('mpi','install')
    crypto=prefix/b['crypto'] if 'crypto' in b else None
    env=os.environ.copy()
    for k in list(env):
        if k.startswith(('MV2_','HYDRA_','MPICH_','OMPI_','I_MPI_')) or k in ('LD_PRELOAD','LD_AUDIT','CPATH','C_INCLUDE_PATH','CPLUS_INCLUDE_PATH','LIBRARY_PATH','OPENSSL_ia32cap','MPI_HOME','OPENSSL_HOME','BORINGSSL_HOME','SODIUM_HOME','CRYPTOPP_HOME'):env.pop(k,None)
    env.update(PATH=str(mpi/'bin')+':/usr/bin:/bin',LD_LIBRARY_PATH=str(mpi/'lib')+(':'+str(crypto) if crypto else ''),MV2_USE_SHARED_MEM='1',MV2_ENABLE_AFFINITY='1')
    return mpi,crypto,env
def linkage(path,lib,directory,env,log):
    out=run(['ldd',path],env,log)
    if 'not found' in out:raise RuntimeError('missing shared library')
    for line in out.splitlines():
        parts=line.split()
        if len(parts)>2 and parts[0].startswith(lib) and parts[1]=='=>':
            if pathlib.Path(parts[2]).resolve().parent==directory.resolve():return
    raise RuntimeError('incorrect/missing '+lib+' for '+str(path))
def build(base,name,b,mode,log,nonblocking=False,broadcast=False,allgather=False,alltoall=False,alltoallv=False,wait=False):
    if broadcast and name=='libsodium' and mode=='secure':raise RuntimeError('blocked unsafe secure Libsodium broadcast')
    mpi,crypto,env=environment(base,b)
    info=run([mpi/'bin/mpiname','-a'],env,log)
    if 'MVAPICH2 2.3' not in info:raise RuntimeError('expected MVAPICH2 2.3')
    if crypto and '--with-enc-lib='+b['option'] not in info:raise RuntimeError('backend configure mismatch')
    lib=mpi/'lib/libmpi.so'
    if 'not found' in run(['ldd',lib],env,log):raise RuntimeError('missing MPI dependency')
    if crypto:linkage(lib,b['library'],crypto,env,log)
    syms=run(['nm','-D','--defined-only',lib],env,log)
    symbols={s.split()[-1] for s in syms.splitlines() if s.split()}
    if crypto and not {'MPI_SEC_Send','MPI_SEC_Recv','init_crypto'}<=symbols:raise RuntimeError('missing secure API')
    if not crypto and any(s.startswith('MPI_SEC_') for s in symbols):raise RuntimeError('baseline contains secure APIs')
    if nonblocking and mode=='secure' and not {'MPI_SEC_Isend','MPI_SEC_Irecv','MPI_SEC_Waitall'}<=symbols:raise RuntimeError('missing nonblocking secure API')
    if broadcast and mode=='secure' and 'MPI_SEC_Bcast' not in symbols:raise RuntimeError('missing secure broadcast API')
    if allgather and mode=='secure' and 'MPI_SEC_Allgather' not in symbols:raise RuntimeError('missing secure allgather API')
    if alltoall and mode=='secure' and 'MPI_SEC_Alltoall' not in symbols:raise RuntimeError('missing secure alltoall API')
    if alltoallv and mode=='secure' and 'MPI_SEC_Alltoallv' not in symbols:raise RuntimeError('missing secure alltoallv API')
    if wait and mode=='secure' and not {'MPI_SEC_Isend','MPI_SEC_Irecv','MPI_SEC_Wait'}<=symbols:raise RuntimeError('missing secure wait API')
    exe=BIN_ROOT/name/mode/('embs_wt' if wait else 'embs_av' if alltoallv else 'embs_at' if alltoall else 'embs_ag' if allgather else 'embs_bc' if broadcast else 'embs_nb' if nonblocking else 'embs');exe.parent.mkdir(parents=True,exist_ok=True)
    run([mpi/'bin/mpicc','-O2','-std=c99',*(['-DSECURE_MPI'] if mode=='secure' else []),*(['-DENABLE_NONBLOCKING'] if nonblocking else []),*(['-DENABLE_BROADCAST'] if broadcast else []),*(['-DENABLE_ALLGATHER'] if allgather else []),*(['-DENABLE_ALLTOALL'] if alltoall else []),*(['-DENABLE_ALLTOALLV'] if alltoallv else []),*(['-DENABLE_WAIT'] if wait else []),ROOT/'src/embs.c','-o',exe],env,log)
    linkage(exe,'libmpi.so',mpi/'lib',env,log)
    if crypto:linkage(exe,b['library'],crypto,env,log)
    return mpi,env,exe
def launch(mpi,env,exe,log,test,ranks,n,w,it):
    out=run([mpi/'bin/mpiexec','-n',ranks,exe,test,n,w,it],env,log)
    if re.search(r'Tag Verify Failed|HashVerificationFailed|DATA MISMATCH|Decryption error|Authentication failed|Encryption failed|error in encryption|Decryption failed',out,re.I):raise RuntimeError('validation error')
    marker='EMBS_PASS,' if test in ('verify','nbverify','bcverify','agverify','atverify','avverify','wtverify') else 'EMBS_RESULT,'
    rows=[l.split(',')[1:] for l in out.splitlines() if l.startswith(marker)]
    if len(rows)!=1:raise RuntimeError('missing or duplicate result marker')
    row=rows[0]
    if test in ('verify','nbverify','bcverify','agverify','atverify','avverify','wtverify'):
        if row!=[str(n)]:raise RuntimeError('unexpected correctness marker')
    elif len(row)!=7 or row[:4]!=[test,str(ranks),str(n),str(it)]:raise RuntimeError('unexpected timing marker')
    return row
def main():
    global BACKENDS, PROFILE, BIN_ROOT
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('command',choices=['verify','build','run','report','list','profile'])
    p.add_argument('--root',type=pathlib.Path,default=ROOT.parent.parent,help='directory containing 01_Baseline etc.')
    p.add_argument('--backend',default=','.join(BACKENDS))
    p.add_argument('--test',choices=['pingpong','bandwidth','multipair','extended','nonblocking','broadcast','allgather','alltoall','alltoallv','wait'],default='pingpong')
    p.add_argument('--all',action='store_true')
    p.add_argument('--resume',type=pathlib.Path,help='resume an existing run with identical settings')
    p.add_argument('--ranks',default='2,4,8')
    p.add_argument('--max-size',type=int,default=1048576)
    p.add_argument('--warmup',type=int,default=20)
    p.add_argument('--iterations',type=int,default=100)
    p.add_argument('--repetitions',type=int,default=3)
    p.add_argument('--input',type=pathlib.Path,help='result directory for report')
    p.add_argument('--frequency',type=int,default=999,help='profile sampling frequency')
    p.add_argument('--profile',choices=['current','o3','o3-avx2','o3-avx512'],help='registered optimization profile')
    p.add_argument('--optimization-root',type=pathlib.Path,default=ROOT.parent.parent.parent/'Encrypted_MPI_Optimization_Lab')
    a=p.parse_args()
    result_root=ROOT/'results'
    if a.profile:
        from installer import PROFILES
        PROFILE=a.profile
        lab=a.optimization_root.resolve()
        try: registry=json.loads((lab/'config'/'installations.json').read_text())
        except (OSError,ValueError) as e:p.error(str(e))
        entries=registry.get(a.profile,{})
        requested=a.backend.split(',')
        unavailable=[n for n in requested if entries.get(n,{}).get('status')!='PASS']
        if unavailable:p.error('not verified in profile: '+','.join(unavailable))
        BACKENDS={n:entries[n] for n in requested}
        a.root=lab/PROFILES[a.profile][0]
        BIN_ROOT=lab/'results'/PROFILES[a.profile][0]/'_bin'
        result_root=lab/'results'/PROFILES[a.profile][0]
    if a.command=='profile':
        from hardware_profile import profile
        return profile(a,p,ROOT,BACKENDS,build,run,launch,result_root=result_root)
    if a.command=='list':
        catalog=json.loads((ROOT/'config/tests.json').read_text())
        print(f'{"TEST":<16} {"STATUS":<14} DIRECTORY / DESCRIPTION')
        for t in catalog:print(f"{t['id']:<16} {t['status']:<14} {t['folder']} / {t['description']}")
        return 0
    if a.command=='report':
        if not a.input:p.error('report requires --input')
        return subprocess.call([sys.executable,str(ROOT/'analysis/report.py'),str(a.input)])
    if a.test=='extended':
        if a.all:p.error('extended cannot be combined with --all')
        if a.ranks=='2,4,8':a.ranks='16,24,32,48'
        a.test='multipair'
        if max(map(int,a.ranks.split(',')))<=8:p.error('extended requires at least one rank count above 8')
    if a.test=='nonblocking':
        if a.all:p.error('nonblocking is an explicit experimental test; do not combine with --all')
        if a.max_size>65536:p.error('nonblocking requires --max-size <= 65536')
        if a.ranks not in ('2','2,4,8'):p.error('nonblocking uses exactly two ranks')
        a.ranks='2'
    if a.test=='broadcast':
        if a.all:p.error('broadcast is explicit; do not combine with --all')
        if a.max_size>65536:p.error('broadcast requires --max-size <= 65536')
        if any(n not in ('2','4','8') for n in a.ranks.split(',')):p.error('broadcast supports ranks 2,4,8 only')
    if a.test=='allgather':
        if a.all:p.error('allgather is explicit; do not combine with --all')
        if a.max_size>65536:p.error('allgather requires --max-size <= 65536')
        if any(n not in ('2','4','8') for n in a.ranks.split(',')):p.error('allgather supports ranks 2,4,8 only')
    if a.test=='alltoall':
        if a.all:p.error('alltoall is explicit; do not combine with --all')
        if a.max_size>65536:p.error('alltoall requires --max-size <= 65536')
        if any(n not in ('2','4','8') for n in a.ranks.split(',')):p.error('alltoall supports ranks 2,4,8 only')
    if a.test=='alltoallv':
        if a.all:p.error('alltoallv is explicit; do not combine with --all')
        if a.max_size>65536:p.error('alltoallv requires --max-size <= 65536')
        if any(n not in ('2','4','8') for n in a.ranks.split(',')):p.error('alltoallv supports ranks 2,4,8 only')
    if a.test=='wait':
        if a.all:p.error('wait is explicit; do not combine with --all')
        if a.max_size>65536:p.error('wait requires --max-size <= 65536')
        if a.ranks!='2':p.error('wait uses exactly two ranks')
    names=a.backend.split(',')
    if any(n not in BACKENDS for n in names):p.error('unknown backend')
    if not 1<=a.max_size<=1048576 or a.warmup<0 or a.iterations<1 or a.repetitions<1:p.error('invalid limits')
    ranks=[int(n) for n in a.ranks.split(',')]
    if any(n<2 or n%2 or n>len(os.sched_getaffinity(0)) for n in ranks):p.error('ranks must be even and fit current CPU affinity')
    if len(set(names))!=len(names) or len(set(ranks))!=len(ranks):p.error('duplicate backend or rank')
    if a.resume and a.command!='run':p.error('--resume requires run')
    dest=a.resume.resolve() if a.resume else result_directory(result_root,a.command,a.test,a.all,ranks,a.max_size)
    if not a.resume:dest.mkdir(parents=True)
    if not dest.is_dir():p.error('missing resume directory')
    lock=(dest/'.lock').open('a')
    try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    except BlockingIOError:p.error('run already active')
    tests=TESTS if a.all else [a.test]
    settings=dict(command=a.command,root=str(a.root.resolve()),backends=names,tests=tests,ranks=ranks,max_size=a.max_size,warmup=a.warmup,iterations=a.iterations,repetitions=a.repetitions)
    if a.profile:settings['profile']=a.profile;settings['registered_backends']=BACKENDS
    settings['source_sha256']=hashlib.sha256(b''.join((ROOT/x).read_bytes() for x in ('src/embs.c','scripts/embs.py','scripts/campaign.py','config/backends.json','config/tests.json','analysis/report.py'))).hexdigest()
    campaign=Campaign(dest,settings,bool(a.resume))
    print('Results:',dest,flush=True)
    sizes=[2**i for i in range(21) if 2**i<=a.max_size]
    checks=[n for n in sizes if n in (1,16,64,256,1024,4096,16384,65536,262144,1048576)]
    failures=0
    for name in names:
        b=BACKENDS[name]
        for mode in (['normal','secure'] if 'crypto' in b else ['normal']):
            log=dest/'04_Logs'/f'build_verify_{name}_{mode}.log'
            if a.test in ('broadcast','wait') and name=='libsodium' and mode=='secure':
                detail=('Known upstream and local source int* versus unsigned long long* decrypt length defect; not executed' if a.test=='broadcast' else 'Upstream Wait passes unsigned long* rather than required unsigned long long*; conservatively blocked pending local source verification')
                log.write_text(detail+'\n')
                campaign.status(name,mode,'BLOCKED',detail)
                print(name,mode,'BLOCKED',detail,flush=True)
                failures+=1
                continue
            try:
                mpi,env,exe=build(a.root,name,b,mode,log,a.test=='nonblocking',a.test=='broadcast',a.test=='allgather',a.test=='alltoall',a.test=='alltoallv',a.test=='wait')
                if a.command!='build':
                    if a.test in ('broadcast','allgather','alltoall','alltoallv'):
                        for r in ranks:
                            for n in sizes:launch(mpi,env,exe,log,'avverify' if a.test=='alltoallv' else 'atverify' if a.test=='alltoall' else 'agverify' if a.test=='allgather' else 'bcverify',r,n,0,1)
                    else:
                        for n in (sizes if a.test in ('nonblocking','wait') else checks):launch(mpi,env,exe,log,'wtverify' if a.test=='wait' else 'nbverify' if a.test=='nonblocking' else 'verify',2,n,0,1)
                if a.command=='run':
                    for test in tests:
                        for r in (ranks if test in ('multipair','broadcast','allgather','alltoall','alltoallv') else [2]):
                            for n in sizes:
                                for rep in range(1,a.repetitions+1):
                                    key=(name,mode,rep,test,r,n)
                                    if campaign.done(key):continue
                                    row=launch(mpi,env,exe,campaign.test_log(test,name,mode),test,r,n,a.warmup,a.iterations)
                                    campaign.record(key,row)
                campaign.status(name,mode,'PASS','')
                print(name,mode,'PASS',flush=True)
            except (OSError,RuntimeError,ValueError,subprocess.TimeoutExpired) as e:
                failures+=1;campaign.status(name,mode,'FAIL',str(e));print(name,mode,'FAIL',e,flush=True)
    campaign.export()
    if a.command=='run':
        report_dirs=[dest]
        if len(tests)>1:report_dirs.extend(dest/test_folder(t,ranks) for t in tests)
        for folder in report_dirs:
            rc=subprocess.call([sys.executable,str(ROOT/'analysis/report.py'),str(folder)])
            failures+=bool(rc)
    return int(bool(failures))
if __name__=='__main__':sys.exit(main())
