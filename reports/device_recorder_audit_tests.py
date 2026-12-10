import sys,tempfile,threading,json,urllib.request,urllib.error,unittest,sqlite3,time
from pathlib import Path
sys.path.insert(0,'/Users/summer/Desktop/Robotttt/SIOT DeviceRecorder')
import server as s
import metrics as m
class Audit(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.tmp=tempfile.TemporaryDirectory();s.DB=Path(cls.tmp.name)/'live.sqlite3';s.init_db()
  cls.http=s.ThreadingHTTPServer(('127.0.0.1',0),s.LocalHandler)
  cls.thread=threading.Thread(target=cls.http.serve_forever,daemon=True);cls.thread.start()
  cls.url='http://127.0.0.1:'+str(cls.http.server_port)
 @classmethod
 def tearDownClass(cls):cls.http.shutdown();cls.http.server_close();cls.tmp.cleanup()
 def req(self,path,obj=None,origin=None):
  h={'Content-Type':'application/json'}
  if origin:h['Origin']=origin
  r=urllib.request.Request(self.url+path,data=None if obj is None else json.dumps(obj).encode(),headers=h)
  try:
   with urllib.request.urlopen(r) as a:return a.status,a.read()
  except urllib.error.HTTPError as e:return e.code,e.read()
 def test_1_empty(self):
  code,body=self.req('/api/live');self.assertEqual(code,200);self.assertEqual(json.loads(body)['window_count'],0)
 def test_2_write_export(self):
  x=dict(source='live',ts=int(time.time())-10,device='bh1750+browser_mic',lux=100.,dbfs=-40.,mode='idle',present=1,need=1,button='')
  self.assertEqual(self.req('/api/live',x)[0],201);self.assertEqual(self.req('/api/live',x)[0],200)
  self.assertEqual(self.req('/api/live',dict(x,lux=200.))[0],409)
  for path in ['/api/week.csv','/api/live.csv']:
   code,b=self.req(path);self.assertEqual(code,200);self.assertEqual(len(b.decode().splitlines()),2)
  self.assertEqual(json.loads(self.req('/api/live')[1])['all']['counts']['paired'],1)
 def test_3_rejection(self):
  x=dict(source='live',ts=int(time.time()),device='browser_mic',dbfs=-40.)
  for bad in [dict(x,source='synthetic'),dict(x,dbfs=5),dict(x,ts=1),dict(x,pcm=[]),dict(x,device='bh1750'),dict(x,present=True)]:self.assertEqual(self.req('/api/live',bad)[0],400)
  self.assertEqual(self.req('/api/live',x,'https://example.org')[0],403)
 def test_4_rule(self):
  r=m.Rule()
  for t in range(13):res=r.feed(t,100.,-40.,'idle')
  self.assertEqual(res[3],[0,0,0,0]);self.assertEqual(r.feed(13,100.,-40.,'idle')[3],[1,1,1,1])
  self.assertEqual(r.feed(15,100.,-40.,'idle')[0],None)
 def test_5_labels(self):
  def rows(label):return [('bh1750+browser_mic',(t,100.,-40.,'idle','',1,label,'',None)) for t in range(20)]
  self.assertEqual(sum(m.roll(rows(None))['all']['cm'][0]),0)
  z=m.roll(rows(1))['all'];self.assertEqual(sum(z['cm'][0]),16);self.assertEqual(z['cm'][2],[0,9,0,7]);self.assertEqual(z['occ_cm'][2],z['cm'][2])
 def test_6_grid(self):
  self.assertTrue(m.on_sketch_grid(100.));self.assertFalse(m.on_sketch_grid(100.1));self.assertFalse(m.on_sketch_grid(54612.5))
 def test_7_channel_reset(self):
  r=m.Rolling()
  for t in range(20):r.add('bh1750+browser_mic',(t,100.,-40.,'idle','',None,None,'',None))
  self.assertIsNone(r.add('bh1750',(20,100.,None,'idle','',None,None,'',None))[0])
if __name__=='__main__':unittest.main(verbosity=2)
