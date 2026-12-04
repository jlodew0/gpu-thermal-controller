# Perfboard wiring

Power down and isolate supplies for assembly. With the IRLZ44N TO-220 marking facing you and leads pointing down, pins from left to right are **1 gate, 2 drain, 3 source**. The metal tab is drain. Insulate it from chassis, heatsinks and perfboard mounting hardware. [Infineon IRLZ44N package drawing](https://www.infineon.com/assets/row/public/documents/24/49/infineon-irlz44n-datasheet-en.pdf#page=8)

```text
USB-C ─── Nano board (power + UART)
                D9 ──[220 Ω]──●──────── G (1)
                              │           Q1 IRLZ44N
                            [10 kΩ]       D (2 + tab) ───── blue PWM ─── fan internal pull-up
                              │           S (3)
               GND ───────────●────────────┘
                              └──────────── HP AUX GND ──── black ────── fan GND
                                            HP AUX +12 V ── red ──────── fan supply
                                            HP AUX tach ◀── yellow ───── fan tach
                                            HP AUX PWM ── insulated end
```

| From | To | Assembly detail |
|---|---|---|
| Nano D9 | 220 Ω then Q1 pin 1 | Place series resistor close to gate |
| Q1 gate, after 220 Ω | 10 kΩ then Q1 pin 3 | Pull gate low even with USB removed |
| Q1 pin 3 | Nano GND and HP AUX GND | Keep short. Retain the blower’s original black power return |
| Q1 pin 2 | Fan-side blue PWM lead | Fan supplies its own pull-up |
| HP AUX red, black, yellow | Original fan supply, return, tach | Preserve connector positions and HP tach monitoring |
| HP-side PWM contact | Disconnect and individually insulate | Check isolation from blue and drain |
| USB-C | Board connector | Sole board power and serial connection |

Confirm connector functions on the actual harness before using wire colors. Keep +12 V entirely on the HP-to-fan wiring. The perfboard carries the PWM signal and ground reference. Check for solder bridges and drain-to-tab continuity before power. Use the dummy pull-up in [commissioning](COMMISSIONING.md) until the output stage passes.
