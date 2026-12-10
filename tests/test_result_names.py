import datetime,pathlib,sys,unittest,tempfile,subprocess,csv
ROOT=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from campaign import result_directory,prepare_layout,Campaign,HEADER

class LayoutTests(unittest.TestCase):
    def test_names(self):
        root=pathlib.Path('results')
        now=datetime.datetime(2026,12,7,18,30,0,123456)
        stamp='Run_2026-12-07_18-30-00_123456'
        for command,test,all_tests,ranks,size,folder,suffix in [
            ('run','multipair',False,[16,24,32,48],65536,'03.1_Extended_Scalability','_Ranks-16-24-32-48_Max-64KiB'),
            ('run','multipair',False,[2,4,8],65536,'03_MultiPair','_Ranks-2-4-8_Max-64KiB'),
            ('run','wait',False,[2],65536,'10_Wait','_Ranks-2_Max-64KiB'),
            ('verify','wait',False,[2],64,'00_Correctness_Verification','_Ranks-2_Max-64B'),
            ('run','alltoallv',False,[2,4,8],65536,'09_Alltoallv','_Ranks-2-4-8_Max-64KiB'),
            ('verify','alltoallv',False,[2,4,8],64,'00_Correctness_Verification','_Ranks-2-4-8_Max-64B'),
            ('run','alltoall',False,[2,4,8],65536,'08_Alltoall','_Ranks-2-4-8_Max-64KiB'),
            ('verify','alltoall',False,[2,4,8],64,'00_Correctness_Verification','_Ranks-2-4-8_Max-64B'),
            ('run','allgather',False,[2,4,8],65536,'07_Allgather','_Ranks-2-4-8_Max-64KiB'),
            ('verify','allgather',False,[2,4,8],64,'00_Correctness_Verification','_Ranks-2-4-8_Max-64B'),
            ('run','broadcast',False,[2,4,8],65536,'06_Broadcast','_Ranks-2-4-8_Max-64KiB'),
            ('verify','broadcast',False,[2,4,8],64,'00_Correctness_Verification','_Ranks-2-4-8_Max-64B'),
            ('run','nonblocking',False,[2],65536,'05_NonBlocking','_Ranks-2_Max-64KiB'),
            ('run','pingpong',False,[2,4,8],1048576,'01_PingPong','_Ranks-2_Max-1MiB'),
            ('run','bandwidth',False,[2],17,'02_Bandwidth','_Ranks-2_Max-17B'),
            ('verify','pingpong',False,[2],4096,'00_Correctness_Verification','_Ranks-2_Max-4KiB'),
            ('run','pingpong',True,[2,4,8],4096,'All_Tests','_Ranks-2-4-8_Max-4KiB'),
            ('build','pingpong',False,[2],4096,'Build','')]:
            self.assertEqual(result_directory(root,command,test,all_tests,ranks,size,now),root/folder/(stamp+suffix))
    def test_report(self):
        with tempfile.TemporaryDirectory() as d:
            p=pathlib.Path(d)
            prepare_layout(p)
            with (p/'measurements.csv').open('w',newline='') as f:
                w=csv.writer(f);w.writerow(HEADER);w.writerow(['baseline','normal',1,'multipair',2,64,100,0.001,5,12.8])
            subprocess.run([sys.executable,str(ROOT/'analysis/report.py'),str(p)],check=True)
            self.assertTrue((p/'02_Analysis'/'comparison.csv').is_file())
            self.assertTrue((p/'03_Graphs'/'multipair_2_bandwidth.svg').is_file())
            self.assertIn('03_Graphs/',(p/'Final_Report.html').read_text())
if __name__=='__main__':unittest.main()
