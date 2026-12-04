# Fan serial protocol v1

Point-to-point USB UART, 115200 baud, 8N1, no flow control. Open once, allow 3.2 seconds for auto-reset, discard boot noise and query ID. Use one writer and **one outstanding request**. Wait for the complete reply before sending again. A timeout or truncated reply ends the session. Reconnect, identify and resume with current state. Opening a port may pulse DTR/RTS despite the requested deasserted levels.

A request is printable ASCII `1 COMMAND arguments*HH\n`. LF is one byte (0x0A). Use uppercase commands, one space between tokens and decimal unsigned integers. The maximum is 95 bytes before LF including checksum. HH is uppercase CRC-8, polynomial 0x07, initial 0, no reflection or final XOR, over all bytes before the asterisk. Example ID frame in hex is `31 20 49 44 2A 43 31 0A`. Responses are LF-terminated ASCII, up to 143 bytes including LF. The supplied console takes the command body and builds the frame.

| Body after version | Meaning |
|---|---|
| ID | Returns `OK P100-FAN fw=1.2.4 protocol=1` for the production application |
| HB ON / HB OFF | Heartbeat carrying a current running / confirmed stopped VM observation |
| TEMP c age | Distinct GPU sample, whole °C 0–125 and acquisition age 0–4999 ms. Send only after HB ON. |
| FAULT | Unknown VM state, telemetry error or other host fault. Immediate full cooling |
| AUTO | Release manual override. Automatic operation still requires both online leases |
| MAN d | Cooling floor, configured minimum through 100. Effective target is the maximum of MAN, configured minimum and hysteretic curve. Only an accepted MAN renews the 5000 ms manual lease. With valid online data, expiry returns to AUTOMATIC |
| MIN d | Runtime minimum, compiled floor through 100, applied in every reduced-cooling state |
| OFFLINE d | Offline target from current minimum through 100. Default 100. Commission before lowering |
| HYST c | Falling temperature deadband 0–10 °C |
| CURVE d0 d1 d2 d3 d4 d5 d6 d7 d8 | Replace all duty values atomically, each 25–100, nondecreasing, last 100. Knots are 25,35,40,45,50,55,60,65,70 °C |
| CONFIG | Returns min, offline, hyst and comma-separated curve, e.g. `OK min=25 offline=100 hyst=2 curve=25,25,30,40,50,60,75,90,100` |
| STATUS | Returns state, reason, req, applied, uptime_ms, temp age_ms and reset_flags (decimal loader MCUSR copy) |

Example status is `OK AUTOMATIC NONE req=30 applied=82 uptime_ms=3620 temp=40 age_ms=120 reset_flags=8`. Both duties represent fan PWM high percentage. Applied is the software output setting. Tach/RPM is reported separately by HP. Uptime wraps modulo 2³² ms (about 49.7 days). Unavailable sample fields are −1. FAILSAFE reasons are LINK, STALE, CRITICAL, INPUT, UART, HOST or INTERNAL. An internal hardware fault may reset before a reply. Inspection commands leave freshness timers unchanged.

Valid changes return `OK`. A valid critical reading also returns OK and triggers FAILSAFE. Query STATUS to observe the outcome. Invalid frames/unsafe settings return `ERR FRAME`; rejected temperature/state/age can return `ERR TEMP`. An error invalidates the operating leases. Configuration lives in RAM and is readable after changes. There are no EEPROM writes.

If a frame arrives while the previous reply is transmitting, the controller preserves that reply, drops the overlapping line through LF without an acknowledgement, invalidates the operating leases and enters FAILSAFE UART. The transmitter remains busy through the hardware TX-complete indication for the final stop bit. Resume with one outstanding request.

The wire format has no authentication or replay counter. CRC catches accidental request corruption. Only the trusted serial worker may write to the port. It must deduplicate NVML timestamps and prohibit replaying old state after reconnect. The adapter sends one heartbeat per poll, normally once per second.
