# Cooling policy and evidence

| State | Entry and behavior |
|---|---|
| STARTUP | Low gate, full cooling. No heartbeat for 5 seconds enters FAILSAFE. |
| VM_OFFLINE_CONFIRMED | A fresh explicit HB OFF authorizes the offline target, initially 100%. Each renewal must reflect a new authoritative VM observation. |
| AUTOMATIC | HB ON plus valid fresh P100 temperature. Interpolate between fixed temperature knots, rounding upward. |
| MANUAL | Valid online telemetry and an explicit MAN command. The highest of MAN, configured minimum and current hysteretic automatic demand sets the target. An accepted MAN alone renews the five-second override lease. On its expiry valid online telemetry resumes AUTOMATIC; link and sample faults still force 100%. |
| FAILSAFE | Full cooling immediately. STATUS reports the cause. A new valid heartbeat and, for online operation, fresh temperature are required. Manual requests are cleared on faults. |

The default temperature/duty pairs are 25/25, 35/25, 40/30, 45/40, 50/50, 55/60, 60/75, 65/90 and 70/100. Endpoint values extend beyond the curve. The control temperature follows increases immediately and holds a falling value until the drop from the retained temperature reaches the hysteresis (default 2 °C). Applied duty rises immediately and falls by at most one percentage point every 200 ms. All modes enforce the configured minimum and a compiled absolute floor of 25%. A validated higher permanent floor belongs in `ABS_MIN`; RAM configuration resets on reboot.

70 °C triggers full cooling, including in manual mode. Critical recovery needs a fresh online sample at or below 65 °C. HB OFF cannot clear that latch. A reboot discards RAM state and starts at full cooling. Temperature range is 0–125 °C. The MCU independently expires heartbeat and sample age at 5000 ms using unsigned elapsed time. Only HB renews link health. A new TEMP accounts for age already spent upstream. The host must associate each sample with a distinct real acquisition.

UART overrun, parity/framing errors and bad frames fail closed to full cooling. The receiver discards an overlong/damaged line through its delimiter. A partial line cannot refresh a deadline. An explicit host fault invalidates both leases. The main loop polls UART without waiting, sends replies as the data register becomes available and updates control on every pass.

## Returning from 100% to PWM

At 100% OC1A disconnects immediately and the GPIO drives low. For the first reduced duty, firmware disables the pin driver (the external 10 kΩ holds the gate low), loads the compare buffer and connects OC1A internally. It waits two millisecond tick counts before enabling the pin driver. Even a start just before a tick allows over a full 40 µs cycle for TOP transfer and both compare edges. A changed target restarts this wait while priming. A return to 100% cancels it immediately. Enabling partway through the high window can shorten the first gate-high pulse. Scope that first pulse and check the pull-down at the actual gate before connecting a blower.

## Hardware watchdog

The LGT LFRC watchdog uses a separate nominal 32 kHz source. PMCR enables that oscillator and selects it for WDT before switching the CPU to the external crystal. If the CPU stops during the switch, the low gate latch and LFRC watchdog remain the recovery path. Reset-only mode uses WDE and divider code 4, nominal **1 second** on this device. The LGT package assigns different intervals to these codes than conventional AVR watchdog timeout names. Only the completed foreground loop feeds it and only when Timer0 advances. A stalled main loop or stopped timebase should therefore reset even while Timer1 continues its last waveform. Selected clock/timer/watchdog register failures release OC1A before waiting for reset. The unpowered/reset gate relies on the external 10 kΩ. [LGT WDT library](https://github.com/dbuezas/lgt8fx/blob/v2.0.7/lgt8f/libraries/WDT/WDT.h)

The supplied modelP Optiboot source checks MCUSR, clears it and jumps to appStart on watchdog, brownout or power-on reset. appStart disables the watchdog before jumping into the application. External reset can spend time in the serial bootloader. The installed STK500v1-compatible loader reports version 5.0 and differs from the package reference image. Inspection of the factory readback shows MCUSR is captured and cleared at 0x7414–0x7416, mask 0x0D includes WDRF, and the 0x78CE handoff disables WDT, copies reset flags to r2 and jumps via the virtual boot vector. Application .init3 saves r2 before C initialization. On the isolated board a forced foreground hang returned to STARTUP with reset_flags=8 and 100% demand after approximately 1.010 s with the external-crystal build (1.005 s on 1.1.0). D9/gate release timing during this interval still requires a scope. [COM4 results](TEST-RESULTS.md#installed-production-image) [Optiboot implementation](https://github.com/dbuezas/lgt8fx/blob/v2.0.7/lgt8f/bootloaders/lgt8fx8p/optiboot.c)

## Evidence boundary

The user measured approximately 1096 RPM and 53 °C P100 idle with HP PWM, and 4120–4140 RPM and 28–36 °C with blue disconnected. HP tach remained functional. These measurements establish open-input behavior on this blower. They do not establish safe airflow at 25%, header current capacity, MOSFET edge quality, board reset behavior or cooling under load. A shorted MOSFET, absent 12 V or stalled impeller can defeat PWM control. Actual speed and fan faults remain observable through HP channel 6.

A stopped external crystal can freeze synchronous PWM until reset. The low-frequency watchdog provides an independent reset path. Persistent crystal failure and the external gate pull-down through reset still require electrical qualification. [Clock-failure analysis](POWER-REVIEW.md#crystal-loss-and-recovery)
