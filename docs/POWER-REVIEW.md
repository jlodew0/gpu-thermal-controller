# External-crystal power review — LGT8F328P MiniEVB

**Decision.** Production 1.2.2 adopts the clock and peripheral settings commissioned in 1.2.1. Once the CPU has switched to the verified 16 MHz crystal, this application can turn off the 32 MHz high-frequency RC (HFRC). It uses RAM configuration, normal synchronous timers and the independent low-frequency watchdog. Retain the polling loop. There is no measured current benefit yet.

## Clock dependencies

| Hardware path | Source and consequence for this controller |
|---|---|
| CPU, SRAM, ordinary program execution | The master mux selects the external crystal; CLKPR /1. The databook permits disabling the previous internal RC after the switch. Ordinary instruction fetch, LPM and mapped program reads are distinct from flash-controller transactions. The experiment continues executing from flash. |
| EEPROM and flash programming | E2PCTL timing is fixed to HFRC/32 (1 MHz). Treat EEPROM reads and writes, flash erase/program and any E2PCTL access as unavailable with HFRC off. Keep the flash-interface PRR1 gate open. Future persistence or self-programming requires an explicit HFRC enable/stabilize/access sequence. The installed uploader runs after reset and has its own clock setup. |
| Timer0 and Timer1 | Synchronous timer clocks use clkIO. The optional boosted path uses the 2× HFRC output and requires F2XEN and the timer clock selector. TCKCSR=0. Timer0 /64 and 250 counts still give 1 ms; Timer1 /1 and dual-slope TOP=320 give 25 kHz nominal. Timer dead-time/boost features are unused. |
| Timer2 and Timer3 | Timer2 can use synchronous clkIO or its separate asynchronous clock (crystal or RC32K per ASSR). Timer3 uses the synchronous clock or its timer input. Both timers are unused and gated. |
| USART0, SPI, TWI | USART asynchronous baud generation uses clkIO; U2X and UBRR0=16 remain in use. SPI master and TWI synchronous logic use the peripheral clock, and slave interfaces can have external/asynchronous functions. Gate unused SPI and TWI. The CH9340C is a separately powered bridge on USB. |
| ADC, DAC, comparator and references | ADC conversion clock comes from the CPU clock through the ADC prescaler. Clear ADEN before gating ADC. DAC, differential amplifier, comparator and references are analog resources with their own enable/routing controls; no additional direct HFRC requirement was identified for this firmware. Their analog supply current cannot be inferred from the PRR setting. Production explicitly disables the two comparators. |
| WDT | WCLKS selects LFRC (nominal 32 kHz) or HFRC/16 (2 MHz). RCKEN and WCLKS stay set, and PRWDT stays clear. The alternative HFRC watchdog setting would invalidate the experiment. |
| GPIO/interrupts, arithmetic accelerator and debug | Synchronous logic uses the core/peripheral domain; some interrupt detection is asynchronous. SWD has an external SWC clock, and programming can still involve the flash controller. Leave reset, SWD, pin-change/external interrupts, voltage detection and debug controls alone. |

The clock tree, flash controller and oscillator switch sequence are described in the manufacturer's programming manual. The bilingual databook also distinguishes timer boost, ADC prescaling, the two WDT sources, and the PRR/PRR1 gates. [Manufacturer manual v1.0.4, clock tree](https://www.prodesign.com.cn/wp-content/uploads/2023/03/LGT8FX8P_databook_v1.0.4.pdf#page=30) · [LogicGreen databook v1.0.5, clock domains and switching](https://raw.githubusercontent.com/watterott/LGT8F328P-Testing/master/LGT8FX8P_databook_v1.0.5-English.pdf#page=38) · [Power control registers](https://raw.githubusercontent.com/watterott/LGT8F328P-Testing/master/LGT8FX8P_databook_v1.0.5-English.pdf#page=50)

The manufacturer's 20170318 SDK function sysClockSource(EXT_OSC) enables the crystal, waits and selects it using protected PMCR writes while retaining the other enable bits. Its internal-source path assumes HFRC is available when it switches back; a future runtime switch must first enable and stabilize HFRC. The manufacturer's Arduino HSP follows a similar sequence. lgt8fx 2.0.7 writes 0x97 then 0xB7, retaining HFRC. Its low-power library demonstrates individual PRR gates; its idle helper also changes WDT configuration and is unsuitable for this controller's continuous reset watchdog. [Vendor SDK source, archived copy](https://github.com/SoCXin/LGT8F328P/blob/c2faf302f65417f98380f05fa633c1c8c3f98b7a/src/lgt8f328p_sdk_v20170318/AVRSTUDIO4/lgt8f328p_adc/lgt8f328p_misc.c) · [LogicGreen HSP](https://github.com/LGTMCU/Larduino_HSP/blob/23a1205536dbda4f0f35c130ef0f16dbc2ad0c4a/hardware/LGT/avr/cores/lgt8f/main.cpp) · [lgt8fx clock initialization](https://github.com/dbuezas/lgt8fx/blob/v2.0.7/lgt8f/cores/lgt8f/main.cpp) · [lgt8fx low-power implementation](https://github.com/dbuezas/lgt8fx/blob/v2.0.7/lgt8f/libraries/lgt_LowPower/src/lgt_LowPower.cpp)

## Clock and power-reduction registers

