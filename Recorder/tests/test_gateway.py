"""Software-only serial loopback on a PTY; never opens an ESP32 port."""
import sys,os,pty,tempfile,time,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from server import Gateway,serial
from storage import Store
from test_recorder import wire,sample
@unittest.skipIf(serial is None or not hasattr(os,'openpty'),'Requires pyserial and Unix PTY')
class GatewayTest(unittest.TestCase):
 def test_split_corrupt_duplicate_and_reboot(self):
  master,slave=pty.openpty();path=os.ttyname(slave)
  with tempfile.TemporaryDirectory() as t:
   s=Store(Path(t)/'synthetic.sqlite3');g=Gateway(s);g.ports=lambda:[{'device':path,'description':'SYNTHETIC TEST ONLY'}]
   try:
    g.connect(path);a=wire().encode();os.write(master,a[:15]);time.sleep(.05);os.write(master,a[15:]);os.write(master,a);os.write(master,a.replace(b'-42.5',b'-12.5'));os.write(master,b'WL1|'+b'x'*5000+b'\n');os.write(master,wire(sample(uptime_ms=0),boot=124).encode())
    until=time.time()+3
    while time.time()<until and g.snapshot()['accepted']<2:time.sleep(.03)
    st=g.snapshot();self.assertEqual(st['accepted'],2);self.assertEqual(st['duplicates'],1);self.assertEqual(st['invalid'],2);self.assertEqual(s.dashboard()['totals']['boots'],2)
   finally:g.stop();os.close(master);os.close(slave)
if __name__=='__main__':unittest.main(verbosity=2)
