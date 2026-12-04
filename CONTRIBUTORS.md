# Contributors

This repository combines and releases two existing projects:

- **LGT8F328P-PWM-Controller** — controller firmware, serial protocol,
  host adapter, commissioning and validation tooling.
- **HP-Z4-G4-Thermal-Management** — Linux thermal-management service
  (host monitor/server and guest telemetry agent).

Attribution is preserved as follows:

- **Board operator** — system design, hardware assembly and electrical
  safety envelope, physical validation and approval of this release.
- **AI assistance (Codex)** — firmware, service code and documentation
  were prepared with AI assistance under the operator's direction;
  every change was operator-reviewed and operator-approved before
  publication. This disclosure is made per the operator's instructions.
- **Third-party components** (retained under their own licenses):
  - [lgt8fx](https://github.com/dbuezas/lgt8fx) — LGT8F328P Arduino
    board package and register definitions, by dbuezas and contributors.
  - [arduino_nulllab](https://github.com/nulllaborg/arduino_nulllab) —
    LGT328P-LQFP32-Nano reference board documentation.
  - lgt8fx8p Optiboot bootloader variant ([bootloader
    source](https://github.com/dbuezas/lgt8fx/blob/v2.0.7/lgt8f/bootloaders/lgt8fx8p/optiboot.c)).
  - Arduino AVR GCC / AVR libc / binutils 7.3.0-atmel3.6.1-arduino7,
    avrdude 6.3.0-arduino17, pySerial 3.5.
  - The Linux kernel `hp-wmi-sensors` hwmon driver (upstream), which
    exposes the HP AUX fan tachometer and fault channel used by the
    host supervisor.

The original project repositories remain the private provenance of
record; this release contains sanitized copies only.
