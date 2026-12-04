# Release notes — v1.2.4

First public release of the GPU thermal and PWM controller. The version
tracks the production firmware version 1.2.4 (`firmware/protocol.h`,
`FAN_FW_VERSION`).

## What is included

- **LGT8F328P firmware 1.2.4** — temperature curve with fixed knots,
  configured minimum and hysteresis, 5 s heartbeat/sample/manual
  leases, 70 °C critical latch, independent 32 kHz watchdog (≈1 s),
  25 kHz phase-correct PWM, fail-closed serial protocol v1 (CRC-8).
- **Host serial client and protocol adapter** (`host/`).
- **Linux thermal-management service** (`service/`) — hwmon monitor,
  authenticated guest telemetry receiver (TLS + bearer token),
  dashboard, SQLite history, and the PWM supervisor with the
  tachometer plausibility guard; systemd units and example
  configurations.
- **Controller schematic exports and wiring/pinout documentation**
  (`schematic/`, `docs/WIRING.md`, `docs/HARDWARE.md`).
- **Build, commissioning and validation tooling** (`scripts/`).
- **Sanitized physical validation evidence** (`evidence/`) and the
  architecture, deployment, validation and telemetry-recovery
  documentation (`architecture/`, `docs/`).

## Validated scope

Physically validated on the operator's Tesla P100 PCIe 16 GB inside an
HP Z4 G4 Proxmox host with PCIe VFIO passthrough (see
[docs/VALIDATION.md](VALIDATION.md) for the full evidence, including
the installed-blower duty-to-RPM table, the supervised-load runs, the
watchdog timing and the NVML telemetry-loss incident). Everything else
is marked unvalidated in the documentation; see
[architecture/ARCHITECTURE.md](../architecture/ARCHITECTURE.md) for the
standalone integration points.

## Changes relative to the private source projects

- Combined the two source projects into one repository.
- Removed private infrastructure details: IP addresses, hostnames,
  accounts, GPU UUIDs, USB serial numbers, SSH keys, certificates and
  site paths. Site configuration now lives in
  `service/config.example.json` / `service/guest.example.json` and the
  `GPU_THERMAL_*` environment variables.
- The supervisor and the installed-blower test refuse to start until
  the site configuration is provided.
- No safety-relevant behavior was changed: the firmware is identical
  to the validated production image (HEX SHA-256 `020579f5…63071`,
  see [docs/TEST-RESULTS.md](TEST-RESULTS.md)); the service logic and
  tests are preserved with only path/name/parameter changes.

## Known limitations

- Standalone (non-virtualized) deployments and non-HP tachometer
  providers are documented as unvalidated integration points.
- The gate waveform through reset, brown-out trip point and crystal
  failure recovery remain electrically unqualified (see
  [docs/SAFETY.md](SAFETY.md)).
- The two schematic exports carry captions that the operator should
  visually confirm once before publication.

## Compatibility notes

- Deployed private installations of the source projects continue to
  use their existing paths and service names; this release uses
  `gpu-thermal-manager` names and `/opt/gpu-thermal-manager` /
  `/etc/gpu-thermal-manager` paths. Rename back if you redeploy this
  tree over an existing installation.
- The serial protocol is protocol v1; the host client accepts firmware
  identity strings 1.0.0 through 1.2.4.

Prepared with AI assistance and approved by the account owner.
