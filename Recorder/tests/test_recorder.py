import sys,json,zlib,tempfile,time,unittest,threading,urllib.request,urllib.error
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from protocol import parse,ProtocolError
from storage import Store
from server import Gateway,make_handler,ThreadingHTTPServer

def sample(**kw):
 d=dict(type='sample',uptime_ms=1000,observed_at_ms=0,firmware='device-reconstruction-1',ir12=False,ir13=True,touch=False,voice_state='idle',ambient_eligible=True,audio_valid=True,dbfs=-42.5,audio_windows=10,audio_valid_windows=10,audio_age_ms=20,motion_enabled=False,moving=False,yaw_command_deg=90,pitch_command_deg=90,queue_drops=0,feature_drops=0);d.update(kw);return d
def wire(j=None,seq=1,boot=123):
 body=f'WL1|{boot}|{seq}|'+json.dumps(j or sample(),separators=(',',':'));return body+f'|{zlib.crc32(body.encode()):08x}\n'
class ProtocolTests(unittest.TestCase):
 def test_valid_frame(self):self.assertEqual(parse(wire())[2]['dbfs'],-42.5)
 def test_unrelated_logs(self):self.assertIsNone(parse('I (123) WiFi starting'))
 def test_crc_corruption(self):
  with self.assertRaises(ProtocolError):parse(wire().replace('-42.5','-12.5'))
 def test_no_nonfinite(self):
  with self.assertRaises(ProtocolError):parse(wire(sample(dbfs=float('nan'))))
 def test_null_invalid_audio(self):self.assertFalse(parse(wire(sample(audio_valid=False,dbfs=None)))[2]['audio_valid'])
 def test_invalid_not_numeric(self):
  for j in [sample(dbfs=True),sample(audio_valid=False),sample(audio_valid=True,audio_age_ms=500),sample(audio_valid=True,ambient_eligible=False),sample(audio_valid_windows=11)]:
   with self.assertRaises(ProtocolError):parse(wire(j))
 def test_no_legacy_light(self):
  with self.assertRaises(ProtocolError):parse(wire(sample(lux=300)))
 def test_state_and_angle_bounds(self):
  for j in [sample(voice_state='thinking'),sample(pitch_command_deg=181),sample(moving=True)]:
   with self.assertRaises(ProtocolError):parse(wire(j))
 def test_event(self):self.assertEqual(parse(wire(dict(type='event',uptime_ms=10,observed_at_ms=0,event='boot',source='system')))[2]['event'],'boot')
class StoreTests(unittest.TestCase):
 def setUp(self):self.tmp=tempfile.TemporaryDirectory();self.s=Store(Path(self.tmp.name)/'test.sqlite3');self.c=self.s.start('synthetic-test-only')
 def tearDown(self):self.tmp.cleanup()
 def test_dedup_and_conflict(self):
  self.assertEqual(self.s.ingest(wire(),'test',self.c),'saved');self.assertEqual(self.s.ingest(wire(),'test',self.c),'duplicate')
  with self.assertRaises(ProtocolError):self.s.ingest(wire(sample(dbfs=-30)),'test',self.c)
 def test_sequence_and_uptime(self):
  self.s.ingest(wire(seq=4),'test',self.c)
  with self.assertRaises(ProtocolError):self.s.ingest(wire(seq=3),'test',self.c)
  with self.assertRaises(ProtocolError):self.s.ingest(wire(sample(uptime_ms=999),seq=5),'test',self.c)
  self.s.ingest(wire(sample(uptime_ms=1),boot=124),'test',self.c)
 def test_asynchronous_observation_timestamp(self):
  self.s.ingest(wire(sample(uptime_ms=1000,observed_at_ms=900)),'test',self.c)
  self.s.ingest(wire(sample(uptime_ms=2000,observed_at_ms=800),seq=2),'test',self.c)
  with self.assertRaises(ProtocolError):self.s.ingest(wire(sample(uptime_ms=3000,observed_at_ms=4000),seq=3),'test',self.c)
 def test_empty_week(self):
  d=self.s.dashboard();self.assertEqual(d['totals']['samples'],0);self.assertIsNone(d['totals']['observed_response_rate']);self.assertEqual(d['minutes'],[])
 def test_gaps_not_filled(self):
  now=time.time();self.s.ingest(wire(),'test',self.c,now-10);self.s.ingest(wire(sample(uptime_ms=11000),seq=5),'test',self.c,now)
  d=self.s.dashboard();self.assertEqual(d['totals']['samples'],2);self.assertEqual(d['totals']['sequence_gaps'],3);self.assertEqual(d['totals']['covered_seconds'],2);self.assertEqual(d['totals']['audio_processed_seconds'],2)
 def test_annotations_are_independent(self):
  self.s.annotate(dict(kind='context',scenario='quiet_study',present='yes'));self.s.annotate(dict(kind='context',scenario='empty_desk',present='no'));self.s.annotate(dict(kind='trial',stimulus='touch_tap',response='unassessed'))
  d=self.s.dashboard();self.assertEqual(sum(x['ended'] is None for x in d['observations']),1);self.assertIsNone(d['totals']['observed_response_rate'])
 def test_manual_rate(self):
  for r in ['observed','not_observed']:self.s.annotate(dict(kind='trial',stimulus='voice',response=r))
  self.assertEqual(self.s.dashboard()['totals']['observed_response_rate'],.5)
 def test_api_and_offline_export(self):
  gateway=Gateway(self.s);h=ThreadingHTTPServer(('127.0.0.1',0),lambda *a:None);port=h.server_port;h.RequestHandlerClass=make_handler(self.s,gateway,'test-token',port);threading.Thread(target=h.serve_forever,daemon=True).start()
  try:
   base=f'http://127.0.0.1:{port}';self.assertEqual(json.load(urllib.request.urlopen(base+'/api/dashboard'))['totals']['samples'],0)
   req=urllib.request.Request(base+'/api/annotation',data=b'{"kind":"end_context"}',headers={'Content-Type':'application/json'})
   with self.assertRaises(urllib.error.HTTPError) as cm:urllib.request.urlopen(req)
   self.assertEqual(cm.exception.code,403)
   req.add_header('X-Recorder-Token','test-token');self.assertTrue(json.load(urllib.request.urlopen(req))['ok'])
   html=urllib.request.urlopen(base+'/export/report.html').read().decode();self.assertIn('window.OFFLINE_DATA=',html);self.assertNotIn('src="/app.js"',html)
  finally:h.shutdown();h.server_close()
if __name__=='__main__':unittest.main(verbosity=2)
