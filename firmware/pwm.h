#pragma once
#include "control.h"

// Include after the target register definitions (or their native test doubles).
typedef struct {
    uint16_t compare;
    uint32_t primed_at;
    bool priming;
} PwmOutput;

static inline void apply_pwm(PwmOutput *p, unsigned duty, uint32_t now) {
    uint16_t next = gate_compare(duty);
    if (!next) {
        TCCR1A = _BV(WGM11);       // OC1A detached, PORTB1 latch permanently low.
        DDRB |= _BV(PB1);
        p->compare = 0;
        p->priming = false;
        return;
    }
    if (p->compare != next) {
        if (!p->compare) {
            DDRB &= (UINT8_MAX ^ _BV(PB1));  // External 10k keeps the MOSFET off.
            p->priming = true;
        }
        OCR1A = next;
        TCCR1A = _BV(WGM11) | _BV(COM1A1);
        p->compare = next;
        p->primed_at = now;
    }
    // Even across a tick edge this allows >=1 ms (25 PWM periods) for TOP
    // transfer and both compare edges before the pin driver can see OC1A.
    if (p->priming && now - p->primed_at >= 2) {
        DDRB |= _BV(PB1);
        p->priming = false;
    }
}
