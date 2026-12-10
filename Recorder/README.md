# SIOT Device interaction recorder

English interface and local Python backend for the **single ESP32-S3 AI SIOT Device reconstruction**. Inputs are INMP441 module features, IR GPIO12/13 and TTP223 GPIO11; outputs are voice-state and commanded yaw/pitch events. There is no BH1750, dual-board receiver, browser microphone, simulated recording mode or prefilled dataset.

## Run

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -B server.py
```

Open http://127.0.0.1:8767. On macOS, `Start.command` performs the same setup when needed. Select the COM/USB-UART port, then Record. Close Arduino Serial Monitor first. No serial port is opened until Record. The gateway reads at 115200 baud, does not send commands, and requests DTR/RTS low. Some adapters may still toggle lines on open; verify on the bench.

**Requires WL1 telemetry firmware.** The existing seller firmware may not emit it. An open port without valid frames is not successful data capture. This project has not been flashed or hardware-validated by the implementation workflow.

## Data and meaning

`data/device_interactions.sqlite3` is created on first launch. It contains captures, raw validated frames, independent context intervals and manual response checks. Legacy light/sound databases are not imported. No raw audio or arbitrary console log is saved. Normal Xiaozhi dialogue still uses its configured cloud service.

The default view is a rolling 168-hour window, with daily selection. Samples nominally arrive at 1 Hz; digital edges and action lifecycle events arrive separately. `boot`, sequence and board uptime are retained alongside host receipt time. No interpolation fills gaps. A boot change is retained as a new session; corrupt, reordered or conflicting frames are rejected, while exact retries are ignored. Sequence gaps include missing event frames, not just samples.

Sample-covered seconds count host seconds containing at least one sample. This is not continuous microphone acquisition time. Usable audio processed is valid 100 ms windows / 10. The snapshot dBFS uses the latest valid window less than 500 ms old. Voice interaction, speaker playback, motor activity/tails and clipping invalidate ambient sound. Missing microphone windows are not silent measurements. dBFS refers to the Xiaozhi int16 conversion, not calibrated dB SPL.

The quiet/empty noise reference is the 10th percentile of at least 30 independently labelled valid snapshots. Digital trigger fractions are grouped by the user's scenario labels. IR outputs are not distance readings or evidence of human presence. Manual trials report whether the expected physical response was seen, independently of software completion events. No automatic accuracy claim is generated.

Command queue latency is board command-start uptime minus local request uptime. It excludes speech recognition/cloud latency and physical movement. MG90S does not provide measured position; all angles shown are commands.

## Export

Sample and event CSVs provide flat columns. Raw frame CSV preserves the protocol record for auditing. Observations and manual checks export separately. Interactive HTML embeds minute summaries, recent events, context summaries and labels; it is not a replacement for complete CSVs. On a new database, exports contain no fabricated rows.

Keep the computer and server running while capturing. There is no board-side offline buffering or restart recovery of missed frames. Record interruptions and power/network failures. Stop recording before unplugging. End labelled intervals when the observation ends.

## Verification

```sh
.venv/bin/python -B -m unittest discover -s tests
.venv/bin/python -B tests/benchmark_week.py
```

Tests use temporary synthetic data. The Unix PTY test exercises split serial input, CRC errors, an oversized line, duplicates and reboot handling without an ESP32. The optional capacity benchmark creates 604800 synthetic rows in a temporary directory and deletes them afterward; it does not create seven days of field evidence.

`uptime_ms` is the monotonically ordered emission timestamp. `observed_at_ms` retains the input/event observation time, which can arrive asynchronously. Use observation time for input alignment and emission time for transport diagnostics. Host wall-clock adjustments can affect daily grouping; retain device uptime for audit.

## Extended charts (9 December 2026)
The same live and offline interface now includes weekly hourly valid dBFS means,
IR/touch active-sample fractions, native voice-state sample shares, input-edge and
command-start counts, and minute mean/min/max commanded yaw and pitch.
`/api/dashboard` exposes these under `analytics`. Percentages use received
samples, not inferred conversation duration. Pose is not measured position.

Synthetic visualization fixtures are separate artifacts with visible provenance;
they are never seeded into this recorder's database. The demo generator belongs
in the integration workspace under `tools/demo/generate_week.py`.
