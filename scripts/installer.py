#!/usr/bin/env python3
"""Interactive, isolated research builds for EMBS (Linux, Python 3.9+)."""
import argparse, csv, hashlib, json, os, pathlib, re, shlex, shutil, subprocess, sys, time, fcntl

ROOT = pathlib.Path(__file__).resolve().parents[1]
PROFILES = {
    'current': ('00_Current_Compilation', 'Current', []),
    'o3': ('01_O3', 'O3', ['-O3']),
    'o3-avx2': ('02_O3_AVX2', 'O3_AVX2', ['-O3', '-mavx2']),
    'o3-avx512': ('03_O3_AVX512', 'O3_AVX512', ['-O3', '-mavx512f']),
}
NAMES = {'baseline':'01_Normal_MPI', 'boringssl':'02_BoringSSL',
         'openssl':'03_OpenSSL', 'libsodium':'04_Libsodium', 'cryptopp':'05_CryptoPP'}
SOURCES = {'boringssl':'boringssl-master','openssl':'openssl-1.1.1',
           'libsodium':'libsodium-stable','cryptopp':'cryptopp'}
OLD = json.loads((ROOT/'config/backends.json').read_text())

def dump(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix+'.tmp')
    tmp.write_text(json.dumps(data, indent=2)+'\n')
    tmp.replace(path)

def command(args, cwd, env, log, capture=False):
    args = list(map(str,args))
    print('$', shlex.join(args), flush=True)
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open('a') as f:
        f.write('\n$ '+shlex.join(args)+'\n'); f.flush()
        if capture:
            p = subprocess.run(args,cwd=cwd,env=env,stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT,text=True)
            f.write(p.stdout); p.check_returncode()
            return p.stdout
        p = subprocess.Popen(args,cwd=cwd,env=env,stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT,text=True,errors='replace')
        try:
            for line in p.stdout:
                f.write(line); f.flush()
                if re.search(r'error:|Error |failed|warning:',line,re.I):
                    print(line.rstrip(),flush=True)
            if p.wait(): raise subprocess.CalledProcessError(p.returncode,args)
        except BaseException:
            if p.poll() is None: p.terminate(); p.wait()
            raise

def clean_env():
    env = {k:v for k,v in os.environ.items() if not (
        k.startswith(('MV2_','OMPI_','MPICH_','I_MPI_','HYDRA_','CMAKE_')) or
        k in ('LD_LIBRARY_PATH','LD_PRELOAD','LD_AUDIT','CPATH','C_INCLUDE_PATH',
              'CPLUS_INCLUDE_PATH','LIBRARY_PATH','CPPFLAGS','CFLAGS','CXXFLAGS',
              'FFLAGS','FCFLAGS','LDFLAGS','LIBS','CC','CXX','FC','F77',
              'MAKEFLAGS','MFLAGS','MAKEOVERRIDES','OPENSSL_ia32cap','MPI_HOME',
              'OPENSSL_HOME','BORINGSSL_HOME','SODIUM_HOME','CRYPTOPP_HOME',
              'PKG_CONFIG_PATH','PKG_CONFIG_LIBDIR'))}
    env['PATH']='/usr/local/bin:/usr/bin:/bin'
    env['LC_ALL']='C'
    return env

def cpu_features():
    flags = [set(l.split(':',1)[1].split()) for l in pathlib.Path('/proc/cpuinfo').read_text().splitlines()
             if l.startswith('flags') and ':' in l]
    return set.intersection(*flags) if flags else set()

def flags_for(profile):
    flags = PROFILES[profile][2][:]
    features=cpu_features()
    if profile=='o3-avx2' and 'avx2' not in features: raise RuntimeError('CPU lacks AVX2')
    if profile=='o3-avx512':
        if 'avx512f' not in features: raise RuntimeError('CPU lacks AVX512F')
        flags += ['-m'+x for x in ('avx512bw','avx512dq','avx512vl') if x in features]
    return flags

