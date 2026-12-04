# Board and timing profile

The operator counted eight leads per side on the MCU on COM4, identifying the Nano-style LQFP32. The earlier reference photos depict an LQFP48. Use `328.menu.variant.modelP` (`lgt8fx8p`). D9 is PB1/OC1A and D13 is PB5/SCK. The connected board has a CH9340C bridge and external 16 MHz crystal. [Board definitions](https://github.com/dbuezas/lgt8fx/blob/v2.0.7/lgt8f/boards.txt) · [pin table](https://github.com/dbuezas/lgt8fx/blob/v2.0.7/lgt8f/variants/standard/pins_arduino.h)

Firmware 1.2.0 uses the board’s external **16.000 MHz crystal**. At startup D9 drives low. The CPU temporarily selects divide-by-two, enables the external high-speed oscillator (OSCMEN), preserves the existing source and enables the independent 32 kHz LFRC for the watchdog (RCKEN, WCLKS). With interrupts disabled, each PMCR change follows its unlock within the documented six-cycle window. The software arms the reset watchdog, allows crystal startup time, selects PMCR[6:5]=01, executes two NOPs and sets CLKPR to divide-by-one. The foreground checks clock-source and divider readback. The internal HFRC remains enabled; the CPU runs from the crystal. The bootloader retains its own initialization. [LogicGreen databook, clock switching, pp. 39–41](https://raw.githubusercontent.com/watterott/LGT8F328P-Testing/master/LGT8FX8P_databook_v1.0.5-English.pdf#page=40)

Timer1 uses phase-correct PWM mode 10, ICR1 as TOP, normal timer clock and prescaler 1. Frequency is 16,000,000 / (2 × 1 × 320) = **25,000 Hz nominal**, period 40 µs. One compare count is 0.3125 percentage points (about 8.32 bits). The API accepts whole percentages. Timer0 in CTC mode counts 0–249 at CPU/64, producing exactly 1000 nominal ticks per second. Compile-time checks verify both exact clock products, register ranges and the UART divider/error budget. [Timer1 register notes](https://github.com/dbuezas/lgt8fx/blob/v2.0.7/lgt8f/cores/lgt8f/lgtx8p_documentation.h)

| Host baud | Sampling | UBRR0 | Nominal MCU baud | Error |
|---:|---|---:|---:|---:|
| 115200 | normal, 16× | 8 | 111111 | −3.55% |
| 115200 | double, 8× (selected) | 16 | 117647 | +2.12% |
| 38400 | normal, 16× | 25 | 38462 | +0.16% |

Double-speed sacrifices sampling margin but gives the closer divider at 115200. The software preserves U2X when clearing TX-complete. The 38400 row is a lower-error fallback for a future bridge that fails qualification. Both ends currently use 115200, 8N1. Boot upload stays at 57600.

| Requested fan duty | D9 high | OCR1A target | Blue high time |
|---:|---:|---:|---:|
| 25% | 75% | 240 | 10 µs |
| 50% | 50% | 160 | 20 µs |
| 75% | 25% | 80 | 30 µs |
| 100% | 0% | OC1A disconnected | continuously high with pull-up |

The low GPIO latch takes control at 100%. On PWM re-entry the driver stays high impedance with the external gate pull-down holding the MOSFET off while the compare value latches. Inspect the first driven pulse at the gate during commissioning. Measured electrical duty, switching delays and actual RPM belong in the bench record. Duty is a PWM command, not a calibrated fraction of maximum RPM.

The Sunon PFC0251BX-C010-S99 (Dell J50GH-A01) is rated 12 V, 0.57 A, 6.84 W. The HP AUX header rating and blower startup current remain unverified. Keep HP fan fault reporting active.

The production configuration introduced in 1.2.1 disables HFRC after verifying external clock selection and gates ADC, SPI, TWI, Timer2 and Timer3. Version 1.2.3 biases the unused LQFP32 GPIO. [Pin assignments and electrical exceptions](POWER-REVIEW.md#production-pin-and-peripheral-settings)

## Blue L indicator

On the Nano reference schematic, PB5 (package pin 17) connects to D13 and drives R6 and D3 in series to ground. Driving PB5 high lights the LED. The schematic depicts another board revision with a different LED color and USB bridge; the firmware uses the Nano D13 mapping. In 1.2.2 DDRB5 was cleared and PORTB5 set, so its internal pull-up could source enough current to illuminate a modern LED. The operator observed L turn off and back on during 1.2.3 commissioning with state-dependent PB5 output control, consistent with the reference polarity. Actual pull-up current was not measured. [Nano schematic, D3/R6](https://github.com/nulllaborg/arduino_nulllab/blob/72d455d5b07dc65efad050cc7e2392abeb2d842a/doc/LGT328P-LQFP32-Nano.pdf)

Firmware 1.2.4 clears the PB5 latch after bootloader handoff and before enabling its output driver. PB5 stays low throughout application execution, including startup and faults. The bootloader controls the pin before handoff.
