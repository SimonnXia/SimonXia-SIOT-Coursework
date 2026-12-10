from pathlib import Path
import shutil,json,hashlib,sys
b=Path('/Users/summer/.cache/siot-builds/device-ai-20261209');name=sys.argv[1];out=Path('output/device_ai/binaries')/name;out.mkdir(parents=True,exist_ok=True)
for off,f in json.loads((b/'build/flasher_args.json').read_text())['flash_files'].items():
 d=out/f;d.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(b/'build'/f,d)
for f in ['flash_args','flasher_args.json']:shutil.copy2(b/'build'/f,out/f)
shutil.copy2(b/'sdkconfig',out/'sdkconfig');cfg=(out/'sdkconfig').read_text();enabled='CONFIG_DEVICE_MOTION_ENABLED=y' in cfg
assert enabled==name.startswith('motion_enabled')
(out/'validation.json').write_text(json.dumps(dict(target_build=True,motion_enabled=enabled,hardware_tested=False,flashed=False,app_bytes=(b/'build/xiaozhi.bin').stat().st_size,sha256=hashlib.sha256((b/'build/xiaozhi.bin').read_bytes()).hexdigest()),indent=2))
print(name,'saved')
