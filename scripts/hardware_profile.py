"""Sample existing EMBS workloads; no MPI or crypto library modifications."""
import csv,datetime,hashlib,html,json,os,pathlib,re,shutil,subprocess
from collections import Counter,defaultdict

CATEGORIES=('AES_NI','PCLMUL','VAES','VPCLMUL','VEX_128','VEX_256','AVX2_integer_256','EVEX_vector','ZMM_512')
def classify(raw,mn,ops):
    raw=raw.lower().split()
    mn=mn.lower()
    ops=ops.lower()
    out=set()
    if re.fullmatch(r'aes(enc|dec|enclast|declast|imc|keygenassist)',mn):out.add('AES_NI')
    if mn.startswith('pclmul'):out.add('PCLMUL')
    if mn.startswith('vaes'):out.add('VAES')
    if mn.startswith('vpclmul'):out.add('VPCLMUL')
    if raw and raw[0] in ('c4','c5') and mn.startswith('v'):
        if re.search(r'\bymm\d+\b',ops):
            out.add('VEX_256')
            if re.match(r'v(padd|psub|pxor|pand|por|pmul|psll|psrl|psra|pblend|pperm|pgather|pbroadcast|pabs|pavg|pmax|pmin|pcmpeq|pcmpgt|pack|punpck|pshuf)',mn):out.add('AVX2_integer_256')
        elif re.search(r'\bxmm\d+\b',ops):out.add('VEX_128')
    if raw and raw[0]=='62' and re.search(r'\b(?:xmm|ymm|zmm|k)\d+\b',ops):out.add('EVEX_vector')
    if re.search(r'\bzmm\d+\b',ops):out.add('ZMM_512')
    return out

def disassemble(path,env,output):
    with output.open('w') as f:
        subprocess.run(['objdump','-d','-w','-M','intel',str(path)],env=env,stdout=f,stderr=subprocess.PIPE,text=True,check=True,timeout=120)
    symbols=defaultdict(set); instructions={}; counts=Counter()
    for line in output.read_text(errors='replace').splitlines():
        m=re.match(r'^\s*([0-9a-f]+) <(.+)>:$',line)
        if m:
            symbols[m[2]].add(int(m[1],16));continue
        m=re.match(r'^\s*([0-9a-f]+):\s+((?:[0-9a-f]{2}\s+)+)\s*([a-z][a-z0-9_.]*)\s*(.*)$',line,re.I)
        if m:
            addr=int(m[1],16);cats=classify(m[2],m[3],m[4]);instructions[addr]=(cats,m[3]+' '+m[4]);counts.update(cats)
    if not instructions:raise RuntimeError('no decoded instructions')
    return symbols,instructions,counts

def parse_samples(lines,lib,symbols,instructions):
    counts=Counter();evidence=Counter();hot=Counter();total=crypto=mapped=0
    for line in lines:
        m=re.match(r'^\s*(?:0x)?[0-9a-f]+\s+(.+?)\s+\((.+)\)\s*$',line,re.I)
        if not m:continue
        total+=1
        dso=m[2]
        if not dso.startswith('/') or pathlib.Path(dso).resolve()!=lib:continue
        crypto+=1
        s=re.fullmatch(r'(.+)\+0x([0-9a-f]+)',m[1],re.I)
        if not s:continue
        name=s[1];hot[name]+=1
        bases=symbols.get(name,set())
        if not bases:
            bases=symbols.get(name.split('@')[0],set())
        if len(bases)!=1:continue
        addr=next(iter(bases))+int(s[2],16)
        if addr not in instructions:continue
        mapped+=1
        cats,asm=instructions[addr]
        counts.update(cats)
        for cat in cats:evidence[(cat,name,hex(addr),asm)]+=1
    return total,crypto,mapped,counts,evidence,hot

def writecsv(path,header,rows):
    with path.open('w',newline='') as f:
        w=csv.writer(f);w.writerow(header);w.writerows(rows)

