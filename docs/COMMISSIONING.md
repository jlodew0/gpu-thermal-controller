# Commissioning record

**Keep the fan disconnected from the controller and the P100 unpowered during the first bench test.** A verified build is the starting point. Record operator/date, board photos, serial hardware ID, image SHA-256, measurements and scope captures for the actual assembly.

## COM4 factory board

Windows enumerated USB-SERIAL CH9340 on COM4, VID:PID 1A86:8040, serial SERIAL, location 1-2. The operator identified the bridge as CH9340C and observed a red power LED and blinking blue factory LED.

Read-only avrdude probes using programmer arduino at 57600 baud synchronized and read flash. The STK500v1-compatible loader reported firmware 5.0 and compatibility signature 1E 95 0F. The installed boot region begins at 0x7400. Its code differs from the pinned lgt8fx 2.0.7 modelP image, including clock initialization. The response signature and version are supplied by the loader. They cannot distinguish physical packages or establish an exact vendor release.

The loader enables the external oscillator, selects it in PMCR, sets CLKPR to divide by one, and writes UBRR0L=16. With normal asynchronous 8N1 this gives 272 CPU clocks per transmitted bit. Five alternating pairs of read-only flash requests timed from command write to complete verified response took median 0.090449 s for 512 bytes and 0.699899 s for 4096 bytes. Subtracting the medians removes common transaction overhead. The extra 3584 bytes at 10 bits per byte imply **15.996 MHz** during bootloader operation. USB timing gives an indirect estimate. The factory application's disassembly also contains an external-source, divide-by-one initialization path. Firmware 1.1.0 used internal RC (31.93 MHz inferred). Version 1.2.0 explicitly selects the same external 16 MHz crystal used by the loader. D9 frequency and pulse widths still await a scope measurement.

A copy of the factory serial readback is stored outside the cleanable build directory at `.tools/board-readbacks/com4-factory-20261201-081818.hex`. File SHA-256 is `3dc17cf331031deb8b0f71b7c195acb4064685ff222351edc99d14c2b83717c2`. Boot-region SHA-256 for 0x7400–0x7FFF, filling omitted trailing bytes with 0xFF, is `f30cbd219b2be087b31fe3e37db5b1de37bcfd9de034dc7b28090ff858a1179d`. The loader can virtualize reset vectors during serial reads. Treat this as a serial readback, not a physical programmer backup. No flash, EEPROM or fuse writes were issued.

