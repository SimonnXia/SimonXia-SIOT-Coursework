#!/usr/bin/env python3
from pathlib import Path
import shutil,json,hashlib,zipfile
R=Path(__file__).resolve().parents[1];B=Path('/Users/summer/.cache/siot-builds/device-ai-20261209');P=R/'output/SIOT Device_AI_Integration_2026-12-09'
P.mkdir(parents=True,exist_ok=True)
def copytree(a,b,exclude_data=False):shutil.copytree(a,b,dirs_exist_ok=True,ignore=shutil.ignore_patterns('.git','__pycache__','.DS_Store','.venv','build','sdkconfig.old',*(['data'] if exclude_data else [])))
print('Copying integrated source and locked dependencies',flush=True)
copytree(B,P/'firmware_project');shutil.copy2(R/'output/device_ai/binaries/bench_pwm_disabled/sdkconfig',P/'firmware_project/sdkconfig')
copytree(R/'vendor/xiaozhi',P/'vendor/xiaozhi');copytree(R/'firmware/device_ai',P/'firmware/device_ai')
(P/'firmware/voice_overlay').mkdir(parents=True,exist_ok=True);shutil.copy2(R/'firmware/voice_overlay/xiaozhi-2.1.0-hooks.patch',P/'firmware/voice_overlay/xiaozhi-2.1.0-hooks.patch')
copytree(Path('/Users/summer/Desktop/Robotttt/SIOT DeviceRecorder'),P/'SIOT DeviceRecorder',True)
copytree(R/'output/device_ai/binaries',P/'binaries');copytree(R/'docs/device_ai',P/'docs')
(P/'tests').mkdir(exist_ok=True);shutil.copy2(R/'tests/test_device_core.cpp',P/'tests/test_device_core.cpp')
(P/'tools').mkdir(exist_ok=True)
for f in ['prepare_voice_build.py','prepare_device_build.py']:shutil.copy2(R/'tools'/f,P/'tools'/f)
(P/'report').mkdir(exist_ok=True)
for f in ['SIOT_Report_Simon_Xia.docx','report_content.py','build_report.py','Submission_Review_Notes.txt']:shutil.copy2(R/'output/report'/f,P/'report'/f)
shutil.copy2(R/'output/pdf/SIOT_Report_Simon_Xia.pdf',P/'report/SIOT_Report_Simon_Xia.pdf')
(P/'evidence').mkdir(exist_ok=True)
for f in ['source_sha256.json','build.log','build_motion_enabled.log','core_tests.log','recorder_tests.log','browser_tests.log','capacity_test.json','validation_summary.json','report_validation.json']:
 shutil.copy2(R/'reports/single_board_2026-12-09'/f,P/'evidence'/f)
for n in [1,2]:shutil.copy2(R/f'reports/single_board_2026-12-09/user_wiring_{n}.png',P/f'docs/user_wiring_{n}.png')
shutil.copy2(R/'docs/device_ai/START_HERE.zh-CN.txt',P/'START_HERE.zh-CN.txt')
(P/'README.txt').write_text('SIOT Device AI single-board reconstruction, 9 December 2026\n\nStart with START_HERE.zh-CN.txt. Firmware, dependency cache, two compiled profiles, recorder, English report and validation evidence are included.\nNo original SIOT Device source was recovered. No hardware was flashed or tested. No real seven-day dataset is included. The current working factory robot remains unchanged.\n\nThe checked-in firmware_project/sdkconfig disables servo PWM. Motion-enabled binaries require physical calibration.\nThe recorder contains no database or synthetic observations. Install its requirements and run Start.command or server.py in a virtual environment.\n\nUpstream Xiaozhi code retains its MIT licence. Third-party dependencies retain their individual licences. The Feishu tutorial is referenced and summarised, not republished in full.\nSubstantive AI assistance is disclosed in the report. Review the report and add actual hardware data and accessible submission links.\n')
# Override stale generic staging metadata with this actual result.
meta=dict(version='SIOT Device reconstruction 1',date='2026-12-09',target_builds=['PWM disabled','motion enabled, logical limits60..120'],hardware_tested=False,flashed=False,field_data_included=False)
(P/'firmware_project/siot-evidence/device_manifest.json').write_text(json.dumps({str(f.relative_to(P/'firmware_project')):hashlib.sha256(f.read_bytes()).hexdigest() for f in (P/'firmware_project/main/device').rglob('*') if f.is_file()},indent=2))
(P/'firmware_project/siot-evidence/result.json').write_text(json.dumps(meta,indent=2)+'\n')
manifest={str(f.relative_to(P)):hashlib.sha256(f.read_bytes()).hexdigest() for f in sorted(P.rglob('*')) if f.is_file() and f.name!='MANIFEST.sha256.json'}
(P/'MANIFEST.sha256.json').write_text(json.dumps(manifest,indent=2)+'\n')
assert not list(P.rglob('*.sqlite3'))
assert not any('.venv' in f.parts or 'backups' in f.parts for f in P.rglob('*'))
print('Compressing',len(manifest),'files',flush=True)
z=R/'output/SIOT Device_AI_Integration_2026-12-09.zip'
with zipfile.ZipFile(z,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as a:
 for f in sorted(P.rglob('*')):
  if f.is_file():a.write(f,str(f.relative_to(P.parent)))
with zipfile.ZipFile(z) as a:assert a.testzip() is None
print(str(z),z.stat().st_size,'bytes',flush=True)
