"""WL1 receiver. No microphone or audio recording API is used on the host."""
import json, math, re, zlib
STATES={'unknown','starting','wifi_configuring','idle','connecting','listening','speaking','upgrading','activating','audio_testing','fatal_error','invalid_state'}
EVENTS={'boot','active','inactive','press','release','push_to_talk_start','push_to_talk_end','command_started','command_expired','target_commanded_unverified','command_completed_unverified','command_queue_full','motion_disabled','sad','angry','happy','laughing','crying'}|STATES
SOURCES={'system','ir12','ir13','touch','ir_glance','mcp','mcp_center','emotion','voice_state'}
class ProtocolError(ValueError):pass
def numeric(x,lo,hi):return type(x) in (int,float) and math.isfinite(x) and lo<=x<=hi
def strict_object(pairs):
 d={}
 for k,v in pairs:
  if k in d:raise ProtocolError('Duplicate JSON key')
  d[k]=v
 return d
def parse(line):
 if isinstance(line,bytes):
  try:line=line.decode('ascii')
  except UnicodeError:raise ProtocolError('Non-ASCII frame')
 line=line.rstrip('\r\n')
 if not line.startswith('WL1|'):return None
 if len(line)>4096:raise ProtocolError('Oversize frame')
 try:
  body,checksum=line.rsplit('|',1);version,boot,seq,payload=body.split('|',3)
  if not re.fullmatch(r'[0-9A-Fa-f]{8}',checksum) or zlib.crc32(body.encode('ascii'))!=int(checksum,16):raise ProtocolError('CRC mismatch')
  if not boot.isdecimal() or not seq.isdecimal():raise ProtocolError('Invalid envelope')
  boot,seq=int(boot),int(seq)
  if not 1<=boot<=0xffffffff or not 1<=seq<=0xffffffff:raise ProtocolError('Invalid envelope')
  j=json.loads(payload,object_pairs_hook=strict_object,parse_constant=lambda _:(_ for _ in ()).throw(ProtocolError('Non-finite JSON')))
 except (ValueError,UnicodeError) as e:raise ProtocolError(str(e))
 if not isinstance(j,dict) or not numeric(j.get('uptime_ms'),0,2**53-1):raise ProtocolError('Invalid timestamp')
 common={'type','uptime_ms','observed_at_ms'}
 if not numeric(j.get('observed_at_ms'),0,j['uptime_ms']):raise ProtocolError('Invalid observation time')
 if j.get('type')=='sample':
  fields={'firmware','ir12','ir13','touch','voice_state','ambient_eligible','audio_valid','dbfs','audio_windows','audio_valid_windows','audio_age_ms','motion_enabled','moving','yaw_command_deg','pitch_command_deg','queue_drops','feature_drops'}
  if set(j)!=common|fields:raise ProtocolError('Sample schema mismatch')
  if j['firmware']!='device-reconstruction-1' or j['voice_state'] not in STATES:raise ProtocolError('Unknown firmware/state')
  for k in ['ir12','ir13','touch','ambient_eligible','audio_valid','motion_enabled','moving']:
   if type(j[k]) is not bool:raise ProtocolError('Invalid boolean '+k)
  for k,hi in [('audio_windows',1000),('audio_valid_windows',1000),('queue_drops',0xffffffff),('feature_drops',0xffffffff)]:
   if type(j[k]) is not int or not 0<=j[k]<=hi:raise ProtocolError('Invalid counter '+k)
  if j['audio_valid_windows']>j['audio_windows']:raise ProtocolError('Invalid window counts')
  if j['audio_age_ms'] is not None and not numeric(j['audio_age_ms'],0,2**53-1):raise ProtocolError('Invalid audio age')
  for k in ['yaw_command_deg','pitch_command_deg']:
   if not numeric(j[k],0,180):raise ProtocolError('Invalid angle')
  if j['audio_valid']:
   if not j['ambient_eligible'] or not numeric(j['dbfs'],-120,0) or j['audio_age_ms'] is None or j['audio_age_ms']>=500:raise ProtocolError('Invalid usable audio')
  elif j['dbfs'] is not None:raise ProtocolError('Invalid audio must be null')
  if not j['motion_enabled'] and j['moving']:raise ProtocolError('Motion disabled')
 elif j.get('type')=='event':
  fields={'event','source'}; optional={'command_id','requested_at_ms','requested_yaw','requested_pitch','target_yaw','target_pitch'}
  if not common|fields<=set(j) or set(j)-common-fields-optional:raise ProtocolError('Event schema mismatch')
  if j['event'] not in EVENTS or j['source'] not in SOURCES:raise ProtocolError('Unknown event')
  if j['event'] in {'command_started','command_expired','target_commanded_unverified','command_completed_unverified'} and 'command_id' not in j:raise ProtocolError('Missing command correlation')
  if ('target_yaw' in j)!=('target_pitch' in j):raise ProtocolError('Incomplete target pose')
  if 'command_id' in j:
   if type(j['command_id']) is not int or not 1<=j['command_id']<=0xffffffff:raise ProtocolError('Invalid command ID')
   if not numeric(j.get('requested_at_ms'),0,j['uptime_ms']):raise ProtocolError('Invalid request time')
   for k in ['requested_yaw','requested_pitch']:
    if not numeric(j.get(k),0,180):raise ProtocolError('Invalid request angle')
  for k in ['target_yaw','target_pitch']:
   if k in j and not numeric(j[k],0,180):raise ProtocolError('Invalid target')
 else:raise ProtocolError('Unknown frame type')
 return boot,seq,j,line
