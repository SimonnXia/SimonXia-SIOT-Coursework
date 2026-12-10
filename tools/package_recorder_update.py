from pathlib import Path
import zipfile,hashlib,json
root=Path(__file__).resolve().parents[1];rec=Path('/Users/summer/Desktop/Robotttt/SIOT DeviceRecorder');files={}
for base,relative in [(rec,'SIOT DeviceRecorder'),(root/'output/demo','output/demo'),(root/'output/report','output/report'),(root/'tools/demo','tools/demo')]:
 for p in base.rglob('*'):
  rel=p.relative_to(base)
  if p.is_file() and not any(x in {'.venv','__pycache__','data','.DS_Store'} for x in rel.parts):files[relative+'/'+str(rel)]=p
files['output/pdf/SIOT_Report_Simon_Xia.pdf']=root/'output/pdf/SIOT_Report_Simon_Xia.pdf'
files['output/html/SIOT Device_Recorder_Visualization.html']=root/'output/html/SIOT Device_Recorder_Visualization.html'
for folder,names in [('visual_demo_2026-12-09',['recorder_tests.log']),('polish_2026-12-09',['browser_tests.json','design.txt','validation.json'])]:
 for name in names:files['verification/'+name]=root/'reports'/folder/name
manifest={name:hashlib.sha256(p.read_bytes()).hexdigest() for name,p in files.items()}
readme='''SIOT Device recorder charts and report update — 9 December 2026

Open output/demo/SIOT Device_Seven_Day_Demo.html for the refined illustrated dashboard.
Data is explicitly SYNTHETIC. The original dataset is unchanged by the chart polish.
HTML includes separate input tracks, non-idle voice shares and an hour selector for
commanded-pose detail. Small-screen time-series plots scroll horizontally.

For actual collection, run SIOT DeviceRecorder/Start.command and open
http://127.0.0.1:8767. This requires matching WL1 telemetry firmware.
The actual recorder has no seeded database. No hardware is flashed by this package.

The report is in output/pdf and output/report, with six main pages plus cover and
references. Prose is revised for clarity; third-party and AI attribution remain.
Genuine recording, instrumented hardware validation and public links remain pending.
The English 4:20 video outline is in output/report/Video_Outline_Simon_Xia_EN.txt.

This package updates the recorder, chart scripts and report, not the firmware binary.
'''
out=root/'output/SIOT Device_Recorder_Charts_Update_2026-12-09.zip'
with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
 for name,p in files.items():z.write(p,'SIOT Device_Recorder_Charts_Update/'+name)
 z.writestr('SIOT Device_Recorder_Charts_Update/README.txt',readme)
 z.writestr('SIOT Device_Recorder_Charts_Update/MANIFEST.sha256.json',json.dumps(manifest,indent=2))
with zipfile.ZipFile(out) as z:assert z.testzip() is None
print(out);print(out.stat().st_size)
