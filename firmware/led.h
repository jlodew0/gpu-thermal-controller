#pragma once

// Preload LOW before enabling the output driver on the active-high L indicator.
static inline void disable_onboard_led(void) {
    PORTB &= ~_BV(PB5);
    DDRB |= _BV(PB5);
}