def profile(a,p,root,backends,build,run,launch,result_root=None):
    if a.test not in ('pingpong','bandwidth') or a.all or a.resume or a.input:p.error('profile supports explicit pingpong or bandwidth only')
    if a.ranks not in ('2','2,4,8') or len(os.sched_getaffinity(0))<2:p.error('profile uses two local ranks')
    if not 1<=a.max_size<=1048576 or not 0<=a.warmup<=10000 or not 1<=a.iterations<=100000 or not 1<=a.repetitions<=5 or not 99<=a.frequency<=4000:p.error('invalid profile bounds')
    names=a.backend.split(',')
    if len(set(names))!=len(names) or any(n not in backends for n in names):p.error('invalid backend list')
    names=[n for n in names if 'crypto' in backends[n]]
    if not names:p.error('profile requires a crypto backend')
    for tool in ('perf','objdump','ldd'):
        if not shutil.which(tool):p.error('missing '+tool)
    dest=(result_root or root/'results')/'12_Hardware_Profiling'/('Run_'+datetime.datetime.now().strftime('%Y-%m-%d_%H-%M-%S_%f')+'_'+a.test)
    dest.mkdir(parents=True)
    print('Results:',dest,flush=True)
    for tool,args in [('lscpu',[]),('perf',['--version']),('perf',['list']),('objdump',['--version'])]:
        run([tool,*args],os.environ.copy(),dest/(tool+'_system.log'))
    flags=set()
    for line in pathlib.Path('/proc/cpuinfo').read_text().splitlines():
        if line.startswith('flags'):flags.update(line.split(':',1)[1].split())
    (dest/'cpu_flags.txt').write_text(' '.join(sorted(flags))+'\n')
    (dest/'settings.json').write_text(json.dumps(dict(test=a.test,bytes=a.max_size,ranks=2,warmup=a.warmup,iterations=a.iterations,repetitions=a.repetitions,frequency=a.frequency,backends=names),indent=2))
    summary=[];static=[];evidence=[];hots=[];statuses=[];failed=False
    for name in names:
        for mode in ('normal','secure'):
            folder=dest/name/mode;folder.mkdir(parents=True)
            log=folder/'execution.log'
            try:
                b=backends[name];mpi,env,exe=build(a.root,name,b,mode,log)
                dep=run(['ldd',exe],env,log)
                libs={pathlib.Path(x.split()[2]).resolve() for x in dep.splitlines() if len(x.split())>=3 and x.split()[0].startswith(b['library']) and x.split()[1]=='=>'}
                if len(libs)!=1:raise RuntimeError('ambiguous crypto library')
                lib=libs.pop()
                (folder/'library_identity.txt').write_text(str(lib)+'\nSHA256 '+hashlib.sha256(lib.read_bytes()).hexdigest()+'\n')
                symbols,instructions,compiled=disassemble(lib,env,folder/'static_assembly.txt')
                static.append([name,mode,str(lib),*[compiled[c] for c in CATEGORIES]])
                launch(mpi,env,exe,log,'verify',2,a.max_size,0,1)
                for rep in range(1,a.repetitions+1):
                    # Record launcher and inherited local descendants, without a rank wrapper.
                    repdir=folder/('rep_'+str(rep));repdir.mkdir()
                    item=repdir/'local_mpi.data'
                    perf_env=os.environ.copy()
                    # Keep system perf separate from the selected MPI crypto loader environment.
                    for k in ('LD_LIBRARY_PATH','LD_PRELOAD','LD_AUDIT'):perf_env.pop(k,None)
                    launch_env=['/usr/bin/env','LD_LIBRARY_PATH='+env['LD_LIBRARY_PATH'],'PATH='+env['PATH'],'MV2_USE_SHARED_MEM=1','MV2_ENABLE_AFFINITY=1']
                    for k in perf_env:
                        if k.startswith(('MV2_','HYDRA_','MPICH_','OMPI_','I_MPI_')):launch_env[1:1]=['-u',k]
                    out=run(['perf','record','-e','cycles:u','-F',a.frequency,'-o',item,'--',*launch_env,mpi/'bin/mpiexec','-n',2,exe,a.test,a.max_size,a.warmup,a.iterations],perf_env,log,timeout=240)
                    if re.search(r'Tag Verify Failed|HashVerificationFailed|DATA MISMATCH|Decryption error|Authentication failed|Encryption failed|error in encryption|Decryption failed',out,re.I):raise RuntimeError('profile workload validation error')
                    markers=[l.split(',')[1:] for l in out.splitlines() if l.startswith('EMBS_RESULT,')]
                    if len(markers)!=1 or markers[0][:4]!=[a.test,'2',str(a.max_size),str(a.iterations)]:raise RuntimeError('missing or wrong timing marker')
                    data=[item]
                    if not item.is_file() or not item.stat().st_size:raise RuntimeError('missing inherited profile')
                    for item in data:
                        sample=run(['perf','script','-i',item,'-F','ip,sym,symoff,dso'],perf_env,log,timeout=120)
                        item.with_suffix('.samples.txt').write_text(sample)
                        report=run(['perf','report','-i',item,'--stdio','--sort','dso,symbol'],perf_env,log,timeout=120)
                        item.with_suffix('.report.txt').write_text(report)
                        total,crypto,mapped,counts,ev,hot=parse_samples(sample.splitlines(),lib,symbols,instructions)
                        if not total:raise RuntimeError('no parseable cycle samples')
                        summary.append([name,mode,rep,item.stem,total,crypto,mapped,*[counts[c] for c in CATEGORIES]])
                        evidence.extend([name,mode,rep,item.stem,*k,v] for k,v in ev.items())
                        hots.extend([name,mode,rep,item.stem,k,v] for k,v in hot.most_common())
                statuses.append([name,mode,'PASS',''])
            except (OSError,ValueError,RuntimeError,subprocess.SubprocessError) as e:
                failed=True;statuses.append([name,mode,'FAIL',str(e)])
            print(*statuses[-1],flush=True)
    writecsv(dest/'summary.csv',['backend','mode','status','detail'],statuses)
    writecsv(dest/'static_instructions.csv',['backend','mode','library',*CATEGORIES],static)
    header=['backend','mode','repetition','recording','all_samples','crypto_dso_samples','mapped_crypto_samples',*CATEGORIES]
    writecsv(dest/'runtime_instructions.csv',header,summary)
    writecsv(dest/'instruction_evidence.csv',['backend','mode','repetition','recording','category','symbol','elf_address','assembly','samples'],evidence)
    writecsv(dest/'hot_crypto_symbols.csv',['backend','mode','repetition','recording','symbol','samples'],hots)
    groups=defaultdict(Counter)
    for row in summary:
        groups[(row[0],row[1])].update(dict(zip(header[4:],row[4:])))
    verdict=[]
    for name,mode,status,detail in statuses:
        g=groups[(name,mode)]
        verdict.append([name,mode,status,g['crypto_dso_samples'],g['mapped_crypto_samples'],*['OBSERVED' if g[c] else 'NOT SAMPLED' if g['mapped_crypto_samples'] else 'INCONCLUSIVE' for c in CATEGORIES]])
    vh=['backend','mode','status','crypto_samples','mapped_samples',*CATEGORIES]
    writecsv(dest/'runtime_summary.csv',vh,verdict)
    def table(head,rows):
        return '<table><tr>'+''.join('<th>'+html.escape(str(x))+'</th>' for x in head)+'</tr>'+''.join('<tr>'+''.join('<td>'+html.escape(str(x))+'</td>' for x in row)+'</tr>' for row in rows)+'</table>'
    (dest/'Runtime_Report.html').write_text('<!doctype html><meta charset="utf-8"><title>EMBS instruction profiling</title><style>body{font:15px system-ui;margin:25px}table{border-collapse:collapse}td,th{border:1px solid #ccc;padding:6px}</style><h1>EMBS runtime instruction report</h1><p>Local inherited cycle IP samples attributed to exact crypto DSO (launcher descendants; not a rank-separated recording), mapped by unique symbol plus offset to objdump instruction. Sampling skid possible. NOT SAMPLED does not establish absence. Categories overlap; AVX2 integer subset is conservative, EVEX vector includes narrower AVX-512 forms. Counts are samples, not retired instructions. Whole process including initialization and warmup. Partial failures are not valid full results.</p><h2>CPU flags</h2><p>'+html.escape(' '.join(sorted(flags & {'aes','pclmulqdq','avx','avx2','avx512f','avx512vl','vaes','vpclmulqdq'})))+'</p><h2>Runtime verdict</h2>'+table(vh,verdict)+'<h2>Static compiled instructions</h2>'+table(['backend','mode','library',*CATEGORIES],static)+'<h2>Files</h2><p><a href="instruction_evidence.csv">Instruction evidence</a> · <a href="runtime_instructions.csv">Inherited recording sample counts</a> · <a href="hot_crypto_symbols.csv">Hot symbols</a> · <a href="summary.csv">Status</a></p>')
    print('Report:',dest/'Runtime_Report.html',flush=True)
    return int(failed)