1. Start with the 1.2.0 sequence. Drive D9 low, keep the current source enabled, enable XTAL and LFRC, arm WDT, wait, select XTAL /1 and check PMCR and CLKPR.
2. With interrupts disabled, disable boosted timer clocks and unlock PMCR again to write **0x36** (1.2.0 uses **0x37**). Only RCMEN changes. CPU source, XTAL enable, independent LFRC enable and WDT clock selection are retained.
3. Clear ADCSRA.ADEN. Write **PRR=0xC5** for ADC, SPI, TC2 and TWI. Write **PRR1=0x08** for TC3. USART0, TC0, TC1, WDT, flash interface and external interrupt gates remain open. No bulk power-down library call or sleep-mode change is made.
4. The foreground checks PMCR, CLKPR, both reduction registers, WDT configuration and Timer1 settings before applying a reduced duty and feeding the watchdog. A detected mismatch releases D9 and stops feeding WDT.

PREFL and PRPCI are other available gates. The limited potential benefit of disabling the flash interface or interrupt block does not justify changing those paths in this trial. Do not gate PRWDT. No EEPROM data, fuses, boot section or factory oscillator calibration values belong in this optimization.

## Crystal loss and recovery

The databook documents a software-controlled mux and warns that selecting a nonoscillating crystal can halt the CPU. No independent crystal-failure detector, status interrupt or automatic failover to a running HFRC is documented for this part. PMCR readback confirms source selection; it cannot prove the crystal is still oscillating after the CPU stops. Leaving HFRC enabled would permit a software switch while code still runs, but does not provide automatic failover.

If the crystal stops during reduced duty, the synchronous PWM may freeze high or low. The independent LFRC watchdog should reset the part; the gate pull-down releases the blower input through reset. The reset clock configuration brings up internal RC. The installed loader and application may subsequently try the crystal again; a persistent crystal failure can prevent serial access and result in repeat resets or a stalled startup. Cooling during these intervals relies on the low latch, reset pin state and external gate pull-down. HFRC need not run throughout normal application execution for the watchdog-reset path. The COM4 test exercises real watchdog reset and restart with HFRC disabled. Physical crystal removal/failure and the gate waveform through reset were not tested.

## CPU idle and power measurement

Idle sleep can stop the CPU while clkIO, timers, UART and LFRC WDT continue. This firmware polls RX, TX-ready and TX-complete. At 115200 8N1 a byte takes about 87 µs, so nearly 12 bytes can arrive during one 1 ms tick. A tick-only wakeup can overrun the UART and delay replies. Keep Idle disabled. An idle design would need RX-complete wakeup with bounded buffering and error capture, TX wakeups or an awake transmitter, atomic work-check/sleep entry, and foreground-only watchdog service. Requalify first-byte reception, back-to-back frames, TX completion, timeouts, PWM priming and hung-main resets before adopting it. Deeper sleep modes that halt synchronous timers do not meet the PWM requirement.

No accessible USB current meter was identified. For a useful comparison, use the same inline data-capable meter, port, cable, board and ambient conditions. Alternate tagged 1.2.0 and experimental 1.2.1 at 16 MHz, measuring VBUS and average current in matched static-100% and active-PWM states with the same serial traffic. Record spread across repeats and instrument resolution. The result includes the USB bridge, LEDs and regulator; the experiment combines oscillator shutdown and peripheral gating. Include 1.2.2 as a third measurement to distinguish GPIO and analog settings from the earlier clock changes.

## Production pin and peripheral settings

On the confirmed LQFP32 Nano-style board running 1.2.4, the application releases the following header pins to input before enabling weak internal pull-ups. The bias defines the idle level without driving an attached signal against a push-pull output. The pull-ups begin after the bootloader handoff. Hardware that requires a defined level through reset needs an external resistor. D9 retains its dedicated low latch and external gate pull-down requirement. [Databook, free port handling, pp. 81–82](https://raw.githubusercontent.com/watterott/LGT8F328P-Testing/master/LGT8FX8P_databook_v1.0.5-English.pdf#page=81)

| Port | Weak input pull-ups | Pins excluded from the GPIO changes |
|---|---|---|
| B | B0, B2–B4 (0x1D) | B1 D9, B5 LED output held low, B6/B7 crystal. |
| C | C0–C5 (0x3F) | C6 hardware reset |
| D | D2–D7 (0xFC) | D0/D1 USB bridge UART |
| E | E1, E3–E5 (0x3A) | E0/E2 SWC/SWD; E6 AVREF remains a high-impedance reference input with its digital receiver disabled |
| F | None | No separate Port F header bank on LQFP32 |

DIDR0=0xFF disables the eight spare ADC-pin digital receivers. DIDR1=0x43 disables the receivers on PD6/7 and PE6/AVREF, preserving PE0/SWC and omitting LQFP48-only pads. The board-specific DIDR2 is left at reset because the v1.0.5 register tables provide explicit mappings for DIDR0/1. Before reusing a header pin, configure its pull-up and digital buffer for its new purpose. [Databook, DIDR0/1, pp. 289–290](https://raw.githubusercontent.com/watterott/LGT8F328P-Testing/master/LGT8FX8P_databook_v1.0.5-English.pdf#page=289)

C0SR and C1SR are explicitly set to their documented reset values of 0x80. This disables both comparators, their interrupts and timer-capture routing. No thermal policy reads a comparator. DAC output and the differential amplifier have enable bits that default off; no application code enables them. Leave analog references, high-current drivers, brown-out/low-voltage control and fuse settings as configured. External and pin-change interrupt enables default off. Timer0 compare A is the only enabled application interrupt; UART remains polled and WDT remains in reset mode. There is no reason to gate the interrupt controller, enter sleep, or globally disable the pull-ups that bias spare pins. Brown-out threshold and physical pin voltages have not been bench-measured. [Databook, AC0 and AC1 registers, pp. 268–274](https://raw.githubusercontent.com/watterott/LGT8F328P-Testing/master/LGT8FX8P_databook_v1.0.5-English.pdf#page=268)
