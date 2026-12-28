# RAM HD learned steering offset

This experiment starts from the RAM 3500 fingerprint build `8cc11ca`.

## Control

In the sunnypilot UI on the comma 3X, open **Settings → Vehicle → RAM HD learned steering offset**. Park, switch the ignition off and wait for the offroad screen. Choose a pair and confirm any nonstandard selection. The next start of the vehicle parameter learner picks up the setting. It stays fixed for that run.

After a successful change, including a reset to stock, the screen shows the saved limits. Choose **Reboot now** to restart the device or **Next drive** to leave it running. Either choice keeps the new setting. A reboot requires confirmation while the device is still offroad and the ignition is off.

| Choice | Reject either estimate at or above | Recover that estimate below |
| --- | ---: | ---: |
| 10° / 8° (default) | 10° | 8° |
| 12° / 10° | 12° | 10° |
| 14° / 12° (previous RAM build) | 14° | 12° |

The two estimates are the learned average steering offset and the total offset including its fast component. The checks use absolute magnitudes, so the same rule applies in both turn directions. A value exactly on the recovery boundary stays invalid.

**Keep the default until the cause of a warning is understood.** Higher limits can delay a warning and a soft disengagement when the estimate is wrong. This setting leaves the filter calculations, roll and other validity checks, steering commands, EPS torque limits and driver monitoring unchanged. It does not correct lane position.

## Scope and reset

Both the UI and learner require the Chrysler RAM HD platform plus the engine and instrument cluster firmware pair in the 2024 fingerprint commit. Other trucks can share this configuration. If the panel is absent, check the detected vehicle and firmware. Manually selecting a platform alone does not satisfy the check.

Selecting **10° / 8°** deletes the preference and restores the stock limits on the next start. This resets just the limits. It does not clear calibration or replace software. The clean `ram3500` branch at `8cc11ca` ignores this setting entirely.

The prebuilt release has a compiled parameter registry. This experiment instead saves one small file in `/data/community/ram3500-offset-ui/offset-limit-deg` using an atomic rename. It can survive switching software and returning to this experiment. Select the default before switching if you want to clear it. Missing, invalid or unreadable files fall back to stock. Replay mode ignores saved overrides.

## Offline validation

Run the following with the project's Python environment. The second test module needs the openpilot native dependencies.

```sh
python3 -m unittest openpilot.sunnypilot.selfdrive.locationd.tests.test_ram_offset
python3 -m unittest openpilot.selfdrive.locationd.test.test_ram_offset_limits
```

The UI tests use headless widgets. Both saved vehicle parameter snapshots matched the firmware check. A local replay with the compiled Kalman filter gave the following results. The first car and motion timestamps were aligned at startup to avoid a stale initial observation.

| Case | Peak total offset | Invalid time at 10° / 8° | At 12° / 10° | At 14° / 12° |
| --- | ---: | ---: | ---: | ---: |
| Public 2024 RAM HD sample, 1,199 frames | 3.94° | 0 s | 0 s | 0 s |
| Synthetic 45-second turn, 1,700 frames | 11.28° | 40.85 s | 0 s | 0 s |

The synthetic case used a 35° steering-wheel angle, 30 m/s, simulated steering ratio 19, stiffness scale 1.25 and a deliberately mismatched initial steering ratio. The estimates were identical across selections. Only their validity differed. The results do not establish the cause of any prior on-road error or demonstrate that a higher limit is safe. The device screen and physical truck have not been tested.
