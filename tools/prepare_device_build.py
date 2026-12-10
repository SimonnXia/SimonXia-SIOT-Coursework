#!/usr/bin/env python3
"""Stage the single-board SIOT Device reconstruction; never access connected hardware."""
from pathlib import Path
import argparse,subprocess,shutil,json,hashlib
ROOT=Path(__file__).resolve().parents[1]
p=argparse.ArgumentParser();p.add_argument('--destination',type=Path,required=True);p.add_argument('--motion-enabled',action='store_true');a=p.parse_args();dest=a.destination.expanduser().resolve()
if dest.exists() or not a.destination.is_absolute() or any(c.isspace() for c in str(dest)):p.error('Use a NEW absolute directory without spaces')
subprocess.run(['python3',str(ROOT/'tools/prepare_voice_build.py'),'--destination',str(dest),'--variant','hooks','--oled','sh1106-128x64'],check=True)
src=ROOT/'firmware/device_ai';shutil.copytree(src,dest/'main/device')
# A separate board directory avoids overwriting the upstream compact board.
board=dest/'main/boards/device-ai';board.mkdir();shutil.copy2(src/'board.cc',board/'device_ai_board.cc');shutil.copy2(src/'config.h',board/'config.h')
cm=dest/'main/CMakeLists.txt';s=cm.read_text();s=s.replace('set(BOARD_TYPE "bread-compact-wifi")','set(BOARD_TYPE "device-ai")',1);s=s.replace('idf_component_register(SRCS','list(APPEND SOURCES "device/runtime.cc")\nlist(APPEND INCLUDE_DIRS "device")\nidf_component_register(SRCS',1);cm.write_text(s)
k=dest/'main/Kconfig.projbuild';k.write_text(k.read_text()+'\n'+(src/'Kconfig.projbuild').read_text())
m=dest/'main/main.cc';m.write_text(m.read_text().replace('extern "C" void app_main','void device_start();\n\nextern "C" void app_main',1).replace('    app.Run();','    device_start();\n    app.Run();',1))
app=dest/'main/application.cc';app.write_text(app.read_text().replace('if (ota_->HasNewVersion()) {','if (false /* Preserve this reconstruction; no automatic firmware replacement. */ && ota_->HasNewVersion()) {',1))
f=dest/'siot.defaults';f.write_text(f.read_text()+'CONFIG_DEVICE_MOTION_ENABLED='+('y' if a.motion_enabled else 'n')+'\n')
cache=Path.home()/'.cache/siot-builds/xiaozhi-hooks-v3-20261207'
if (cache/'managed_components').exists():shutil.copytree(cache/'managed_components',dest/'managed_components');shutil.copy2(cache/'dependencies.lock',dest/'dependencies.lock')
manifest={str(f.relative_to(src)):hashlib.sha256(f.read_bytes()).hexdigest() for f in src.rglob('*') if f.is_file()}
(dest/'siot-evidence/device_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
(dest/'siot-evidence/result.json').write_text(json.dumps(dict(status='prepared',source_version='Xiaozhi 2.1.0 + SIOT Device reconstruction 1',motion_enabled=a.motion_enabled,board='device-ai',display='SH1106 128x64',hardware_tested=False,flashed=False),indent=2)+'\n')
print(dest)
