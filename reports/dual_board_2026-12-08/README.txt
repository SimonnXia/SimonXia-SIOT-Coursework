DUAL-ESP32-S3 SOFTWARE VERIFICATION — 8 December 2026

Hardware availability: Xiaozhi unit received; SIOT Device robot in transit.
No physical serial port was opened and no firmware was flashed.

Implemented in firmware/dual_board:
- Dedicated UART1 bridge, 115200 8N1, bounded CRC32 frames and queues.
- Role/boot-session handshake, 3-second heartbeat timeout, rotating command
  lease and 1-second queue expiry. No automatic replay of motion commands.
- Xiaozhi strong PCM/state/playback callbacks, 100 ms DC-removed module
  features, 1 Hz latest-window telemetry and provisional noise masking.
- Native MCP tools for live lux, robot status and nod/center/stop requests.
- Fixed 4.7-second local Chinese low-light reminder; ordinary cloud
  dialogue is retained and is distinct from the fixed reminder.
- Independent robot controller: BH1750 one-shot reading, median/hysteresis,
  sustained dark rule, optional recent-sound gate and reminder cooldown.
- Optional calibrated single-axis LEDC sequence, disabled by default.
  Completion reports a PWM sequence, not sensed mechanical success.
- W1 SOUND from voice serial and W1 LUX from robot serial, compatible with
  separate ports in SIOT DeviceRecorder. No computer microphone is used.

Target build evidence (all four passed):
  Voice default disabled: 2,599,904-byte application
  Voice enabled compile-only: 2,640,752-byte application
  Robot default disabled: 235,536-byte application
  Robot enabled compile-only: 339,760-byte application

ESP-IDF v5.5; GNU Xtensa 14.2.0. Effective configuration checked. Enabled
voice ELF contains three strong callbacks, worker and UART implementation;
enabled robot ELF contains I2C and PWM driver symbols. Built source files
match delivered files. See build_results.json, source_sha256.json, SDK
configurations, extracted symbols and full build logs in this directory.

Default GPIOs are -1 and activation gates are off. The enabled profiles
use synthetic compile-check pin assignments: DO NOT FLASH. They establish
that enabled branches compile and link, not compatibility with real boards.
Voice display/memory assumptions and robot's 4 MB profile are unverified.
These artifacts are not a replacement for pin/power/calibration review.

Host validation:
24 grouped checks using synthetic signals (including session/lease and
light-window failure cases), with AddressSanitizer and UndefinedBehavior-
Sanitizer. C++-generated synthetic SOUND/LUX frames were accepted by the
actual Recorder JavaScript receiver; altered CRC was rejected. Temporary
fixtures only. See host_validation.txt and firmware/dual_board/tests.

Unfinished physical work:
SIOT Device original-firmware backup/recovery and possible supported API;
actual GPIOs, peripheral types, Flash/PSRAM and power; safe action mapping;
module input coverage and holdoffs; native AI-tool behaviour; dual-board
serial reliability; genuine paired data and labelled evaluation. Button
forwarding, original SIOT Device expressions/calibration UI and CAD are not
implemented in this independent controller.

The build scripts print generic ESP-IDF flashing hints in their logs.
Those tool-generated hints are NOT authorization or instructions to flash
unknown hardware. No script in this task invoked a flash operation.
