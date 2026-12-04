# Commissioning results — 2026-12-01

## Installed production image

**Firmware 1.2.4, protocol 1** holds D13/PB5 low in every application state. The production HEX uses **5,662 bytes of flash and 703 bytes of static SRAM**. SHA-256 is `020579f545757969b5b9bd36186a17f86f10a55c956e028b68d00a5f72263071`.

Both native suites and all four Python tests passed. The LED register test starts with PB5 high and checks that initialization clears its latch, enables its output driver and preserves neighboring bits. Disassembly confirms CBI PORTB,5 followed by SBI DDRB,5. The spare-pin setup excludes PB5 and the foreground has no state-dependent LED writes.

On COM4 the isolated watchdog test rebooted from a forced hang at 50% to STARTUP 100/100, with reset_flags=8 and estimated ACK-to-restart of 1.011 s. The loader then wrote and verified the production image, including a second full verification in the same session. Production passed reset/startup, all four manual targets, thermal floor, manual lease expiry, link loss and recovery, request overlap and VM_OFFLINE_CONFIRMED. All 1,024 stress exchanges passed at 115200 baud; the controller advanced 9,344 ticks in 9.343833 host seconds. Boot-region readback matched the recorded factory SHA-256. The final ID was 1.2.4, protocol 1, with FAILSAFE HOST at requested/applied 100/100.

## Prior production image (firmware 1.2.3)

**Firmware 1.2.3, protocol 1** targets the physical Nano-style LQFP32 (operator counted eight MCU leads per side). The preceding reports used the LQFP48 reference photos for identification. The production HEX uses **5,684 bytes flash** and **703 bytes static SRAM**. SHA-256 is `9f0be7a4f867890f14ec20ddb987b39792628492649083da834a15ed0595ed6e`. Prior production firmware is preserved at `bench-com4-v1.2.2`.

Both native suites and all four Python tests passed. Register tests exercised all five LED states, output direction and preservation of the PWM latch and adjacent spare-pin pull-ups. The compiled code uses bit set/clear instructions on PB5. Both legacy build aliases reproduced the standard application and watchdog HEX files respectively.

The blue L went dark and came back on during COM4 commissioning, as observed by the operator. Reference wiring and register settings support the 1.2.2 PB5 pull-up as the cause of the earlier glow. There was no LED current measurement. The final package-correct watchdog hang image rebooted from settled 50% to STARTUP 100/100, with reset_flags=8 and estimated ACK-to-reboot of 1.010 s. Uptime advanced from 1,002 to 4,215 ms on the same connection.

The LQFP32 production image passed startup at 100/100, all four manual duty targets, communication loss and recovery, thermal floor, manual lease expiry, overlapping requests and VM_OFFLINE_CONFIRMED at 100/100. All 1,024 stress exchanges passed at 115200 baud. Timer0 advanced 9,336 ms in 9.335635 host seconds. The 5,684-byte production write and same-session verification succeeded. Before/after boot-region readbacks matched the factory SHA-256 `f30cbd219b2be087b31fe3e37db5b1de37bcfd9de034dc7b28090ff858a1179d`. All 256 final identification queries returned 1.2.3, protocol 1. The board was left in FAILSAFE HOST at 100/100 with L commanded on.

## Prior production image (firmware 1.2.2)

Firmware **1.2.2, protocol 1** was commissioned with the earlier LQFP48 build profile. It adopts the validated 1.2.1 oscillator and peripheral configuration and adds the board-specific unused-pin setup. Tag `bench-com4-v1.2.1` preserves the predecessor. Production flash is **5,662 / 29,696 bytes**, static SRAM **703 / 2,048 bytes**. Production HEX SHA-256 is `3b00edf6a85be7f8b0c97ff88f0b7bc5da1558a880fc27e5600362b3d0f52c4c`.