After the operator replaced the USB cable and confirmed the fan and MOSFET were disconnected, a second full read-only preflight on COM4 returned the same signature, loader version and factory HEX SHA-256. The earlier reference images depict an LQFP48 MiniEVB. During 1.2.3 commissioning the operator counted eight leads per side on the connected MCU, identifying the installed board as LQFP32. The depicted oscillator is marked 16.000 and the diagram assigns D9 to PB1/OC1A. The corrected modelP board-package profile uses the verified upload protocol. The previously approved first upload and bare-board serial tests are complete. [Installed production image](TEST-RESULTS.md#installed-production-image)

## Bare-board D9 measurement

1. Keep the MOSFET, HP header and fan disconnected. Power only through USB. Attach a ×10, DC-coupled oscilloscope probe to the board header marked D9 and its short ground lead to board GND. Choose a vertical scale that covers the measured I/O supply and start at 10 µs/div.
2. After uploading, run `python -B scripts/commission.py --bare-board` for the serial acceptance sequence. It resets the MCU, reads ID and STATUS, waits for each applied duty, then tests link loss from a reduced output and recovery. Each printed status reports fan duty. A serial pass covers the software setting; the independent probe measures electrical polarity and timing.
3. For an uninterrupted scope trace at one duty, run `python -B scripts/bench.py COM4 25 --dummy-load`; substitute 50, 75 or 100 as needed. Wait for requested and applied to agree. Reduced targets can take 15 seconds to settle. Trigger on a rising edge for 25–75%. Record high and low levels, period, positive pulse width, 10–90% rise and fall times, and a screenshot per setting.

| Settled reported fan duty | D9 high duty | D9 high time | D9 low time |
|---:|---:|---:|---:|
| 25% | 75% | 30 µs | 10 µs |
| 50% | 50% | 20 µs | 20 µs |
| 75% | 25% | 10 µs | 30 µs |
| 100% | 0% | continuously low | static |

4. For pulsed outputs expect a 40 µs period. Compute fan duty as 100 × (1 − D9 high time / period). At 100%, switch to auto trigger, then arm a normal single-shot rising-edge trigger above the low level to check for stray pulses. With USB power maintained, stop traffic from a reduced duty and capture the transition to steady low after the five-second timeout. Observe the reset interval separately; with the output stage absent D9 can float while reset is asserted. The later gate-to-source pull-down establishes the gate level through that interval.
5. Record scope results separately from serial observations. Actual drain duty, pull-up voltage and open-input fan RPM require the later output-stage tests below.

## Identify before programming

1. Inspect both board faces. Confirm the LGT8F328P marking, LQFP32 lead count (eight per side), Nano pin labels, board supply voltage, bridge marking and installed clock components against the candidate board documentation. Check continuity from D9 to the PB1/OC1A pad using the correct package pinout. Identify any alternate pin routing. Record the source for the board's clock and bootloader configuration.
2. With the fan and HP harness disconnected, list ports before/after connecting USB. Record the newly appearing COM number, VID/PID and USB serial number where present. Check the bridge driver in Device Manager. A successful enumeration identifies the bridge only.
3. Establish bootloader provenance from the vendor or a read-only boot-section comparison against the supplied modelP image. A bench-only nonwriting handshake is possible with avrdude using the bundled config, verified port, part m328p, programmer arduino, documented boot baud, -n and -v. Expect auto-reset. A signature/handshake alone cannot identify the exact image. Resolve any unknown clock, package or loader before proceeding.
4. Present board identity, port, boot baud, selected external 16 MHz/divide-by-one profile and production image hash for first-upload approval. Use the separate upload task only after approval. Verify the actual configured oscillator frequency on the bench after upload.

## Dummy signal and clock

1. Inspect resistor values and MOSFET orientation with power removed. Measure isolation from 12 V, chassis/tab and HP-side PWM. Attach a **bench-only** 4.7 kΩ pull-up from drain to an independent regulated 5 V dummy supply, sharing source ground. This substitutes for the fan input and remains powered during USB-loss tests. No HP harness or fan is needed.
2. Use ×10 probes with short ground springs at the common source. Measure gate-to-source on CH1 and drain-to-source on CH2. Confirm earth-ground compatibility before connecting scope grounds. On reset/power-up expect gate low and drain high. Query ID, CONFIG and STATUS.
3. Run `python scripts/bench.py COMn 50 --dummy-load` with the verified port. This sends synthetic 25 °C samples and explicit repeated MAN renewals. Use only on the isolated bench. Wait until STATUS reports applied=50. Check 40 µs period on both channels and opposite polarity. Infer CPU Hz as measured PWM Hz × 640; independently measure a UART TX bit (8.50 µs nominal), with CPU Hz = 136 / bit time in seconds. Investigate disagreement before connecting the fan.
4. Repeat for 25, 50, 75 and 100. At 100 use persistence or pulse-width triggering to look for residual low pulses on drain during steady output and reset. Capture transitions into and out of full cooling. At intermediate settings measure gate and drain 10–90% rise and 90–10% fall, plateau voltages, ringing and actual high time at the fan threshold. The shortest nominal plateau in this sweep is 10 µs. As a provisional bench screen target edges under 1 µs, a clean single threshold crossing, 25 kHz within 2%, and drain duty within two percentage points at each nonstatic setting. Resolve ringing, excessive delays or threshold uncertainty against the fan input specification. Repeat with the real input capacitance/pull-up later.

| Fan request | Expected blue high | Measured frequency/high time | Gate/drain rise, fall, high, low | RPM later |
|---:|---|---|---|---|
| 25% | 10 µs | — | — | — |
| 50% | 20 µs | — | — | — |
| 75% | 30 µs | — | — | — |
| 100% | continuous | — | — | — |

## Failure injection on dummy load

- Stop the bench client at reduced applied duty, keeping USB power on. Capture full release by five seconds from the last qualifying heartbeat/sample (allow measured oscillator tolerance). Query STATUS via the same open connection when distinguishing the fault reason from a DTR reset.
- Run `python scripts/bench.py COMn 50 --dummy-load --heartbeat-only-after 15`. HB ON continues. STATUS must show FAILSAFE and applied=100 when temperature age reaches five seconds. Resume with new HB ON and fresh TEMP; verify automatic recovery without a retained manual override.
- Send a critical sample (70 °C), malformed frame, an overlength line and a burst sufficient to exercise RX overrun. Verify full release and rejection. Confirm that fresh samples above 65 °C cannot clear a critical latch, and a fresh sample at 65 °C or lower can. Verify HB OFF explicitly selects the offline state with the default 100% target; telemetry disappearance alone must select FAILSAFE.
- Test USB data loss while maintaining board power, then remove board USB power while the dummy pull-up stays live. Press reset, hold reset and reopen the serial port. Scope gate and drain through the bootloader interval. Require the drain to stay released during reset, startup and power loss. Check the board is not back-powered via drain.
- Build the separate watchdog image with `python -B scripts/project.py watchdog-build`. On an isolated board and with permission to flash and restore, upload `build/bench-hang.hex` using the verified COM4 loader. Run `python -B scripts/watchdog_test.py --bare-board`. Its separate board ID and HANG command exist only in the bench build. HANG requires settled manual 50%; after sending its complete ACK the foreground stalls while Timer1 and interrupts continue. Read STARTUP, full demand, advancing uptime and WDRF (bit 3 in reset_flags) on the same connection. The factory loader also uses a watchdog reset to leave programming mode, so WDRF alone cannot prove this test. Use the same-session ACK, uptime restart and absence of external reset together. Restore `build/fan.hex` with the production upload task, verify ID and rerun `scripts/commission.py --bare-board`.
- On the scope, capture 100→99%, 100→25% (including intermediate ramp steps) and reduced→100%. Trigger on the first rising D9 edge and inspect successive cycles. During priming the unloaded D9 pin is briefly high impedance. Repeat with the 10 kΩ gate pull-down and dummy drain load to check gate voltage, first high-pulse width, and release at reset. Capture physical watchdog release separately; a serial reply establishes firmware restart timing only.

## Blower and workstation qualification

First establish the HP AUX continuous/startup rating and available margin for the 0.57 A blower. If unavailable, characterize the blower on an appropriately rated current-limited 12 V bench supply before authorizing workstation use. Remove the dummy pull-up. With PWM open and blower powered, measure blue relative to black with a high-impedance meter and scope. Check pull-up voltage, low-level sink current (use a known test resistance), logic thresholds and absolute ratings against the actual fan and transistor. Confirm open input again produces full speed.

After the dummy tests pass, power down, fit the wiring in WIRING.md, leave the original HP PWM insulated and verify ground continuity. Start at 100%, check channel 6 RPM and inspect the waveform at the blower connector. In an isolated blower test or with independent verified cooling, step down under supervision, fill in RPM and verify reliable spin-up at each setting, including cold starts. Keep synthetic bench telemetry away from an operating P100.

With actual P100 telemetry and independent temperature/tach observation, qualify idle, load, loss of VM telemetry and offline cooling. On a drop in RPM, fan fault or unsafe temperature, release blue and stop the load. Record ambient, time, duty, RPM and GPU temperature through steady state. Raise the compiled floor and requalify if 25% lacks margin. Authorize a lower offline default only with thermal evidence. Hardware approval remains pending until these measurements exist.

Build the isolated hang image with `watchdog-build` and the production image with `build`. Use the hang image on the disconnected board for watchdog injection, then write and verify `build/fan.hex`, run the serial acceptance suite, and confirm the production ID on COM4. [Current results](TEST-RESULTS.md#installed-production-image)
