#!/usr/bin/env python3
"""Stage both isolated ESP32-S3 source trees. Never flash or access hardware."""
from pathlib import Path
import argparse, shutil, subprocess, json, hashlib
ROOT=Path(__file__).resolve().parents[1]
p=argparse.ArgumentParser();p.add_argument('--destination',type=Path,required=True);a=p.parse_args()
dest=a.destination.expanduser().resolve()
if dest.exists() or not a.destination.is_absolute() or any(c.isspace() for c in str(dest)):
 p.error('Use a new absolute directory without whitespace')
dest.mkdir(parents=True)
subprocess.run(['python3',str(ROOT/'tools/prepare_voice_build.py'),'--destination',str(dest/'voice'),'--variant','hooks','--oled','ssd1306-128x32'],check=True)
src=ROOT/'firmware/dual_board'
shutil.copytree(src/'common',dest/'common')
shutil.copytree(src/'robot',dest/'robot',ignore=shutil.ignore_patterns('build','sdkconfig','sdkconfig.old'))
voice=dest/'voice';shutil.copytree(src/'voice',voice/'main/siot_dual')
cm=voice/'CMakeLists.txt';cm.write_text(cm.read_text().replace('include($ENV{IDF_PATH}', 'set(EXTRA_COMPONENT_DIRS "../common")\ninclude($ENV{IDF_PATH}',1))
cm=voice/'main/CMakeLists.txt';cm.write_text(cm.read_text().replace('idf_component_register(SRCS','list(APPEND SOURCES "siot_dual/bridge.cc")\nlist(APPEND INCLUDE_DIRS "siot_dual")\nidf_component_register(SRCS',1))
k=voice/'main/Kconfig.projbuild';k.write_text(k.read_text()+'\n'+(src/'voice/Kconfig.projbuild').read_text())
m=voice/'main/main.cc';m.write_text(m.read_text().replace('extern "C" void app_main','void siot_dual_start();\n\nextern "C" void app_main',1).replace('    app.Run();','    siot_dual_start();\n    app.Run();',1))
# Reuse downloaded dependencies, not old generated CMake/build files.
cache=Path.home()/'.cache/siot-builds/xiaozhi-hooks-v3-20261207'
if (cache/'managed_components').exists():
 shutil.copytree(cache/'managed_components',voice/'managed_components')
 shutil.copy2(cache/'dependencies.lock',voice/'dependencies.lock')
manifest={str(f.relative_to(src)):hashlib.sha256(f.read_bytes()).hexdigest() for f in sorted(src.rglob('*')) if f.is_file()}
(dest/'source_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
evidence=voice/'siot-evidence/result.json'
r=json.loads(evidence.read_text());r['variant']='dual_bridge';r['note']='UART bridge and strong module-microphone hooks added; GPIO and wiring enable gates default disabled. No hardware access.'
evidence.write_text(json.dumps(r,indent=2)+'\n')
print(dest)