| Acceptance check | Observed on 2026-12-01 |
|---|---|
| Offline | Both distinct native build configurations passed all controller, parser and PWM assertions. All four Python adapter tests passed. The two retained low-power filename aliases produced byte-identical HEX files to their standard counterparts. |
| Reset and manual duty | After DTR reset, STARTUP reported 100/100 at 841 ms uptime. At 25 °C each target settled at 25/25, 50/50, 75/75 and 100/100. Corresponding nominal D9 high fractions are 75%, 50%, 25% and static low. |
| Thermal and link protection | From 75%, 5.5 seconds of silence forced 100/100. Heartbeat alone held failsafe. A fresh 40 °C sample restored automatic operation. At 65 °C, MAN 25 was bounded to 90%; MAN 95 expired to automatic 90/90 with continuing telemetry. |
| UART | Overlap preserved the first response and configuration and forced UART failsafe 100/100. All 1,024 long-command/readback exchanges passed at 115200 baud. Timer0 advanced 9,330 ticks in 9.329601 host seconds. |
| Independent watchdog | In the isolated hang image at settled 50%, forced foreground stall returned STARTUP 100/100 with reset_flags=8 and uptime 1,002 ms at 2.013 s after ACK. Estimated ACK-to-restart was 1.011 s. Uptime advanced to 4,215 ms on the same connection. |

