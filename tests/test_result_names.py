"""Naming regression tests; no MPI installation needed."""
import datetime,pathlib,sys,unittest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'scripts'))
from campaign import result_directory

class NamingTests(unittest.TestCase):
    def test_names(self):
        root=pathlib.Path('results')
        now=datetime.datetime(2026,12,7,17,18,0,123456)
        stamp='_2026-12-07_17-18-00_123456'
        for command,test,all_tests,ranks,size,label in [
            ('run','multipair',False,[16,24,32,48],65536,'03_MultiPair_Ranks-16-24-32-48_Max-64KiB'),
            ('run','pingpong',False,[2,4,8],1048576,'01_PingPong_Ranks-2_Max-1MiB'),
            ('run','bandwidth',False,[2],17,'02_Bandwidth_Ranks-2_Max-17B'),
            ('verify','pingpong',False,[2,4,8],4096,'00_Correctness_Verification_Ranks-2_Max-4KiB'),
            ('run','pingpong',True,[2,4,8],4096,'All_Tests_Ranks-2-4-8_Max-4KiB'),
            ('build','pingpong',False,[2],4096,'Build')]:
            self.assertEqual(result_directory(root,command,test,all_tests,ranks,size,now),root/(label+stamp))
if __name__=='__main__':unittest.main()
