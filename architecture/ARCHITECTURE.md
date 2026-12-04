# Distributed thermal-management architecture

This documents the architecture actually deployed and validated by the
operator: a Proxmox host with a Tesla P100 PCIe 16 GB passed through to
an Ubuntu VM via PCIe VFIO. Nothing here describes a configuration that
has not been built unless it is explicitly marked **unvalidated**.

## Topology

```
┌──────────────────────────── Proxmox host ────────────────────────────┐
│                                                                       │
│  gpu-thermal-manager.service (server.py, root directory of service/)  │
│   Monitor                                                             │
│    ├── hwmon polling (sensors.py): HP WMI fan6 "Aux Fan"              │
│    │     tach + fault, CPU/NVMe/ambient temperatures                  │
│    ├── guest packet validation + freshness (monitor.py Guest)         │
│    └── alarms + SQLite history + dashboard (dashboard.html)           │
│   PWM Supervisor (p100_pwm.py)                                        │
│    ├── one serial worker owns the USB controller port                 │
│    ├── renews HB/TEMP leases only with authenticated fresh samples    │
│    └── verifies controller state, uptime and full-cooling on faults   │
│   HTTPS server (server.py): /api/telemetry (guest bearer token),      │
│    /api/live and /api/history (operator basic auth), TLS 1.2+         │
│                                                                       │
│   USB serial ──────────▶ LGT8F328P controller (firmware/)             │
│   qemu.slice cgroup ◀── VM running/stopped observation                │
└───────────────────────────────────────────────────────────────────────┘
   ▲ HTTPS bearer telemetry, 1 Hz, pinned CA, expiry window
   │
┌──┴──────────────────── Ubuntu AI VM ──────────────────────────────────┐
│  gpu-thermal-agent.service (agent.py)                                 │
│   ├── NVML sampler (gpu.py): temperature, power, utilization,         │
│   │     errors; re-enumerates each packet; keeps one NVML session     │
│   └── token from systemd LoadCredential, CA-pinned TLS                │
│  Tesla P100 PCIe 16 GB via VFIO (BDF configured in guest.json)        │
└───────────────────────────────────────────────────────────────────────┘
```

The **microcontroller is the cooling authority**. The guest can only
report temperature; the host can only renew leases, set the profile and
request faults. The MCU interpolates its own curve, enforces its own
minimum, ramps applied duty down at most 1 %/200 ms, expires heartbeat
and sample leases at 5 s, latches 70 °C, and resets via its own 32 kHz
watchdog. Wiring is passive-safe: the external 10 kΩ gate pull-down
forces the blower to full speed whenever the MCU is unpowered, reset or
not driving PWM.

## Component responsibilities

### Host: `gpu-thermal-manager.service`

- Polls hwmon every `interval_seconds` (10 s deployed) and keeps a
  bounded SQLite history (7 days deployed).
- Validates guest packets: timestamp within the freshness window,
  device list shape, per-metric ranges, ordering and duplicates.
- Raises alarms for missing/faulty sensors; alarms also raise
  `maximum_required`.
- Runs the PWM supervisor in a dedicated thread (enabled only when
  `p100_pwm_enabled` is true — not present in the example config, so
  supervision is opt-in).
- Serves the dashboard and live/history APIs over TLS with two
  credentials: operator basic-auth (dashboard) and guest bearer token
  (telemetry). Credentials come from systemd `LoadCredential`.

### Guest: `gpu-thermal-agent.service`

- Reads `guest.json` (endpoint, CA file, GPU UUID, P100 BDF, interval).
- Streams one NVML sample per second over CA-pinned HTTPS with the
  bearer token; every packet is a new acquisition with its own
  wall-clock timestamp.
- Reports errors explicitly (enumeration, field and init return
  codes); reports nothing else, makes no actuator decisions.

### Controller: LGT8F328P firmware

- State machine STARTUP / VM_OFFLINE_CONFIRMED / AUTOMATIC / MANUAL /
  FAILSAFE; reasons LINK, STALE, CRITICAL, INPUT, UART, HOST, INTERNAL.
- Fixed temperature knots 25–70 °C, configurable curve (RAM only),
  configured minimum, hysteresis, offline target, 5 s manual lease.
- 25 kHz phase-correct PWM on D9 (PB1/OC1A); 100 % duty releases OC1A
  and latches the pin low (full cooling).
- 1 kHz timer tick, UART 115200 8N1, watchdog divider code 4 (≈1 s),
  reset cause preserved in `reset_flags`.

### Communication protocols