def select(prompt, keys, labels):
    while True:
        print('\n'+prompt)
        for i,k in enumerate(keys,1): print(f'[{i}] {labels[k]}')
        print(f'[{len(keys)+1}] All\n[0] Exit')
        raw=input('Enter choices (e.g. 1,3): ').strip().lower()
        if raw=='0': raise SystemExit(0)
        if raw in ('all',str(len(keys)+1)): return keys
        try:
            indices=list(dict.fromkeys(int(x.strip()) for x in raw.split(',')))
            if indices and all(1<=x<=len(keys) for x in indices): return [keys[x-1] for x in indices]
        except ValueError: pass
        print('Invalid selection.')

def source_digest(root):
    h=hashlib.sha256()
    for p in sorted(root.rglob('*')):
        if p.is_file() and not p.is_symlink():
            h.update(str(p.relative_to(root)).encode()+b'\0')
            with p.open('rb') as f:
                for chunk in iter(lambda:f.read(1048576),b''): h.update(chunk)
    return h.hexdigest()

def copy_source(src,dst,mpi=False):
    if not src.is_dir(): raise RuntimeError('Missing source: '+str(src))
    if dst.exists(): raise RuntimeError('Source destination exists: '+str(dst))
    def ignore(folder,names):
        skip={'.git','.libs','.deps','autom4te.cache','CMakeFiles','CMakeCache.txt',
              'config.status','config.cache','config.log','config.lt','libtool',
              'build','MVAPICH_INSTALL_DIR','MPI_Testing','install','Installations'}
        if mpi: skip.update(SOURCES.values())
        out=[]
        for n in names:
            p=pathlib.Path(folder)/n
            if n in skip or n.endswith(('.o','.lo','.la','.a','.so','.log','.pyc')) or '.so.' in n:
                out.append(n)
            elif n=='Makefile' and p.is_file():
                head=p.read_bytes()[:4096]
                if b'generated' in head.lower() or b'config.status' in head or b'OpenSSL' in head:
                    out.append(n)
        return out
    shutil.copytree(src,dst,symlinks=True,ignore=ignore)
    for p in dst.rglob('*'):
        if p.is_symlink() and not p.resolve().is_relative_to(dst.resolve()):
            raise RuntimeError('Source symlink escapes new tree: '+str(p))


BORINGSSL_REVISION = '98ad4d77e372919980ae6cbcd19e928b8f80ce47'
BORINGSSL_URL = 'https://github.com/google/boringssl.git'

def boringssl_source(root, original, env):
    """Fetch the pinned compatibility candidate once, never modify old sources."""
    cache=root/'downloads'/('boringssl-'+BORINGSSL_REVISION)
    log=root/'reports'/'BoringSSL_download.log'
    if not shutil.which('git',path=env['PATH']):
        raise RuntimeError('Missing git for BoringSSL source download')
    if not cache.exists():
        tmp=cache.with_name(cache.name+'.partial-'+str(time.time_ns()))
        tmp.mkdir()
        command(['git','init',str(tmp)],root,env,log)
        command(['git','-C',tmp,'remote','add','origin',BORINGSSL_URL],root,env,log)
        command(['git','-C',tmp,'fetch','--depth=1','origin',BORINGSSL_REVISION],root,env,log)
        command(['git','-C',tmp,'checkout','--detach','FETCH_HEAD'],root,env,log)
        validate_boringssl(tmp,root,env,log)
        tmp.rename(cache)
    validate_boringssl(cache,root,env,log)
    return cache

def validate_boringssl(cache,root,env,log):
    revision=command(['git','-C',cache,'rev-parse','HEAD'],root,env,log,True).strip()
    if revision!=BORINGSSL_REVISION:
        raise RuntimeError('Unexpected BoringSSL source revision: '+revision)
    dirty=command(['git','-C',cache,'status','--porcelain','--untracked-files=all'],root,env,log,True)
    if dirty.strip():
        raise RuntimeError('BoringSSL cached source is modified; preserve it and use a fresh cache')
    for rel in ('CMakeLists.txt','crypto/CMakeLists.txt','include/openssl/aead.h','third_party/googletest/src/gtest-all.cc'):
        if not (cache/rel).is_file():
            raise RuntimeError('Incomplete BoringSSL candidate: '+rel)


