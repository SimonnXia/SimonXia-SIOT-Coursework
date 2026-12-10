#!/usr/bin/env python3
"""Verify existing target artifacts/configs and write auditable evidence. No flash."""
from pathlib import Path
import argparse, hashlib, json, re, shutil, subprocess
ROOT=Path(__file__).resolve().parents[1]
p=argparse.ArgumentParser();p.add_argument('--build-root',type=Path,required=True);p.add_argument('--nm',type=Path,required=True);a=p.parse_args()
evidence=ROOT/'reports/dual_board_2026-12-08';evidence.mkdir(parents=True,exist_ok=True)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def config(p):return dict(l.split('=',1) for l in p.read_text().splitlines() if l.startswith('CONFIG_') and '=' in l)
results=[]
for board,app in [('voice','xiaozhi'),('robot','siot_robot')]:
 for enabled in (False,True):
  build=a.build_root/board/('build-DO_NOT_FLASH' if enabled else 'build')
  sdk=a.build_root/board/('sdkconfig.DO_NOT_FLASH' if enabled else 'sdkconfig')
  cfg=config(sdk);required={'CONFIG_IDF_TARGET':'"esp32s3"'}
  disabled=[]
  if board=='voice':
   required.update({'CONFIG_SIOT_VOICE_HOOKS':'y','CONFIG_BOARD_TYPE_BREAD_COMPACT_WIFI':'y','CONFIG_OLED_SSD1306_128X32':'y','CONFIG_SPIRAM_MODE_OCT':'y','CONFIG_ESPTOOLPY_FLASHSIZE_16MB':'y'})
   disabled+=['CONFIG_SEND_WAKE_WORD_DATA','CONFIG_USE_AUDIO_DEBUGGER','CONFIG_USE_ACOUSTIC_WIFI_PROVISIONING']
   gate='CONFIG_SIOT_DUAL_WIRING_VERIFIED'
   if enabled:required.update({'CONFIG_SIOT_DUAL_TX':'1','CONFIG_SIOT_DUAL_RX':'2'})
   else:required.update({'CONFIG_SIOT_DUAL_TX':'-1','CONFIG_SIOT_DUAL_RX':'-1'})
  else:
   required['CONFIG_ESPTOOLPY_FLASHSIZE_4MB']='y';gate='CONFIG_SIOT_WIRING_VERIFIED'
   if enabled:required.update({'CONFIG_SIOT_SERVO_VERIFIED':'y','CONFIG_SIOT_FUSION':'y','CONFIG_SIOT_SERVO_PIN':'17'})
   else:
    disabled+=['CONFIG_SIOT_SERVO_VERIFIED','CONFIG_SIOT_FUSION']
    required.update({f'CONFIG_SIOT_{x}':'-1' for x in ['TX','RX','SDA','SCL','SERVO_PIN']})
  if enabled:required[gate]='y'
  else:disabled.append(gate)
  errors=[k for k,v in required.items() if cfg.get(k)!=v]+[k for k in disabled if cfg.get(k,'n')!='n']
  label=board+('-enabled' if enabled else '-default')
  log=a.build_root/(board+('-enabled' if enabled else '')+'-build.log')
  logtext=log.read_text();assert 'Project build complete.' in logtext and 'error:' not in logtext, label
  elf=build/(app+'.elf');binary=build/(app+'.bin');assert elf.exists() and binary.exists()
  symbols=subprocess.check_output([str(a.nm),'-C',str(elf)],text=True)
  if enabled:
   assert 'dual::Link::run()' in symbols,label
   if board=='voice':
    for hook in ['state','pcm','playback_write']:assert re.search(r' T siot_voice_on_'+hook+r'$',symbols,re.M),hook
    assert '(anonymous namespace)::worker(void*)' in symbols
   else:
    for symbol in ['i2c_master_transmit','ledc_set_duty','ledc_stop']:assert symbol in symbols,symbol
  assert not errors,(label,errors)
  selected='\n'.join(l for l in symbols.splitlines() if any(s in l for s in ['siot_voice_on_','dual::Link::run','worker(void*)','ledc_set_duty','i2c_master_transmit']))+'\n'
  (evidence/(label+'-symbols.txt')).write_text(selected)
  shutil.copy2(sdk,evidence/(label+'.sdkconfig'))
  shutil.copy2(log,evidence/(label+'-build.log'))
  results.append({'board':board,'profile':'compile_only_DO_NOT_FLASH' if enabled else 'outputs_disabled','target_build':'passed','configuration_mismatches':errors,'binary_bytes':binary.stat().st_size,'artifacts':{str(f):sha(f) for f in [sdk,elf,binary]},'flashed':False,'hardware_tested':False})
# Require actual built sources to match the delivered code.
source=ROOT/'firmware/dual_board'
for folder,destination in [('common',a.build_root/'common'),('voice',a.build_root/'voice/main/siot_dual'),('robot/main',a.build_root/'robot/main')]:
 for f in (source/folder).iterdir():
  if f.is_file():assert sha(f)==sha(destination/f.name),str(f)
manifest={str(f.relative_to(ROOT)):sha(f) for f in sorted(source.rglob('*')) if f.is_file()}
(evidence/'source_sha256.json').write_text(json.dumps(manifest,indent=2)+'\n')
(a.build_root/'source_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
(evidence/'build_results.json').write_text(json.dumps({'date':'2026-12-08','toolchain':'ESP-IDF v5.5 / GNU Xtensa 14.2.0','results':results,'source_matches_delivered':True,'note':'These are candidate software builds, not SIOT Device seller firmware. GPIOs in enabled profiles are compile-test placeholders. No flash or hardware test.'},indent=2)+'\n')
for r in results:print(r['board'],r['profile'],r['target_build'],r['binary_bytes'],'bytes')
