# GPU Thermal Controller

Independent GPU blower supervision for PCIe-passthrough (VFIO)
accelerators: an **LGT8F328P microcontroller** owns the blower PWM
signal, a **Linux thermal-management service** on the hypervisor host
supervises cooling, and a small **guest telemetry agent** reports GPU
temperature to the host. On any communication, telemetry or sensor
failure the blower returns to **100 % duty** — the chain was exercised
live when NVML telemetry became unavailable during R580 benchmark work
(see [docs/TELEMETRY-RECOVERY.md](docs/TELEMETRY-RECOVERY.md)).

The physical control path is independent of the guest operating
system: the guest can only report temperature; the MCU owns the curve,
the minimum duty, the ramp, the leases and the watchdog.

```
                       Proxmox host (Linux, systemd)
  ┌─────────────────────────────────────────────────────────────┐
  │  thermal-manager service (server.py)                         │
  │   ├─ hwmon tach/fault polling (sensors.py, AUX fan channel)  │
  │   ├─ PWM supervisor (p100_pwm.py) ── USB serial ──────────┐  │
  │   └─ authenticated HTTPS receiver (guest telemetry)       │  │
  └────────────────────────────────────────────────────────────┘  │
        ▲ HTTPS/TLS bearer (1 Hz)                                 │
        │                                                         ▼
  ┌───────────────┐                                     ┌──────────────────┐
  │ Ubuntu AI VM  │  PCIe VFIO passthrough              │ LGT8F328P MCU    │
  │  agent.py     │ ──────────────────────────────────▶ │  firmware 1.2.4  │
  │  NVML sampler │        (Tesla P100 16 GB)           │  curve/lease/wdt │
  └───────────────┘                                     └────────┬─────────┘
                                                                 │ D9 (25 kHz PWM)
                                                        [220 Ω]──┤
                                                      ┌─[10 kΩ]───┤ gate
                                                      │  (failsafe pull-down)
                                                      ▼  IRLZ44N
                                                GPU blower PWM (blue)
                                                +12 V / GND / tach via HP header
```

## Repository layout

| Path | Contents |
| --- | --- |
| `firmware/` | LGT8F328P firmware (production 1.2.4) — curve, leases, watchdog, UART protocol |
| `host/` | Host-side serial client and protocol adapter (`client.py`) |
| `service/` | Linux thermal-management service: host monitor/server, PWM supervisor, guest agent, dashboard, systemd units, example configs |
| `scripts/` | Firmware build/test/commission tooling (downloads pinned toolchains) |
| `tests/` | Host adapter tests, native firmware tests, service tests |
| `schematic/` | Controller schematic and LED reference excerpt |
| `evidence/` | Sanitized physical validation logs (see `docs/VALIDATION.md`) |
| `architecture/` | Distributed architecture, deployment and failure-scenario documentation |
| `docs/` | Hardware, wiring, build, protocol, safety, commissioning, validation, telemetry recovery |

## Validated scope

Validated on the operator's **Tesla P100 PCIe 16 GB** in an **HP Z4 G4**
Proxmox host (Xeon W-2145, 96 GB ECC), with the GPU passed through to an
Ubuntu VM via PCIe VFIO:

- Firmware commissioning, all control states, UART stress, isolated
  watchdog hang (1.011 s reboot to full cooling).
- Installed blower PWM: duty-to-RPM response, link-loss recovery to
  100 %, failsafe on stale telemetry.
- Supervised GPU loads: automatic curve tracking up to 66 % duty,
  tachometer plausibility guard tripping to 100 % on an implausible
  fan reading, median-filter rejection of isolated spikes.
- Guest NVML telemetry loss and recovery (deliberate tests and the
  confirmed R580-benchmark incident).

**Not validated** (do not assume support): other GPU models, other
hosts or hypervisors, other hwmon tach providers, non-QEMU VM state
detection, and the standalone non-virtualized deployments sketched in
`architecture/ARCHITECTURE.md`. See the validation documents before
relying on this project for cooling hardware.

## Safety model (summary)

1. **MCU failsafe**: independent 32 kHz watchdog (≈1 s), 5 s heartbeat
   and sample leases, 70 °C latch, UART errors and internal consistency
   checks all force full duty; the gate is held low (blower full speed)
   by an external 10 kΩ pull-down whenever the MCU does not actively
   drive PWM.
2. **Host supervision**: the supervisor only ever *renews* leases with
   authenticated, fresh guest samples plus a healthy tachometer; any
   anomaly sends FAULT.
3. **Independence**: cooling never depends on the guest OS, the VM,
   the network or the host service — only the MCU and its wiring.

Full details: [docs/SAFETY.md](docs/SAFETY.md).

## Getting started

- Build/flash firmware: [docs/BUILD.md](docs/BUILD.md) and
  [docs/COMMISSIONING.md](docs/COMMISSIONING.md)
- Wiring and hardware requirements: [docs/WIRING.md](docs/WIRING.md),
  [docs/HARDWARE.md](docs/HARDWARE.md)
- Deploy host + guest services:
  [architecture/ARCHITECTURE.md](architecture/ARCHITECTURE.md),
  [docs/INSTALL.md](docs/INSTALL.md)
- Serial protocol: [docs/PROTOCOL.md](docs/PROTOCOL.md)

## License and attribution

MIT — see [LICENSE](LICENSE). Contributors and third-party credits:
[CONTRIBUTORS.md](CONTRIBUTORS.md).

Prepared with AI assistance and approved by the account owner.