def patch_mpi(src):
    for rel in ('src/mpid/ch3/channels/common/src/util/error_handling.c','src/pm/mpirun/mpispawn.c'):
        p=src/rel
        if not p.is_file(): continue
        s=p.read_text()
        new=re.sub(r'sys_siglist\[(sig|signal)\]',r'strsignal(\1)',s)
        if new!=s:
            if not re.search(r'#include\s*[<"]string.h[>"]',new): new='#include <string.h>\n'+new
            p.write_text(new)

def check_paths(src, forbidden):
    # Refuse generated build files which still refer to previous installations.
    for p in src.rglob('*'):
        if p.is_file() and not p.is_symlink() and (p.name in ('Makefile','libtool','config.status','config.lt') or p.suffix=='.la'):
            data=p.read_bytes()
            if any(str(x).encode()+b'/' in data for x in forbidden):
                raise RuntimeError('Stale absolute build path: '+str(p))

def build_crypto(name,src,base,flags,env,jobs,forbidden):
    logs=base/'logs'; prefix=base/'crypto_install'; lib=prefix/'lib'
    f=' '.join(flags)
    e=env.copy(); e.update(CC='gcc',CXX='g++',CFLAGS=f,CXXFLAGS=f)
    if name=='openssl':
        command(['./config','--prefix='+str(prefix),'--openssldir='+str(prefix/'ssl'),
                 '--libdir=lib','shared',*flags],src,e,logs/'crypto_configure.log')
        check_paths(src,forbidden)
        command(['make','-j'+str(jobs),'V=1'],src,e,logs/'crypto_make.log')
        command(['make','install_sw'],src,e,logs/'crypto_install.log')
        command([prefix/'bin/openssl','version','-a'],src,dict(e,LD_LIBRARY_PATH=str(lib)),logs/'crypto_version.log')
    elif name=='boringssl':
        b=base/'builds'/'boringssl'; b.mkdir()
        # Old source treats all warnings as errors; GCC 11 introduces new warnings.
        # Apply the same compatibility change for every profile, to the private copy only.
        cmake_file=src/'CMakeLists.txt'
        original_text=cmake_file.read_text()
        patched=original_text.replace('-Werror -Wformat=2','-Wformat=2')
        if patched!=original_text:
            cmake_file.write_text(patched)
        (base/'reports'/'boringssl_compatibility.txt').write_text(
            'Removed global -Werror from private source copy (if present). Warnings remain enabled.\n'
            'Revision: '+BORINGSSL_REVISION+'\n')
        command(['cmake','-G','Unix Makefiles','-S',src,'-B',b,'-DBUILD_SHARED_LIBS=ON','-DCMAKE_BUILD_TYPE=Release',
                 '-DCMAKE_C_COMPILER=gcc','-DCMAKE_CXX_COMPILER=g++',
                 '-DCMAKE_C_FLAGS='+f,'-DCMAKE_CXX_FLAGS='+f,
                 '-DCMAKE_C_FLAGS_RELEASE='+f+' -DNDEBUG','-DCMAKE_CXX_FLAGS_RELEASE='+f+' -DNDEBUG',
                 '-DCMAKE_EXPORT_COMPILE_COMMANDS=ON'],src,e,logs/'crypto_configure.log')
        command(['cmake','--build',b,'--target','crypto','--','-j'+str(jobs),'VERBOSE=1'],src,e,logs/'crypto_make.log')
        lib.mkdir(parents=True,exist_ok=True)
        shutil.copytree(src/'include',prefix/'include',dirs_exist_ok=True)
        candidates=list((b/'crypto').glob('libcrypto.so*')) or list(b.glob('libcrypto.so*'))
        if not candidates: raise RuntimeError('BoringSSL shared library missing')
        for p in candidates: shutil.copy2(p,lib/p.name)
        shutil.copy2(b/'compile_commands.json',base/'reports'/'crypto_compile_commands.json')
        (logs/'crypto_install.log').write_text('Copied built BoringSSL headers and shared library\n')
    elif name=='libsodium':
        command(['./configure','--prefix='+str(prefix),'--libdir='+str(lib),'--enable-shared'],src,e,logs/'crypto_configure.log')
        check_paths(src,forbidden)
        command(['make','-j'+str(jobs),'V=1'],src,e,logs/'crypto_make.log')
        command(['make','check','V=1'],src,e,logs/'crypto_check.log')
        command(['make','install'],src,e,logs/'crypto_install.log')
    elif name=='cryptopp':
        # Preserve PIC and threading required by the shared library.
        e['CXXFLAGS']=f+' -fPIC -pthread'
        if not (src/'cwrapper_by_an.cpp').is_file(): raise RuntimeError('Missing custom Crypto++ wrapper')
        command(['make','-j'+str(jobs),'static','shared','cryptest.exe'],src,e,logs/'crypto_make.log')
        command(['./cryptest.exe','v'],src,e,logs/'crypto_check.log')
        command(['make','install','PREFIX='+str(prefix)],src,e,logs/'crypto_install.log')
    if not list(lib.glob(OLD[name]['library']+'*')):
        raise RuntimeError('Expected crypto shared library missing in '+str(lib))
    return prefix

