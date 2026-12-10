import datetime as dt,json,sqlite3,time,threading,uuid
from pathlib import Path
from protocol import parse,ProtocolError
class Store:
 def __init__(self,path):
  Path(path).parent.mkdir(parents=True,exist_ok=True);self.path=str(path);self.lock=threading.RLock();self.last={}
  with self.db() as c:
   c.executescript('''PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS captures(id TEXT PRIMARY KEY,port TEXT,started REAL,ended REAL);
CREATE TABLE IF NOT EXISTS frames(id INTEGER PRIMARY KEY,device TEXT,boot INTEGER,seq INTEGER,capture TEXT,received REAL,uptime REAL,type TEXT,payload TEXT,raw TEXT,UNIQUE(device,boot,seq));
CREATE INDEX IF NOT EXISTS frame_time ON frames(received);
CREATE TABLE IF NOT EXISTS observations(id INTEGER PRIMARY KEY,started REAL,ended REAL,scenario TEXT,present TEXT,note TEXT);
CREATE TABLE IF NOT EXISTS trials(id INTEGER PRIMARY KEY,at REAL,stimulus TEXT,response TEXT,note TEXT);
''')
 def db(self):
  c=sqlite3.connect(self.path,timeout=10);c.row_factory=sqlite3.Row;return c
 def start(self,port):
  key=uuid.uuid4().hex
  with self.db() as c:c.execute('INSERT INTO captures VALUES (?,?,?,NULL)',(key,port,time.time()))
  return key
 def stop(self,key):
  with self.db() as c:c.execute('UPDATE captures SET ended=? WHERE id=?',(time.time(),key))
 def ingest(self,line,device,capture,at=None):
  f=parse(line)
  if f is None:return 'log'
  boot,seq,j,raw=f;at=time.time() if at is None else at
  with self.lock,self.db() as c:
   old=c.execute('SELECT raw FROM frames WHERE device=? AND boot=? AND seq=?',(device,boot,seq)).fetchone()
   if old:
    if old['raw']!=raw:raise ProtocolError('Conflicting duplicate')
    return 'duplicate'
   previous=c.execute('SELECT seq,uptime FROM frames WHERE device=? AND boot=? ORDER BY seq DESC LIMIT 1',(device,boot)).fetchone()
   if previous and (seq<=previous['seq'] or j['uptime_ms']<previous['uptime']):raise ProtocolError('Reordered frame or uptime rollback')
   c.execute('INSERT INTO frames(device,boot,seq,capture,received,uptime,type,payload,raw) VALUES (?,?,?,?,?,?,?,?,?)',(device,boot,seq,capture,at,j['uptime_ms'],j['type'],json.dumps(j,separators=(',',':')),raw))
  return 'saved'
 def annotate(self,data):
  now=time.time();kind=data.get('kind')
  if kind=='context':
   if data.get('scenario') not in ['empty_desk','quiet_study','active_interaction','background_media','setup','unknown'] or data.get('present') not in ['yes','no','unknown']:raise ValueError('Choose a valid observation')
   with self.db() as c:
    c.execute('UPDATE observations SET ended=? WHERE ended IS NULL',(now,));c.execute('INSERT INTO observations(started,ended,scenario,present,note) VALUES (?,NULL,?,?,?)',(now,data['scenario'],data['present'],str(data.get('note',''))[:500]))
  elif kind=='end_context':
   with self.db() as c:c.execute('UPDATE observations SET ended=? WHERE ended IS NULL',(now,))
  elif kind=='trial':
   if data.get('stimulus') not in ['ir12','ir13','touch_tap','touch_hold','voice','none'] or data.get('response') not in ['observed','not_observed','unassessed']:raise ValueError('Choose a valid trial outcome')
   with self.db() as c:c.execute('INSERT INTO trials(at,stimulus,response,note) VALUES (?,?,?,?)',(now,data['stimulus'],data['response'],str(data.get('note',''))[:500]))
  else:raise ValueError('Unknown annotation')
 def dashboard(self,day=None):
  now=time.time();cut=now-7*86400;day=day or dt.datetime.fromtimestamp(now).date().isoformat()
  chosen=dt.date.fromisoformat(day);start=dt.datetime.combine(chosen,dt.time()).timestamp();end=start+86400
  with self.db() as c:
   counts=c.execute("SELECT date(received,'unixepoch','localtime') day,count(*) frames,sum(type='sample') samples,sum(type='event') events FROM frames WHERE received>=? GROUP BY day",(cut,)).fetchall()
   totals=c.execute("SELECT count(*) samples,min(received) first,max(received) last,count(distinct device||':'||boot) boots,count(distinct cast(received as integer)) covered_seconds,sum(json_extract(payload,'$.audio_valid')) audio_snapshots,sum(json_extract(payload,'$.audio_valid_windows')) valid_windows FROM frames WHERE received>=? AND type='sample'",(cut,)).fetchone()
   latest=c.execute("SELECT received,payload FROM frames WHERE type='sample' ORDER BY id DESC LIMIT 1").fetchone()
   bins=c.execute("""SELECT cast(received/60 as integer)*60 t,count(*) n,avg(json_extract(payload,'$.dbfs')) dbfs,min(json_extract(payload,'$.dbfs')) low,max(json_extract(payload,'$.dbfs')) high,avg(json_extract(payload,'$.ir12')) ir12,avg(json_extract(payload,'$.ir13')) ir13,avg(json_extract(payload,'$.touch')) touch,sum(json_extract(payload,'$.audio_valid')) audio_valid FROM frames WHERE type='sample' AND received>=? AND received<? GROUP BY cast(received/60 as integer) ORDER BY t""",(max(cut,start),end)).fetchall()
   ev=c.execute("SELECT received,payload FROM frames WHERE type='event' AND received>=? AND received<? ORDER BY id DESC LIMIT 150",(max(cut,start),end)).fetchall()
   obs=c.execute('SELECT * FROM observations WHERE started>=? OR ended>=? OR ended IS NULL ORDER BY started DESC',(cut,cut)).fetchall();trials=c.execute('SELECT * FROM trials WHERE at>=? ORDER BY at DESC',(cut,)).fetchall()
   gaps=c.execute('''SELECT coalesce(sum(CASE WHEN delta>1 THEN delta-1 ELSE 0 END),0) missing FROM (SELECT seq-lag(seq) OVER(PARTITION BY device,boot ORDER BY seq) delta FROM frames WHERE received>=?)''',(cut,)).fetchone()['missing']
   contexts=c.execute("""SELECT o.scenario,count(*) samples,count(distinct cast(f.received as integer)) seconds,avg(json_extract(f.payload,'$.ir12')) ir12_fraction,avg(json_extract(f.payload,'$.ir13')) ir13_fraction,avg(json_extract(f.payload,'$.dbfs')) mean_dbfs,sum(json_extract(f.payload,'$.audio_valid')) valid_audio FROM observations o JOIN frames f ON f.received>=o.started AND f.received<coalesce(o.ended,?) WHERE f.type='sample' AND f.received>=? GROUP BY o.scenario""",(now,cut)).fetchall()
   baseline=c.execute("""SELECT json_extract(f.payload,'$.dbfs') dbfs FROM frames f JOIN observations o ON f.received>=o.started AND f.received<coalesce(o.ended,?) WHERE f.type='sample' AND f.received>=? AND json_extract(f.payload,'$.audio_valid')=1 AND o.scenario IN ('quiet_study','empty_desk') ORDER BY dbfs""",(now,cut)).fetchall()
   weekly=c.execute("""SELECT cast(received/3600 as integer)*3600 t,count(*) n,avg(json_extract(payload,'$.dbfs')) dbfs,sum(json_extract(payload,'$.audio_valid')) audio_valid,sum(json_extract(payload,'$.ir12')) ir12,sum(json_extract(payload,'$.ir13')) ir13,sum(json_extract(payload,'$.touch')) touch FROM frames WHERE type='sample' AND received>=? GROUP BY cast(received/3600 as integer) ORDER BY t""",(cut,)).fetchall()
   voice=c.execute("SELECT json_extract(payload,'$.voice_state') state,count(*) n FROM frames WHERE type='sample' AND received>=? GROUP BY state ORDER BY n DESC",(cut,)).fetchall()
   actions=c.execute("SELECT json_extract(payload,'$.source') source,count(*) n FROM frames WHERE type='event' AND received>=? AND json_extract(payload,'$.event')='command_started' GROUP BY source ORDER BY n DESC",(cut,)).fetchall()
   inputs=c.execute("SELECT json_extract(payload,'$.source') source,count(*) n FROM frames WHERE type='event' AND received>=? AND ((json_extract(payload,'$.event')='active' AND json_extract(payload,'$.source') IN ('ir12','ir13')) OR (json_extract(payload,'$.event')='press' AND json_extract(payload,'$.source')='touch')) GROUP BY source ORDER BY n DESC",(cut,)).fetchall()
   poses=c.execute("""SELECT cast(received/60 as integer)*60 t,avg(json_extract(payload,'$.yaw_command_deg')) yaw,avg(json_extract(payload,'$.pitch_command_deg')) pitch,min(json_extract(payload,'$.yaw_command_deg')) yaw_min,max(json_extract(payload,'$.yaw_command_deg')) yaw_max,min(json_extract(payload,'$.pitch_command_deg')) pitch_min,max(json_extract(payload,'$.pitch_command_deg')) pitch_max FROM frames WHERE type='sample' AND received>=? AND received<? GROUP BY cast(received/60 as integer) ORDER BY t""",(max(cut,start),end)).fetchall()
   latency=c.execute("SELECT json_extract(payload,'$.uptime_ms')-json_extract(payload,'$.requested_at_ms') ms FROM frames WHERE received>=? AND json_extract(payload,'$.event')='command_started'",(cut,)).fetchall()
  t=dict(totals);t['audio_processed_seconds']=(t.pop('valid_windows') or 0)/10;t['sequence_gaps']=gaps;t['week_seconds']=604800;t['week_coverage_percent']=100*t['covered_seconds']/604800
  ms=sorted(x['ms'] for x in latency if x['ms'] is not None);t['command_queue_median_ms']=ms[len(ms)//2] if ms else None;t['command_queue_p95_ms']=ms[min(len(ms)-1,int(.95*len(ms)))] if ms else None;t['command_count']=len(ms);t['labelled_noise_p10_dbfs']=baseline[int(.1*(len(baseline)-1))]['dbfs'] if len(baseline)>=30 else None;t['baseline_samples']=len(baseline)
  assessed=[x for x in trials if x['response']!='unassessed' and x['stimulus']!='none'];t['labelled_trials']=len(assessed);t['observed_response_rate']=sum(x['response']=='observed' for x in assessed)/len(assessed) if assessed else None
  return dict(analytics=dict(weekly=[dict(x) for x in weekly],voice=[dict(x) for x in voice],actions=[dict(x) for x in actions],inputs=[dict(x) for x in inputs],poses=[dict(x) for x in poses]),generated_at=now,day=day,totals=t,days=[dict(x) for x in counts],latest=({'received':latest['received'],**json.loads(latest['payload'])} if latest else None),minutes=[dict(x) for x in bins],events=[{'received':x['received'],**json.loads(x['payload'])} for x in ev],observations=[dict(x) for x in obs],trials=[dict(x) for x in trials],contexts=[dict(x) for x in contexts],notice='No measured servo position. Relative dBFS comes only from INMP441. Software validation is not hardware validation.')
 def export_rows(self,kind='frames'):
  with self.db() as c:
   if kind=='frames':
    for r in c.execute('SELECT * FROM frames WHERE received>=? ORDER BY received,id',(time.time()-604800,)):yield dict(r)
   elif kind in ['samples','events']:
    typ='sample' if kind=='samples' else 'event'
    fields=['firmware','ir12','ir13','touch','voice_state','ambient_eligible','audio_valid','dbfs','audio_windows','audio_valid_windows','audio_age_ms','motion_enabled','moving','yaw_command_deg','pitch_command_deg','queue_drops','feature_drops'] if typ=='sample' else ['event','source','command_id','requested_at_ms','requested_yaw','requested_pitch','target_yaw','target_pitch']
    for r in c.execute('SELECT * FROM frames WHERE type=? AND received>=? ORDER BY received,id',(typ,time.time()-604800)):
     j=json.loads(r['payload']);yield dict(received_unix_s=r['received'],device=r['device'],boot=r['boot'],seq=r['seq'],capture=r['capture'],uptime_ms=r['uptime'],observed_at_ms=j['observed_at_ms'],**{k:j.get(k) for k in fields})
   else:
    for r in c.execute('SELECT * FROM '+kind):yield dict(r)