The installed loader verified all 5,662 production bytes during programming and again by explicit verify in the same session. A verify-only invocation after a fresh reset reported a mismatch at address zero. Comparing the complete application readback isolated the differences to offsets 0–3 and 24–27. The virtual-boot implementation substitutes saved reset and watchdog vectors from SRAM at precisely those offsets; a fresh session lacks the vector copies from programming. Use a single write-and-verify session for full HEX comparison. [Loader vector handling](https://github.com/dbuezas/lgt8fx/blob/v2.0.7/lgt8f/bootloaders/lgt8fx8p/optiboot.c#L609-L678)

The 0x7400–0x7FFF boot region matched before and after the tests, including the omitted erased tail, SHA-256 `f30cbd219b2be087b31fe3e37db5b1de37bcfd9de034dc7b28090ff858a1179d`. After the final readback, 256 consecutive ID queries returned production version 1.2.2, protocol 1. An explicit FAULT left the controller in FAILSAFE HOST at requested/applied 100/100. Electrical D9 timing, GPIO voltages, reset waveforms, brown-out trip point and USB current remain unmeasured.

## Previous crystal image (firmware 1.2.0)

COM4 previously ran **firmware 1.2.0, protocol 1**, on the external 16 MHz crystal. Git tag `bench-com4-v1.1.0` preserves the internal-RC revision at 3e09468. The production HEX SHA-256 is `0ec30a1ffd52716b36a064778a1cc12d7ac03d2e5be96d6f8c732be5fa7a2a2b`.

| Production resource | Bytes |
|---|---:|
| Application flash (.text 5138 + .data 406) | 5544 / 29696 |
| Static SRAM (.data 406 + .bss 296 + .noinit 1) | 703 / 2048 |
| Remaining for stack and interrupt frames | 1345 |

Both native C suites (production and watchdog variants) and all four Python adapter tests passed. Compile-time checks enforce the crystal frequency, exact Timer1 PWM and Timer0 tick products, register widths, startup delay calculation, selected UART sampling and baud error budget. Disassembly confirmed the paired protected PMCR writes and watchdog enable before switching. The running application checks high-speed external selection, oscillator enables and the divide-by-one setting.

| COM4 measurement | Result |
|---|---|
| Baud and system tick | 1024 consecutive mixed long CURVE and CONFIG request/reply exchanges at host 115200 8N1 passed exact payload checks. Over 9.284609 s of host monotonic time the board advanced 9285 ms (about 1000.04 ticks/s). This is an indirect timebase check with millisecond and USB latency uncertainty. |
| Isolated watchdog image | Forced foreground stall at settled manual 50%. On the same port, STATUS returned STARTUP, 100/100, reset_flags=8 and uptime 1002 ms at 2.012 s after the ACK. Estimated ACK-to-reboot interval **1.010 s**; uptime subsequently reached 4215 ms. |
| Production restore | Avrdude wrote and verified all 5544 bytes. ID returned P100-FAN, fw=1.2.0, protocol=1. |
| Startup and duty sweep | STARTUP 100/100 after reset; 25%, 50%, 75% and 100% each settled to matching requested/applied values at a synthetic 25 °C. |
| Protection | Link loss from 75% forced 100%. Heartbeat alone held failsafe; fresh temperature restored automatic. At 65 °C MAN 25 was bounded to 90%; sustained telemetry without MAN renewal returned to automatic at 90%. Overlapping requests preserved the first reply and configuration, and forced FAILSAFE UART. Final explicit FAULT left 100/100. |
| Bootloader | Readbacks before and after flashing matched across all 3072 bytes at 0x7400–0x7FFF, filling omitted trailing bytes with 0xFF. Both matched the recorded factory boot-region SHA-256, `f30cbd219b2be087b31fe3e37db5b1de37bcfd9de034dc7b28090ff858a1179d`. Only application images were programmed. |

No accessible USB current meter was identified. Neither frequency has a measured board current for this comparison. With an inline USB meter, compare the tagged 1.1.0 and 1.2.0 builds using the same port, cable, idle serial state and disconnected output load; record VBUS and averaged current after startup. D9 frequency, first pulse and edges remain scope measurements. No tachometer, blower or host deployment participated.

## Previous working image (firmware 1.1.0)

COM4 on the isolated LQFP48 MiniEVB runs **firmware 1.1.0, protocol 1**. The previously working 1.0.0 revision is preserved at Git tag `bench-com4-v1.0.0` (0d7e6d4). Production HEX SHA-256 is `a83c79bf1ada6bb3702af2d970d63190bfba754fed5c6b4c05519decf243fe99`.

| Production resource | Bytes |
|---|---:|
| Flash (.text 5110 + .data 406) | 5516 / 29696 |
| Static SRAM (.data 406 + .bss 296 + .noinit 1) | 703 / 2048 |
| SRAM available for stack and interrupt frames | 1345 |

Native C regression suites passed for production and bench builds. They cover manual/curve precedence, falling hysteresis, renewal, independent expiry across timer wrap, bench-command isolation, overlapping requests with the original reply retained, and PWM re-entry/cancellation with register doubles. Both suites also run the existing controller and parser assertions. All four Python adapter tests passed. Stack high-water mark was not measured.

| COM4 exercise | Observed on the isolated board |
|---|---|
| Forced foreground hang, IRQs enabled, settled at 50% | Bench-only ID verified. HANG acknowledged at manual 50%. The same port returned STARTUP, requested/applied 100%, reset_flags=8, uptime 1007 ms at 2.012 s after ACK. Estimated ACK-to-reboot interval **1.005 s**. Uptime advanced to 4213 ms on the next query. |
| Production restore | Avrdude wrote and verified all 5516 bytes. ID returned `OK P100-FAN fw=1.1.0 protocol=1`. |
| Startup and manual sweep | STARTUP 100/100. At synthetic 25 °C, all four MAN targets settled to 25/25, 50/50, 75/75 and 100/100 requested/applied. |
| Link loss and recovery | From manual 75%, silence produced FAILSAFE LINK 100/100. Heartbeat alone held failsafe. Fresh 40 °C restored AUTOMATIC at 30% target. |
| Hot manual request | At 65 °C, MAN 25 produced MANUAL with a 90% target. |
| Independent expiry | MAN 95, followed by six seconds of fresh heartbeats and 65 °C samples without another MAN, returned to AUTOMATIC at 90/90. |
| Overlapping frames | Back-to-back CONFIG and MIN 90 preserved the complete first response, left CONFIG unchanged and produced FAILSAFE UART 100/100. |

The initial bench test build rejected HANG because its command handler was missing. The uploader restored production; after correcting the bench-only handler the full test passed. Both builds now exercise the distinction in native tests. Physical D9 pulses, gate release during watchdog reset, blower RPM and HP interlock operation remain unmeasured. No blower, Proxmox or guest VM participated in these tests.

## Original offline build (before board identification)

Windows, workspace on P:. Pinned setup completed. Clean production rebuild with AVR GCC 7.3.0 and -Wall -Wextra -Werror succeeded. The native tests compiled the same control and protocol sources with MSVC C11, /W4 /WX. The Python adapter suite ran on CPython 3.15.2.

| Production image measure | Bytes |
|---|---:|
| .text | 4782 |
| .data, initialized in flash and copied to SRAM | 392 |
| .bss | 283 |
| Application flash (.text + .data) | **5174 / 29696** |
| Static SRAM (.data + .bss) | **675 / 2048** |
| Remaining SRAM for stack and interrupt frames | 1373 |

Stack high-water mark has not been measured. There is no application dynamic allocation. Production HEX SHA-256: `afd2e978cddde72ed7e863aff12848d37b0a78898aacd867daad916f2c3f6a2b`.

| Executed coverage | Result |
|---|---|
| Native control and actual frame parser | Passed assertions for startup, interpolation and endpoints, minimum/maximum, inversion, hysteresis, immediate rise, ramp timing, temperature range, stale samples, manual timeout, link loss, critical override and recovery, online/offline transitions, RAM curve validation/readback, CRC rejection, malformed and oversized lines, UART discard/recovery, 32-bit uptime rollover |
| Four Python adapter tests | Passed UUID selection, upward rounding/age, timestamp deduplication, invalid/missing sources, unknown vs stopped VM, framing bounds |
| Separate watchdog fault-injection image | Compiled and converted to HEX; subsequently tested on COM4, results above |
| Port inventory | COM4 confirmed after cable replacement; see factory-board record below |

Disassembly inspection confirmed low PORTB1 before output direction, Timer1 disabled during setup, ICR1=640, and foreground watchdog reset instructions. This is build evidence only. This initial build preceded the first flash. The only physical observations available are the user's earlier open-wire and HP-controlled blower measurements in [Safety](SAFETY.md).


## COM4 factory board

After the cable replacement the board enumerated on COM4. A new complete read-only flash capture matched the saved factory HEX byte for byte. The Arduino/STK500v1 probe at 57600 baud reported loader 5.0 and signature 1E 95 0F. The production rebuild reproduced the digest above; native controller assertions and all four adapter tests passed. The MOSFET and fan were disconnected according to the operator. This preflight preceded package identification and the application upload recorded below. See the [commissioning record](COMMISSIONING.md#com4-factory-board).


## Previous working image (firmware 1.0.0)

The supplied rear board image identifies the LGT8F328P LQFP48 MiniEVB (`modelP48`). Its pinout shows D9/PB1/OC1A and a 16.000 MHz crystal. The connected unit enumerated on COM4 as CH9340, VID:PID 1A86:8040, serial SERIAL. A fresh Arduino/STK500v1 handshake at 57600 baud returned 1E950F and loader version 5.0.

The first verified upload had no usable ID response to a contiguous request. Temporary startup instrumentation observed PMCR=0x13, CLKPR=0, WDTCSR=0x0C, ICR1=640 and TCCR1B=0x11. Paced input decoded, while contiguous frames showed receive framing errors in the double-speed configuration. The final firmware uses normal UART sampling, UBRR0=16, and selects Timer1’s ICR1 mode while stopped before loading TOP. The client waits 3.2 seconds through external reset; two seconds was insufficient on this loader. The production image replaced the instrumented build.

Final verified application size was **5180 bytes** (.text 4788 + .data 392). Static SRAM is **675 bytes** (.data 392 + .bss 283). Production HEX SHA-256 is `021a8b4e959a1f547094e3c3a2da0b4882b000ce583ee5023c209bcec848febc`. Avrdude completed write and readback verification. The native assertions and four Python tests also passed.

### Live serial acceptance

On bare-board COM4, 115200 8N1, ID returned `OK P100-FAN fw=1.0.0 protocol=1`. STATUS recorded the following values in a single session. The last column gives the comparator-derived expectation for a scope on D9.

| Event | Controller reply state / reason | Requested / applied fan % | Expected D9 high % |
|---|---|---|---|
| External reset, uptime 847 ms | STARTUP / NONE | 100 / 100 | 0 |
| Manual, settled | MANUAL / NONE | 25 / 25 | 75 |
| Manual, settled | MANUAL / NONE | 50 / 50 | 50 |
| Manual, settled | MANUAL / NONE | 75 / 75 | 25 |
| Manual, settled | MANUAL / NONE | 100 / 100 | 0 |
| Return to reduced output | MANUAL / NONE | 75 / 75 | 25 |
| 5.5 seconds of silence on open port | FAILSAFE / LINK | 100 / 100 | 0 |
| HB ON alone | FAILSAFE / LINK | 100 / 100 | 0 |
| Fresh 40 °C sample | AUTOMATIC / NONE | 30 / 100 at entry | 0 at entry |

A subsequent 256/256 consecutive ID requests succeeded. Over 9.5651 seconds of host monotonic time, controller uptime advanced 9544 ms. Timer0’s divide-by-256 and 125 counts/tick imply **approximately 31.93 MHz** during application operation, consistent with the internal 32 MHz profile. Serial round-trip timing limits precision. Final STATUS reported FAILSAFE / HOST, requested and applied 100%, following the bench script’s explicit FAULT.

D9 voltage, frequency, polarity and edges still need an oscilloscope. No MOSFET or blower was connected. Thermal qualification remains pending. [D9 measurement procedure](COMMISSIONING.md#bare-board-d9-measurement)
## Experimental 1.2.1 on COM4

On 2026-12-01 the isolated LQFP48 board passed the following tests with the 16 MHz crystal selected and HFRC disabled. All four native configurations passed the controller, frame parser, timer arithmetic and PWM assertions. All four Python host tests passed. The experiment used 5,594 bytes flash and 703 bytes static SRAM, versus 5,544 and 703 for the baseline. The experimental application HEX SHA-256 was `e9f1a5175cdb93138085605e9206dde3b8b74f0b13032707ec3525fa96f2aaff`.

| COM4 test | Observation |
|---|---|
| Application identity and startup | Protocol 1, firmware 1.2.1. After DTR reset, STARTUP reported requested/applied 100/100 at 841 ms uptime. |
| Manual operation | Requested/applied settled at 25/25, 50/50, 75/75 and 100/100. Corresponding expected D9 high fractions are 75%, 50%, 25% and static low. |
| Link timeout and recovery | From 75%, 5.5 seconds of silence produced LINK 100/100. Heartbeat alone held failsafe. A fresh 40 °C sample returned AUTOMATIC at 30/100 on entry. |
| Thermal floor and override lease | At 65 °C, MAN 25 requested 90%. MAN 95 expired despite continued heartbeats and temperatures, returning to automatic 90/90. |
| Overlapping requests | CONFIG response was intact, the overlapping MIN change was discarded, and UART failsafe reported 100/100. |
| UART stress and system timing | All 1,024 alternating long-command/readback exchanges passed at 115200 baud. Uptime advanced 9,260 ticks in 9.259958 host seconds, consistent with 1 ms per tick within serial measurement precision. |
| Independent watchdog | In the separate 1.2.1 hang image, the foreground stalled after acknowledging HANG at settled 50%. STARTUP returned 100/100 with reset_flags=8 and uptime 1,003 ms, 2.012 s after the ACK. Estimated ACK-to-restart was 1.009 s. Uptime later advanced to 4,215 ms on the same connection. |

Timer1 remains nominally 25 kHz by configuration and arithmetic. These serial tests do not measure D9, deliberately interrupt the crystal, or measure USB current. [Power review and remaining electrical tests](POWER-REVIEW.md)

After application write and verification, COM4 again returned `OK P100-FAN fw=1.2.0 protocol=1`. Its final status after FAULT was FAILSAFE HOST 100/100. Boot section readbacks at 0x7400–0x7FFF before and after the trial were identical, SHA-256 `f30cbd219b2be087b31fe3e37db5b1de37bcfd9de034dc7b28090ff858a1179d`.

## Proxmox USB connectivity, 2026-12-01

Verified over pinned SSH on host (HOST-IP), 10:27–10:28 CET. Linux bound USB 1a86:8040, serial SERIAL, to cdc_acm. The persistent path `/dev/serial/by-id/usb-1a86_USB_CDC-Serial_SERIAL-if00` resolved to /dev/ttyACM0, character device 166:0, root:dialout, mode 0660. Root's fuser check returned 1 with no owner before each open and after close.

The workstation's [protocol client](../host/client.py) ran at 115200 baud using the project copy of pySerial from a temporary RAM-backed bundle. The host had no system pySerial module. Each connection sent only inspection requests. ID returned `OK P100-FAN fw=1.2.4 protocol=1`. CONFIG returned `OK min=25 offline=100 hyst=2 curve=25,25,30,40,50,60,75,90,100`.

| Host time CET | Controller STATUS | HP hp_wmi_sensors fan6, Aux Fan |
|---|---|---|
| 10:28:29 | STARTUP NONE, req=100 applied=100, uptime_ms=847 | 4106 RPM, fault=0 |
| 10:28:35 | FAILSAFE LINK, req=100 applied=100, uptime_ms=6860 | 4118 RPM, fault=0 |
| 10:28:37 | FAILSAFE LINK, req=100 applied=100, uptime_ms=8873 | 4115 RPM, fault=0 |

All three replies included temp=-1, age_ms=-1 and reset_flags=8. Both opens showed short application uptime, consistent with the documented serial-open reset possibility. Holding the second session open without heartbeats allowed the five-second startup timeout to expire naturally. The reported applied duty is the controller's software output setting. Tach readings independently establish blower rotation. PWM wiring, polarity and waveform still require electrical validation. No duty or configuration command was sent.

## Installed blower PWM test, 2026-12-01

**Functional test failed.** VM 100 started and guest NVML identified P100 GPU-P100 at 28 C, 33.08 W, 0% utilization, 0 MiB used and no compute processes. The test read the original guest timestamps from the authenticated Thermal Manager, checked P100 utilization and temperature and polled HP Aux Fan channel 6 directly. It renewed HB ON and sent distinct real TEMP samples during the stepped test. Seven settled samples per duty, roughly 4.4 seconds from first to last, gave the following results. Repeated host reads can see the same cached HP sample.

| Requested / applied | Median AUX RPM | Raw range RPM | P100 | HP fault |
|---|---:|---:|---:|---:|
| 100 / 100 | 4126 | 4118–8264 | 28 C | 0 |
| 75 / 75 | 4120 | 4106–8298 | 28 C | 0 |
| 50 / 50 | 4112 | 4101–8174 | 28 C | 0 |
| 25 / 25 | 4112 | 4109–8264 | 28 C | 0 |

All timestamps are host local time. At 10:34:03 serial traffic stopped at 25/25, with the descriptor open to avoid a reset. After about 12.7 seconds of silence STATUS reported FAILSAFE STALE at 100/100. The last silent tach reading was 4109 RPM. The test helper expected LINK specifically and exited 1. In firmware a valid temperature can expire before its newer heartbeat, faulting STALE and clearing the leases. The final explicit FAULT returned OK and STATUS confirmed FAILSAFE HOST at 100/100 before the port closed.

The tach showed intermittent near-double readings even at 100%. No convincing physical slowdown or subsequent acceleration was demonstrated. Automatic integration is gated on reliable tach and a demonstrated blower response. Check the PWM signal at the blower connector and independently verify tach before repeating. The VM was left running. [Raw test output](../evidence/installed-pwm-20261201.log) · [Test helper as executed](../scripts/installed_pwm_test.py)

## Installed blower retest after reseating the pin

On 2026-12-01 at 10:42–10:43 CET, actual guest NVML temperature was 28–29°C, initial P100 utilization was zero, and HP Aux Fan fault remained zero. Median RPM for the final seven readings of each settled step was 4137 at 100%, 3386 at 75%, 2523 at 50% and 1336 at 25%. A few HP samples read about double the surrounding tach values. With serial traffic silent at 25%, the tach rose from 1335 to 3699 and then settled at 4129–4140. STATUS confirmed FAILSAFE STALE at 100/100. The helper accepted either freshness or link expiry and explicitly restored FAULT before closing. The installed circuit now demonstrates physical speed regulation and loss-of-communication recovery. [Raw retest](../evidence/installed-pwm-20261201-retry.log)