def build_mpi(name,src,base,flags,env,jobs,crypto,forbidden):
    logs=base/'logs'; prefix=base/'mpi_install'; f=' '.join(flags)
    patch_mpi(src)
    args=['./configure','--prefix='+str(prefix),'--disable-maintainer-mode','--enable-fast=O3',
          'CC=gcc','CXX=g++','FC=gfortran','F77=gfortran',
          'CFLAGS='+f+' -fcommon -mcmodel=medium',
          'CXXFLAGS='+f+' -mcmodel=medium',
          'FFLAGS=-O3 -fallow-argument-mismatch -mcmodel=medium',
          'FCFLAGS=-O3 -fallow-argument-mismatch -mcmodel=medium']
    ld='-mcmodel=medium'
    if crypto:
        args+=['--with-enc-lib='+OLD[name]['option'],'CPPFLAGS=-I'+str(crypto/'include')]
        ld+=' -L'+str(crypto/'lib')+' -Wl,-rpath,'+str(crypto/'lib')
        args+=['LIBS='+{'openssl':'-lcrypto','boringssl':'-lcrypto','libsodium':'-lsodium','cryptopp':'-lcryptopp -lstdc++'}[name]]
    args+=['LDFLAGS='+ld]
    command(args,src,env,logs/'mpi_configure.log')
    check_paths(src,forbidden)
    command(['make','-j'+str(jobs),'V=1'],src,env,logs/'mpi_make.log')
    command(['make','install'],src,env,logs/'mpi_install.log')

def evidence(log,flags):
    # Only actual C/C++ compile invocations, not configure arguments or link commands.
    lines=[]
    if log.exists():
        for line in log.read_text(errors='replace').splitlines():
            if re.search(r'(^|[\s/])(gcc|g\+\+|cc|c\+\+)(?=\s)',line) and re.search(r'(^|\s)-c(\s|$)',line) and re.search(r'\.(c|cc|cpp|cxx)(\s|$|["\x27])',line):
                lines.append(line)
    good=0; bad=[]
    for line in lines:
        opts=re.findall(r'(?<!\S)-O(?:[0-3sgz]|fast)(?!\S)',line)
        ok=bool(opts and opts[-1]=='-O3') and all(x in line.split() for x in flags if x.startswith('-m'))
        if ok: good+=1
        else: bad.append(line)
    return dict(compile_commands=len(lines),matching=good,nonmatching=len(bad),
                examples=lines[:12],nonmatching_examples=bad[:12],
                verdict='MATCHED' if lines and not bad else 'MIXED_OR_UNVERIFIED')

