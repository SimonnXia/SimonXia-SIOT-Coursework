# Physical capture checklist

1. Confirm the running firmware emits `WL1|...` records. Keep the working seller firmware until the reconstructed build has a recovery route and a separate bench test.
2. Record power supply, physical GPIO12/13 orientation, sensor sensitivity settings, touch mode, servo centre/direction/range, firmware hash and any gain changes.
3. First test with PWM disabled. Check both IR channels separately, touch press/release, voice-state changes and actual INMP441 samples. A zero row count means no capture.
4. Check speech and playback masking. Cover/uncover the microphone or provide a repeatable sound; verify module dBFS changes. Do not use the computer microphone. Verify missing audio remains invalid.
5. With calibrated, unobstructed servos, test centre and a small movement on each axis before wider motion. Mark physical results manually; `completed_unverified` only means software finished commanding the trajectory.
6. Run labelled empty-desk, quiet-study, active-interaction and background-media intervals. Label person presence independently. Include no-stimulus checks. Do not infer the label from IR or sound.
7. Keep timestamps, actual covered seconds, invalid windows, sequence gaps and reboots. Export samples/events and labels together each day; retain the database.
8. Aim for approximately a week's data, as required by the course brief. If the actual duration is shorter, report it and discuss an alternative with the tutor. No synthetic padding.
