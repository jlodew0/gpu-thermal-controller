# Third-party components and licenses

The repository itself is MIT-licensed (see [LICENSE](../LICENSE)). The
following third-party components are used. None of them are
redistributed inside this repository: the firmware toolchain, board
package and Python library are **downloaded by `scripts/setup.py` at
build time** from the pinned sources and checksums recorded in that
script, and the kernel driver is expected to be provided by the host
distribution.

| Component | Version / ref | License | Notes |
| --- | --- | --- | --- |
| Arduino AVR GCC / AVR libc / binutils | 7.3.0-atmel3.6.1-arduino7 | GCC: GPL-3.0 with the GCC Runtime Library Exception; avr-libc: AVR Libc license (permissive); binutils: GPL-3.0 | Downloaded, not redistributed |
| lgt8fx board package (dbuezas) | v2.0.7, commit 307d152b | **No license file and no license statement in the repository** | Downloaded at build time only. Before any redistribution of its files, obtain an explicit license statement from the author |
| lgt8fx8p Optiboot bootloader | part of lgt8fx v2.0.7 | As above (no declared license in the lgt8fx repository) | Referenced in docs; not redistributed |
| arduino_nulllab (nulllaborg) | linked reference only | MIT (per its repository LICENSE) | Reference board documentation only |
| avrdude | 6.3.0-arduino17 | GPL-2.0 | Downloaded, not redistributed |
| pySerial | 3.5 | BSD-3-Clause | Downloaded via `scripts/setup.py`; install separately on Linux hosts (see docs/INSTALL.md) |
| Linux `hp-wmi-sensors` driver | host distribution kernel | GPL-2.0 | Used at runtime through sysfs; not redistributed |
| CH9340C USB bridge driver | host OS | Vendor licensing | Used at runtime through the OS serial layer |

For the LGPL or GPL components listed above this project only links or
invokes them as separate tools/programs or through the runtime OS
interfaces; no GPL-licensed source is included in, or linked into, the
files in this repository.

If you vendor any downloaded component into your own distribution, the
corresponding license and notices must accompany it; the
`scripts/setup.py` SHA-256 pins let you verify exactly which artifacts
were used.