def verify(name,base,b):
    # Reuse the exact EMBS blocking smoke test and strict linkage checks.
    import embs
    log=base/'logs'/'verification.log'
    mpi,crypto,env=embs.environment(base.parent,b)
    info=embs.run([mpi/'bin/mpiname','-a'],env,log)
    (base/'reports'/'mpi_version.txt').write_text(info)
    (base/'reports'/'mpi_wrapper.txt').write_text(embs.run([mpi/'bin/mpicc','-show'],env,log))
    (base/'reports'/'library_linkage.txt').write_text(embs.run(['ldd',mpi/'lib/libmpi.so'],env,log))
    previous_bin_root=embs.BIN_ROOT
    embs.BIN_ROOT=base/'tests'/'bin'
    try:
        for mode in (['normal','secure'] if crypto else ['normal']):
            mpi,env,exe=embs.build(base.parent,name,b,mode,log)
            for n in (1,64,4096,65536):
                embs.launch(mpi,env,exe,log,'verify',2,n,0,1)
    finally:
        embs.BIN_ROOT=previous_bin_root

def current_report(name,base,current):
    b=dict(OLD[name]); b['directory']=str((current/b['directory']).resolve())
    mpi=pathlib.Path(b['directory'])/'install'
    if not mpi.is_dir(): raise RuntimeError('Existing MPI missing: '+str(mpi))
    report=base/'reports'
    old=pathlib.Path(b['directory'])
    # Copy text metadata only; never reconfigure or rebuild the old tree.
    if name=='openssl':
        p=old/'crypto/openssl_install/bin/openssl'
        e=clean_env(); e['LD_LIBRARY_PATH']=str(old/b['crypto'])
        command([p,'version','-a'],base,e,report/'crypto_current_flags.txt')
    elif name!='baseline':
        folder=old/'crypto'/SOURCES[name]
        candidates={'boringssl':['build/CMakeCache.txt','build/compile_commands.json'],
                    'libsodium':['Makefile','config.log'],'cryptopp':['GNUmakefile']}[name]
        with (report/'crypto_current_flags.txt').open('w') as f:
            f.write('Configuration evidence; defaults do not prove actual compiler commands.\n')
            for rel in candidates:
                p=folder/rel
                if p.is_file():
                    f.write('\n'+str(p)+'\n')
                    for line in p.read_text(errors='replace').splitlines():
                        if re.search(r'FLAGS|CMAKE_BUILD_TYPE|command',line): f.write(line+'\n')
    return b

