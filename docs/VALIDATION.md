# Physical validation results

Everything below was measured on the operator's hardware: the
LGT8F328P controller board, the Sunon PFC0251BX-C010-S99 (Dell
J50GH-A01) blower of the Tesla P100 PCIe 16 GB, and the HP Z4 G4 host.
Bench details, per-version tables and SHA-256 digests are in
[docs/TEST-RESULTS.md](TEST-RESULTS.md) and
[docs/COMMISSIONING.md](COMMISSIONING.md); sanitized raw logs are under
`evidence/`.

## 1. Firmware bench commissioning (2026-12-01, isolated board)

Firmware **1.2.4** (production), LQFP32 MiniEVB, external 16 MHz
crystal, bootloader at 57600 baud.

- All four manual targets (25/50/75/100), configured-minimum
  enforcement, manual lease expiry, heartbeat link loss and recovery,
  overlapping-request handling, VM_OFFLINE_CONFIRMED state: pass.
- UART stress: **1024/1024** request/response pairs, 9,344 ticks in
  9.343833 s — no frame loss.
- Isolated watchdog hang test (dedicated bench image): foreground hang
  at settled MAN 50 → watchdog reboot in **1.011 s** to `STARTUP`
  req=100 applied=100, `reset_flags=8` (WDRF), same serial connection
  resumed (uptime restarted at 4215 ms observed).
- Production image: flash 5,662 B / 29,696 B limit; SRAM 703 B /
  2,048 B limit.

Not measured (deferred): D9 gate voltage/edge quality through reset,
brown-out trip point, USB current, physical crystal failure, stack
high-water mark. See [docs/SAFETY.md](SAFETY.md) for the evidence
boundary.

## 2. Installed blower PWM (2026-12-01)

- **First run failed**: a loose gate-wire pin produced no physical
  slowdown (≈4120 RPM at all four duties) and intermittent doubled tach
  readings (8264/8298/8174). The supervisor-side 12.7 s silence then
  produced `FAILSAFE STALE req=100 applied=100` — the failsafe itself
  worked. Root cause: assembly, not firmware.
- **Retest after reseating the pin passed.** Settled median RPM at
  100/75/50/25 % duty: **4137 / 3386 / 2523 / 1336 RPM** (guest NVML
  28–29 °C, HP fault 0). On deliberate silence at 25 % the blower
  spun back to 4129–4140 RPM with `FAILSAFE STALE 100/100` — physical
  speed regulation and loss-of-communication recovery demonstrated.

## 3. Supervised P100 runs (2026-12-01)

- **First load run** (125 rows): AUTOMATIC curve tracking, applied
  duty 35 → 48 % (1835 → 2448 RPM), P100 30 → 49 °C peak, 119.1 W,
  97 % utilization. No anomalous tach rows.
- **GEMM run** (208 rows): peak 57 °C, 148.0 W, 100 % utilization,
  applied duty up to 66 % (≈3100 RPM). At 208 s the HP AUX channel
  held an implausible **6269 RPM** with fault bit 0; the tachometer
  guard rejected the reading and the supervisor sent FAULT →
  `FAILSAFE HOST req=100 applied=100`; the workload was stopped.
- **Median-filter retest** (267 rows): the hardened tachometer accepted
  isolated high readings (6172–6282 flagged `high RPM rejected`, 12→28
  rejected samples) while AUTOMATIC continued; a sustained ≈6200 RPM
  window exhausted the 8 s validity and again produced
  `FAILSAFE HOST 100/100` (peak 57 °C, 147.6 W). Healthy feedback
  restored → automatic cooldown returned to 40/40 at 44 °C.
- **Engines-disabled retry (2026-12-03)**: thermal probe aborted on
  high raw AUX tach (8275 raw / 4120 filtered), stock R580.178.04
  recovery byte-verified (4 KiB CUDA copy), final idle **31 °C,
  28.232 W, 35 % PWM, 1835 raw / 1839 filtered RPM** with the
  controller at `AUTOMATIC req=35 applied=35`.

## 4. Monitoring and telemetry service

- Monitoring commissioning: dashboard authentication matrix
  (200 operator / 401 anonymous / 403 wrong bearer), live P100 sample
  (30 °C / 28.232 W / 0 %), AUX 4140 RPM, A400 power recorded as
  unsupported (NVML rc=3).
- Guest sender cadence: six packets at 1.003–1.006 s intervals with
  one retained NVML session (fixes the original ≈2.4 s per-sample
  reopen).
- Deliberate sender-stop and receiver-stop tests and the R580
  NVML-telemetry-loss incident: see
  [docs/TELEMETRY-RECOVERY.md](TELEMETRY-RECOVERY.md).

## 5. Physically validated vs. software-only tested

The two categories are kept separate on purpose: physical evidence
comes from the operator's hardware; software-only tests prove the logic
but say nothing about the electrical/thermal behavior.

### Physically validated (operator hardware)

| Established | Evidence |
| --- | --- |
| Duty→RPM response of the installed blower (100/75/50/25 % → 4137/3386/2523/1336 RPM) | `evidence/installed-pwm-20261201-retry.log` |
| Failsafe full-cooling on link/stale/UART/HOST/CRITICAL faults | installed logs + `evidence/p100-supervised-*.jsonl` |
| Watchdog reboot ≈1.011 s through the installed bootloader | `docs/TEST-RESULTS.md` (wdt logs) |
| Supervised load runs: curve tracking to 66 %, tach-guard trips, recovery to AUTOMATIC | `evidence/p100-supervised-*.jsonl`, `evidence/aux-*.jsonl` |
| NVML telemetry loss → full cooling → recovery ladder | `docs/TELEMETRY-RECOVERY.md` |
| Service auth matrix, live telemetry pipeline, 1 Hz sender cadence | monitoring commissioning evidence |

### Software-only tests (no hardware claim)

| Suite | Environment | Result (release verification run) |
| --- | --- | --- |
| Native firmware tests — controller states, frame parser, timer arithmetic, PWM assertions, production + watchdog-bench builds | MSVC, Windows | pass ×2 (exit 0) |
| Python service suite — 23 tests: monitor, guest packets, sender recovery, hwmon renumbering, PWM supervisor, tachometer guard, TLS integration, NVML sampler (fake sysfs) | Ubuntu 26.04 (isolated `/tmp` copy; production services untouched) | 23/23 OK |
| Serial host-adapter tests (Bridge/frame logic) | part of the 23-test suite | pass |

### Not established

- Safe airflow at any duty without live temperature supervision.
- Gate waveform through reset; crystal-failure recovery (analysis only).
- Header current capacity; MOSFET edge quality at the gate.
- 5-minute sustained-load qualification.
- Any behavior with other GPUs, hosts, hypervisors or tach providers.

Relevant raw logs: `evidence/installed-pwm-20261201*.log`,
`evidence/p100-supervised-*.jsonl`, `evidence/aux-*.jsonl/json`.
