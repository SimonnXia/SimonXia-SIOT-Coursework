"""Refresh the standalone synthetic view without regenerating its data."""
from pathlib import Path
import os,json
ROOT=Path(__file__).resolve().parents[2]
REC=Path(os.environ.get('DEVICE_RECORDER',ROOT/'SIOT DeviceRecorder'))
if not REC.exists():REC=Path('/Users/summer/Desktop/Robotttt/SIOT DeviceRecorder')
OUT=ROOT/'output/demo';data=json.loads((OUT/'synthetic_dashboard.json').read_text())
assert data['provenance']['kind']=='synthetic'
html=(REC/'web/index.html').read_text().replace('<link rel="stylesheet" href="/style.css">','<style>'+(REC/'web/style.css').read_text()+'</style>')
script='window.OFFLINE_DATA='+json.dumps(data,allow_nan=False,separators=(',',':')).replace('<','\\u003c')+';\n'+(REC/'web/app.js').read_text()
html=html.replace('<script src="/app.js" defer></script>','<script>'+script.replace('</script','<\\/script')+'</script>')
(OUT/'SIOT Device_Seven_Day_Demo.html').write_text(html)
print(OUT/'SIOT Device_Seven_Day_Demo.html')
