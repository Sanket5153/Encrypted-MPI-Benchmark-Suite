"""Durable per-sample checkpoints; local-only metadata and CSV exports."""
import csv,json,os,pathlib,sqlite3,subprocess,platform,sys,datetime,math
TESTS=['pingpong','bandwidth','multipair']
FOLDERS={'pingpong':'01_PingPong','bandwidth':'02_Bandwidth','multipair':'03_MultiPair','nonblocking':'05_NonBlocking','broadcast':'06_Broadcast','allgather':'07_Allgather','alltoall':'08_Alltoall','alltoallv':'09_Alltoallv','wait':'10_Wait'}
HEADER=['backend','mode','repetition','test','ranks','bytes','iterations','seconds','us_per_message','MBps']
def result_directory(root,command,test,all_tests,ranks,max_size,now=None):
    """Name each new run by test, rank sweep, payload ceiling and local date/time."""
    if command=='verify':
        label='00_Correctness_Verification'
    elif command=='build':
        label='Build'
    elif all_tests:
        label='All_Tests'
    else:
        label=test_folder(test,ranks)
    if (command=='run' and (all_tests or test=='multipair')) or (command in ('run','verify') and test in ('broadcast','allgather','alltoall','alltoallv','wait')):
        label+='_Ranks-'+'-'.join(map(str,ranks))
    elif command!='build':
        label+='_Ranks-2'
    if command!='build':
        size=(f'{max_size//1048576}MiB' if max_size%1048576==0 else
              f'{max_size//1024}KiB' if max_size%1024==0 else f'{max_size}B')
        label+='_Max-'+size
    stamp=(now or datetime.datetime.now()).strftime('%Y-%m-%d_%H-%M-%S_%f')
    if command=='run' and not all_tests:
        folder=test_folder(test,ranks)
        return root/folder/('Run_'+stamp+'_'+label[len(folder)+1:])
    folder='00_Correctness_Verification' if command=='verify' else 'Build' if command=='build' else 'All_Tests'
    return root/folder/('Run_'+stamp+('_'+label[len(folder)+1:] if label!=folder else ''))

CATEGORIES=['01_Raw_Data','02_Analysis','03_Graphs','04_Logs','05_System_Info']

def prepare_layout(dest):
    for category in CATEGORIES:
        (dest/category).mkdir(parents=True,exist_ok=True)

def test_folder(test,ranks):
    if test=='multipair' and max(ranks)>8:return '03.1_Extended_Scalability'
    return FOLDERS[test]

class Campaign:
    def __init__(self,dest,settings,resume):
        self.dest=dest
        self.settings=settings
        prepare_layout(dest)
        manifest=dest/'manifest.json'
        if resume:
            if not manifest.is_file() or json.loads(manifest.read_text())!=settings:raise SystemExit('resume settings/source mismatch')
            if not (dest/'checkpoint.sqlite3').is_file():raise SystemExit('checkpoint missing')
        else:
            manifest.write_text(json.dumps(settings,indent=2)+'\n')
        self.db=sqlite3.connect(dest/'checkpoint.sqlite3')
        self.db.execute('PRAGMA synchronous=FULL')
        self.db.execute('CREATE TABLE IF NOT EXISTS samples (backend TEXT,mode TEXT,repetition INTEGER,test TEXT,ranks INTEGER,bytes INTEGER,iterations INTEGER,seconds REAL,us_per_message REAL,MBps REAL,PRIMARY KEY(backend,mode,repetition,test,ranks,bytes))')
        self.db.execute('CREATE TABLE IF NOT EXISTS status (backend TEXT,mode TEXT,status TEXT,detail TEXT,PRIMARY KEY(backend,mode))')
        self.db.commit()
        with (dest/'system_information.txt').open('a') as f:
            f.write('\nSession '+datetime.datetime.now().isoformat()+'\n'+platform.platform()+'\nPython '+sys.version+'\nCPU affinity '+str(sorted(os.sched_getaffinity(0)))+'\n')
            for cmd in [['lscpu'],['free','-h'],['numactl','--hardware'],['gcc','--version']]:
                try:
                    p=subprocess.run(cmd,capture_output=True,text=True,timeout=15)
                    f.write('\n$ '+' '.join(cmd)+'\n'+p.stdout+p.stderr)
                except (OSError,subprocess.TimeoutExpired) as e:f.write(str(e)+'\n')
        if settings['command']=='run' and len(settings['tests'])>1:
            for test in settings['tests']:
                prepare_layout(dest/test_folder(test,settings['ranks']))
        self.copy_metadata()
        self.export()
    def done(self,key):
        return self.db.execute('SELECT 1 FROM samples WHERE backend=? AND mode=? AND repetition=? AND test=? AND ranks=? AND bytes=?',key).fetchone() is not None
    def test_log(self,test,name,mode):
        d=self.dest if len(self.settings['tests'])==1 else self.dest/test_folder(test,self.settings['ranks'])
        return d/'04_Logs'/f'{name}_{mode}.log'
    def copy_metadata(self):
        import shutil
        for name,target in [('manifest.json','Run_Configuration.json'),('system_information.txt','System_Information.txt')]:
            shutil.copyfile(self.dest/name,self.dest/'05_System_Info'/target)
    def record(self,key,row):
        if len(row)!=7 or (row[0],int(row[1]),int(row[2]))!=key[3:]:raise ValueError('unexpected result dimensions')
        it=int(row[3]);values=list(map(float,row[4:]))
        if it<1 or any(not math.isfinite(x) or x<=0 for x in values):raise ValueError('invalid timing or throughput')
        with self.db:self.db.execute('INSERT INTO samples VALUES (?,?,?,?,?,?,?,?,?,?)',(*key,it,*values))
    def status(self,name,mode,status,detail):
        with self.db:self.db.execute('INSERT OR REPLACE INTO status VALUES (?,?,?,?)',(name,mode,status,detail))
        self.export()
    def write(self,path,header,rows):
        path.parent.mkdir(parents=True,exist_ok=True)
        tmp=path.with_suffix(path.suffix+'.tmp')
        with tmp.open('w',newline='') as f:
            w=csv.writer(f);w.writerow(header);w.writerows(rows)
        os.replace(tmp,path)
    def export(self):
        rows=self.db.execute('SELECT * FROM samples ORDER BY backend,mode,test,ranks,bytes,repetition').fetchall()
        status=self.db.execute('SELECT * FROM status ORDER BY backend,mode').fetchall()
        for n in ['summary.csv','master_summary.csv']:self.write(self.dest/n,['backend','mode','status','detail'],status)
        for n in ['measurements.csv','combined_measurements.csv']:self.write(self.dest/n,HEADER,rows)
        self.write(self.dest/'01_Raw_Data'/'measurements.csv',HEADER,rows)
        self.write(self.dest/'02_Analysis'/'summary.csv',['backend','mode','status','detail'],status)
        if self.settings['command']=='run' and len(self.settings['tests'])>1:
            for t in self.settings['tests']:
                d=self.dest/test_folder(t,self.settings['ranks'])
                selected=[r for r in rows if r[3]==t]
                self.write(d/'measurements.csv',HEADER,selected)
                self.write(d/'01_Raw_Data'/'measurements.csv',HEADER,selected)
                # Campaign status covers build/verification and all selected tests.
                self.write(d/'summary.csv',['backend','mode','status','detail'],status)
                self.write(d/'02_Analysis'/'summary.csv',['backend','mode','status','detail'],status)
                import shutil
                for name in ['Run_Configuration.json','System_Information.txt']:
                    shutil.copyfile(self.dest/'05_System_Info'/name,d/'05_System_Info'/name)