def summary(root,registry):
    rows=[]
    for profile,items in registry.items():
        for name,b in items.items():
            base=root/PROFILES[profile][0]/(NAMES[name]+'_'+PROFILES[profile][1])
            m=base/'reports'/'build_manifest.json'
            meta=json.loads(m.read_text()) if m.exists() else {}
            rows.append([profile,name,b.get('status','UNKNOWN'), ' '.join(meta.get('requested_flags',[])),
                         meta.get('mpi_flags',{}).get('verdict','UNKNOWN'),
                         meta.get('crypto_flags',{}).get('verdict','N/A'),b.get('detail','')])
    with (root/'reports'/'Installation_Summary.csv').open('w',newline='') as f:
        w=csv.writer(f); w.writerow(['profile','backend','status','requested_flags','mpi_flag_evidence','crypto_flag_evidence','detail']); w.writerows(rows)

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--optimization-root',type=pathlib.Path,default=ROOT.parent.parent.parent/'Encrypted_MPI_Optimization_Lab')
    p.add_argument('--current-root',type=pathlib.Path,default=ROOT.parent.parent)
    p.add_argument('--source-root',type=pathlib.Path,help='local original encrypted-mvapich2-2.3 directory')
    p.add_argument('--baseline-source',type=pathlib.Path,help='local original unmodified MVAPICH2 2.3 source directory')
    p.add_argument('--profiles',help='comma-separated profile keys or all')
    p.add_argument('--backends',help='comma-separated backend keys or all')
    p.add_argument('--jobs',type=int)
    p.add_argument('--yes',action='store_true')
    p.add_argument('--dry-run',action='store_true')
    p.add_argument('--status',action='store_true')
    p.add_argument('--report',action='store_true')
    a=p.parse_args(argv)
    root=a.optimization_root.expanduser().resolve()
    current=a.current_root.expanduser().resolve()
    registry_path=root/'config'/'installations.json'
    registry=json.loads(registry_path.read_text()) if registry_path.exists() else {}
    if a.status:
        for prof,items in registry.items():
            for name,b in items.items(): print(prof,name,b.get('status'),b.get('detail',''))
        if not registry: print('No registered installations:',root)
        return 0
    if a.report:
        if not registry: p.error('No installation registry found; run --install and select Current first')
        (root/'reports').mkdir(parents=True,exist_ok=True)
        summary(root,registry); print(root/'reports'/'Installation_Summary.csv'); return 0
    if a.profiles is None:
        profiles=select('SELECT COMPILATION PROFILES',list(PROFILES),
                        {k:v[0]+' ('+(' '.join(v[2]) or 'inspect existing')+')' for k,v in PROFILES.items()})
    else: profiles=list(PROFILES) if a.profiles=='all' else list(dict.fromkeys(a.profiles.split(',')))
    if a.backends is None: names=select('SELECT MPI IMPLEMENTATIONS',list(NAMES),NAMES)
    else: names=list(NAMES) if a.backends=='all' else list(dict.fromkeys(a.backends.split(',')))
    if not profiles or not names or any(x not in PROFILES for x in profiles) or any(x not in NAMES for x in names):
        p.error('Invalid profile/backend selection')
    if not a.yes and sys.stdin.isatty():
        root=pathlib.Path(input(f'Optimization root [{root}]: ').strip() or root).expanduser().resolve()
        current=pathlib.Path(input(f'Existing installations root [{current}]: ').strip() or current).expanduser().resolve()
        registry_path=root/'config'/'installations.json'
    original=(a.source_root or current.parent/'encrypted-mvapich2-2.3').expanduser().resolve()
    baseline=(a.baseline_source or current/'01_Baseline'/'sources'/'mvapich2-2.3').expanduser().resolve()
    jobs=a.jobs if a.jobs is not None else int(input('Parallel compilation jobs [40]: ').strip() or '40')
    if not 1<=jobs<=len(os.sched_getaffinity(0)): p.error('Jobs must fit available CPU affinity')
    if any(root==x or root.is_relative_to(x) or x.is_relative_to(root) for x in (current,original,baseline,ROOT)):
        p.error('Optimization root must be separate from existing installations and sources')
    print('Root:',root,'\nCurrent:',current,'\nEncrypted source:',original,'\nBaseline source:',baseline)
    for profile in profiles:
        for name in names: print(profile,name,'->',root/PROFILES[profile][0]/(NAMES[name]+'_'+PROFILES[profile][1]))
    if a.dry_run: return 0
    if not a.yes and input('Proceed with installation [y/N]: ').strip().lower() not in ('y','yes'): return 0
    for d in ('config','downloads','results','reports'): (root/d).mkdir(parents=True,exist_ok=True)
    lock=(root/'.install.lock').open('a'); fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    registry=json.loads(registry_path.read_text()) if registry_path.exists() else {}
    env=clean_env()
    command(['lscpu'],root,env,root/'reports'/'CPU_Hardware_Report.txt')
    command(['gcc','--version'],root,env,root/'reports'/'CPU_Hardware_Report.txt')
    failures=0
    for profile in profiles:
        folder,suffix,_=PROFILES[profile]
        items=registry.setdefault(profile,{})
        for name in names:
            base=root/folder/(NAMES[name]+'_'+suffix)
            if items.get(name,{}).get('status')=='PASS':
                print('SKIP verified installation:',base); continue
            if base.exists():
                # Preserve failed attempt including logs; never delete it.
                backup=base.with_name(base.name+'.attempt-'+str(time.time_ns()))
                base.rename(backup)
            for d in ('sources','builds','mpi_install','tests','logs','reports'):
                (base/d).mkdir(parents=True,exist_ok=True)
            (base.parent/'logs').mkdir(exist_ok=True); (base.parent/'reports').mkdir(exist_ok=True)
            b=dict(OLD[name],directory=base.name,mpi='mpi_install',status='FAIL')
            if name!='baseline': b['crypto']='crypto_install/lib'
            meta={'profile':profile,'backend':name,'status':'FAIL','requested_flags':[]}
            start=time.monotonic()
            try:
                flags=flags_for(profile)
                meta['requested_flags']=flags
                (base/'reports'/'requested_flags.txt').write_text(' '.join(flags)+'\n')
                (base/'reports'/'cpu_features.txt').write_text(' '.join(sorted(cpu_features()))+'\n')
                if profile=='current':
                    b=current_report(name,base,current)
                else:
                    needed=['gcc','g++','gfortran','make','ldd','nm']
                    if name=='boringssl': needed+=['cmake','git','go','perl']
                    for tool in needed:
                        if not shutil.which(tool,path=env['PATH']): raise RuntimeError('Missing dependency '+tool)
                    command(['gcc',*flags,'-x','c','-c','/dev/null','-o',base/'builds'/'flag_probe.o'],base,env,base/'logs'/'preflight.log')
                    src=base/'sources'/('mvapich2-2.3' if name=='baseline' else 'encrypted-mvapich2-2.3')
                    copy_source(baseline if name=='baseline' else original,src,mpi=True)
                    meta['mpi_source_sha256']=source_digest(src)
                    crypto=None
                    if name!='baseline':
                        cs=base/'sources'/SOURCES[name]
                        if name=='boringssl':
                            candidate=boringssl_source(root,original,env)
                            copy_source(candidate,cs)
                            meta['crypto_source_revision']=BORINGSSL_REVISION
                            meta['crypto_source_url']=BORINGSSL_URL
                            meta['crypto_source_note']='2019 compatibility candidate; exact historical revision not established'
                            b['crypto_source_revision']=BORINGSSL_REVISION
                        else:
                            copy_source(original/SOURCES[name],cs)
                        meta['crypto_source_sha256']=source_digest(cs)
                        crypto=build_crypto(name,cs,base,flags,env,jobs,(original,current,baseline))
                        meta['crypto_flags']=evidence(base/'logs'/'crypto_make.log',flags)
                    build_mpi(name,src,base,flags,env,jobs,crypto,(original,current,baseline))
                    meta['mpi_flags']=evidence(base/'logs'/'mpi_make.log',flags)
                    (base/'reports'/'actual_compilation_flags.txt').write_text(json.dumps({k:meta[k] for k in ('mpi_flags','crypto_flags') if k in meta},indent=2)+'\n')
                verify(name,base,b)
                mpi=pathlib.Path(b['directory'])
                if not mpi.is_absolute(): mpi=base.parent/mpi
                crypto_dir=mpi/b['crypto'] if 'crypto' in b else None
                mpi=mpi/b.get('mpi','install')
                paths=[str(mpi/'lib')]+([str(crypto_dir)] if crypto_dir else [])
                (base/'env.sh').write_text('#!/usr/bin/env bash\nexport MPI_HOME='+shlex.quote(str(mpi))+
                    '\nexport PATH='+shlex.quote(str(mpi/'bin')+':/usr/bin:/bin')+
                    '\nexport LD_LIBRARY_PATH='+shlex.quote(':'.join(paths))+
                    '\nexport MV2_USE_SHARED_MEM=1\nexport MV2_ENABLE_AFFINITY=1\n')
                if profile!='current' and any(meta.get(k,{}).get('verdict')!='MATCHED' for k in (['mpi_flags']+(['crypto_flags'] if name!='baseline' else []))):
                    b.update(status='FLAG_REVIEW',detail='Smoke tests passed; mixed or missing compile flag evidence. Not eligible for profile benchmarks.')
                    failures+=1
                else: b.update(status='PASS',detail='Blocking correctness and linkage passed')
            except (OSError,RuntimeError,ValueError,subprocess.SubprocessError) as exc:
                b.update(status='FAIL',detail=str(exc)); failures+=1
            meta.update(status=b['status'],detail=b['detail'],elapsed_seconds=round(time.monotonic()-start,2))
            dump(base/'reports'/'build_manifest.json',meta)
            (base/'reports'/'installation_status.txt').write_text(b['status']+'\n'+b['detail']+'\n')
            items[name]=b; dump(registry_path,registry); summary(root,registry)
            print(profile,name,b['status'],b['detail'],flush=True)
    return int(bool(failures))

if __name__=='__main__':
    sys.exit(main())