| Link | Protocol | Authentication | Document |
| --- | --- | --- | --- |
| Host ↔ controller | Serial protocol v1, 115200 8N1, CRC-8, one outstanding request | None on the wire — the host serial worker is the only writer; replay/duplicate timestamps are rejected in the host adapter | [docs/PROTOCOL.md](../docs/PROTOCOL.md) |
| Guest → host | HTTPS POST `/api/telemetry`, JSON packet, 1 Hz | Bearer token (systemd credential), CA-pinned TLS | [docs/INSTALL.md](../docs/INSTALL.md) |
| Host → sysfs | hwmon reads (fan tach/fault, temperatures) | OS permissions (read-only) | [docs/HARDWARE.md](../docs/HARDWARE.md) |

## Deployment

Both units run unprivileged (`DynamicUser=yes`, no capabilities,
restricted address families). Site steps, credential generation, TLS
setup and the enroll flow are in [docs/INSTALL.md](../docs/INSTALL.md).
Summary:

1. **Host**: install `service/` under `/opt/gpu-thermal-manager/current`,
   write `config.json` (listen address, real GPU UUIDs, thresholds),
   generate `dashboard-password`, `agent-token`, `host.key`/`host.crt`
   under `/etc/gpu-thermal-manager/`, enable
   `gpu-thermal-manager.service`. Verify the dashboard over TLS and the
   alarm behavior with the guest stopped.
2. **Guest**: install the same tree, write `guest.json` (host endpoint,
   CA file, GPU UUID, P100 BDF), provision the same `agent-token`, enable
   `gpu-thermal-agent.service`. Verify fresh telemetry on the dashboard.
3. **Controller**: flash firmware 1.2.4, commission per
   [docs/COMMISSIONING.md](../docs/COMMISSIONING.md), then set
   `p100_pwm_enabled: true` on the host **only after** the installed
   blower test passes ([scripts/installed_pwm_test.py](../scripts/installed_pwm_test.py)).

## Verified failure scenarios

All of the following were observed on the deployed system or on the
isolated bench; evidence references are in
[docs/VALIDATION.md](../docs/VALIDATION.md) and
[docs/TELEMETRY-RECOVERY.md](../docs/TELEMETRY-RECOVERY.md).

| Failure | Chain reaction | Outcome |
| --- | --- | --- |
| Host↔MCU link lost (serial open reset, cable, port error) | Heartbeat lease expires (5 s) | `FAILSAFE LINK`, 100 % duty; auto-recovers after fresh HB + TEMP |
| Guest telemetry stale/absent (agent stopped, NVML broken, network down) | Host supervisor stops renewing leases and sends FAULT | `FAILSAFE HOST`, 100 % duty; recovers after healthy samples |
| Guest NVML unavailable (driver/userspace mismatch during R580 benchmarks) | Supervisor FAULT stream | 100 % duty held for the whole outage; returned to `AUTOMATIC` after telemetry restoration (operator-confirmed) |
| UART framing/overrun/overlap | Receiver discards line, invalidates leases | `FAILSAFE UART`, 100 % duty |
| Implausible tachometer reading (6269 RPM / fault bit) | Supervisor rejects sample and sends FAULT | `FAILSAFE HOST`, 100 % duty; workload stopped |
| Temperature ≥ 70 °C (or latch above 65 °C) | MCU latches | `FAILSAFE CRITICAL`, 100 % duty until a fresh ≤65 °C sample |
| Firmware hang | Independent 32 kHz watchdog | Reboot in ≈1.011 s, `STARTUP` full cooling, `reset_flags=8` |
| VM stopped | Authoritative HB OFF observation | `VM_OFFLINE_CONFIRMED`, configured offline duty (deployed 100 %) |
| MCU unpowered / reset / not driving | External 10 kΩ gate pull-down | Blower at full speed (electrically verified direction; gate waveform through reset still pending scope work — see SAFETY.md) |

## Standalone non-virtualized possibilities

The design is hardware-independent where the following abstractions are
plugged in; **none of these are validated** — they are noted as
integration points only:

- **Native GPU (no VM)**: `server.py` already samples a locally bound
  NVIDIA device through the `local-nvml` path, and `monitor.py`
  validates it like guest telemetry. A supervisor that renews leases
  from the local sampler instead of `Guest.current()` would remove the
  VM dependency. **Unvalidated** — no run has exercised it.
- **Other hypervisors/VM-state sources**: `p100_pwm.vm_present()` reads
  a QEMU cgroup scope; `host/client.py` `Bridge.update(vm, ...)`
  accepts any authoritative running/stopped observation. A different
  VM-state provider is an integration point. **Unvalidated**.
- **Other tachometer providers**: the supervisor consumes HP WMI
  hwmon `fan6` ("Aux Fan"). Any provider exposing RPM + fault in hwmon
  could feed it after adjusting `aux()` and the alarm table.
  **Unvalidated**.
- **Controller-only use**: the MCU alone with the console
  ([host/client.py](../host/client.py)) and manual commands is fully
  functional and bench-validated, but without the host supervisor there
  is no tachometer feedback — do not reduce duty below 100 % without
  independent RPM evidence.
