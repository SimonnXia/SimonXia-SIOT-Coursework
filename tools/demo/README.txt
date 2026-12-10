Synthetic visualization fixture

Run from the integration/update package root:
  python3 tools/demo/generate_week.py
The generator needs only the Python standard library and the SIOT DeviceRecorder source.
Set DEVICE_RECORDER to the recorder path if it is outside this package.
It writes only output/demo and a temporary SQLite database, which is deleted.
It does not use a serial port or the live recording database.

Optional publication charts:
  python3 -m venv .plot-env
  .plot-env/bin/pip install matplotlib
  .plot-env/bin/python tools/demo/plot_report.py

Seed: 71003. Scenario dates: 2–8 December 2026, Asia/Shanghai.
Nominal 1 Hz fixture with 591000 samples, 6920 generated events, deliberate gaps.
Provenance is present in every CSV row, JSON metadata, HTML labels and figure.
This is a dashboard fixture, not a firmware/hardware emulator or field experiment.
No independently observed response labels are generated.

The report's historical capacity benchmark applies to its earlier query set,
not to the newly extended analytics. No new runtime benchmark is claimed.
