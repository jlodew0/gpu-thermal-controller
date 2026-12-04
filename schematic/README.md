# Schematic and pinout

Two schematic images are shipped:

| File | Content |
| --- | --- |
| `controller-schematic.png` | Controller schematic as used for the perfboard assembly (single-channel PWM gate driver for the GPU blower: LGT8F328P MiniEVB, series gate resistor, failsafe gate pull-down, USB-UART). Caption pending operator visual confirmation during release review. |
| `led-schematic.png` | Board LED/indicator reference excerpt (PB5 / D13, R6, D3 per the LQFP32 Nano reference schematic); the production firmware keeps the LED off in every state (see docs/HARDWARE.md). |

The authoritative textual pinout and wiring diagram are in
[docs/WIRING.md](../docs/WIRING.md); the board profile and timer
calculations are in [docs/HARDWARE.md](../docs/HARDWARE.md).

Provenance: images exported from the operator's controller project.
They contain no board serials or credentials. The upstream reference
Nano schematic is linked in docs/HARDWARE.md rather than republished.
