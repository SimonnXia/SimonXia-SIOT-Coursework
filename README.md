# SimonXia SIOT Coursework — DESE71003 Sensing and Internet of Things

Supporting code and data for the DESE71003 coursework: a single-board ESP32-S3 desk
companion device with microphone, IR, touch, and pan/tilt servo outputs, reconstructed
from a commercial seller firmware and instrumented with a custom local recorder.

## Layout

- `firmware/device_ai/` — reconstructed ESP32-S3 firmware source (custom telemetry layer)
- `firmware_binaries/` — built firmware images: `bench_pwm_disabled` (sensors only, motor
  disabled for safe bench testing) and `motion_enabled_limits_60_120` (servo active, yaw/pitch
  limited to 60–120°)
- `Recorder/` — local Python + web recorder: reads `WL1` serial telemetry, stores it in
  SQLite, serves a live dashboard, exports CSV/HTML
- `data/real_capture_2026-12-09/` — real captured telemetry from the physical device
  (see its own README for provenance and what's still missing)
- `demo/` — a **synthetic** visualization fixture (explicitly labelled `kind: synthetic`
  in its provenance file) used to preview the dashboard layout before real data existed
- `tools/` — build/packaging/demo-generation scripts
- `docs/`, `reports/` — design notes, validation logs, and audit records written during
  development
- `report/`, `pdf/`, `html/` — the written coursework report and supporting visualizations

## Status as of 2026-12-10

Real `WL1` telemetry confirmed from physical hardware on both firmware builds. ~6 hours
of real sensor/voice/pose data captured across 7 boot sessions. Physical bench
verification (touch/IR/voice/mic response checks, servo centering) and the full
week-long labelled capture described in `Recorder/CAPTURE.md` are still in progress.
