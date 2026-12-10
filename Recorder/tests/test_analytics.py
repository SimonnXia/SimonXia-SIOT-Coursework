import tempfile,unittest,time,datetime,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from storage import Store
from test_recorder import wire,sample
class AnalyticsTests(unittest.TestCase):
 def test_denominators_gaps_and_command_meaning(self):
  with tempfile.TemporaryDirectory() as td:
   s=Store(Path(td)/'test.sqlite3');now=time.time();hour=int(now//3600)*3600-3600
   for seq,j,at in [(1,sample(ir12=True,ir13=False),hour+1),(2,sample(uptime_ms=2000,ir12=False,ir13=False,voice_state='speaking',audio_valid=False,dbfs=None,ambient_eligible=False,audio_valid_windows=0,yaw_command_deg=120),hour+2),(3,sample(uptime_ms=3000),hour+7201)]:s.ingest(wire(j,seq=seq),'test','test',at)
   base=dict(type='event',uptime_ms=4000,observed_at_ms=4000,event='active',source='ir12');s.ingest(wire(base,seq=4),'test','test',hour+7202)
   base.update(uptime_ms=5000,event='command_started',source='ir_glance',command_id=1,requested_at_ms=4000,requested_yaw=120,requested_pitch=90);s.ingest(wire(base,seq=5),'test','test',hour+7203)
   day=datetime.datetime.fromtimestamp(hour+1).date().isoformat();d=s.dashboard(day);a=d['analytics']
   self.assertEqual(sum(x['n'] for x in a['voice']),3)
   self.assertEqual({r['state']:r['n'] for r in a['voice']},{'idle':2,'speaking':1})
   self.assertEqual(len(a['weekly']),2) # no invented hour between received data
   self.assertEqual(a['weekly'][0]['n'],2);self.assertEqual(a['weekly'][0]['dbfs'],-42.5)
   self.assertEqual(a['weekly'][0]['ir12'],1)
   self.assertEqual(a['inputs'],[{'source':'ir12','n':1}]);self.assertEqual(a['actions'],[{'source':'ir_glance','n':1}])
   self.assertEqual(a['poses'][0]['yaw'],105);self.assertEqual(a['poses'][0]['yaw_min'],90);self.assertEqual(a['poses'][0]['yaw_max'],120)
   self.assertIsNone(d['totals']['observed_response_rate'])
if __name__=='__main__':unittest.main()
