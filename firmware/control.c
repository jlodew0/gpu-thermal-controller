#include "control.h"
#include <string.h>
static const uint8_t knots[POINTS] = {25,35,40,45,50,55,60,65,70};

void init_control(Control *c) {
    static const uint8_t curve[] = {25,25,30,40,50,60,75,90,100};
    memset(c, 0, sizeof *c);
    memcpy(c->curve, curve, POINTS);
    c->minimum = ABS_MIN;
    c->hysteresis = 2;
    c->offline = c->requested = c->applied = 100;
}

void fault(Control *c, Reason why) {
    c->state = FAILSAFE;
    c->reason = why;
    c->manual = 0;
    c->heartbeat = c->sample = false;
    c->requested = c->applied = 100;
}

void beat(Control *c, bool running, uint32_t now) {
    if (!c->heartbeat || c->running != running) {
        c->sample = false;
        c->manual = 0;
    }
    c->heartbeat = true;
    c->running = running;
    c->beat_at = now;
}

bool temperature(Control *c, unsigned value, unsigned age, uint32_t now) {
    if (value > 125 || age >= TIMEOUT || !c->heartbeat || !c->running) {
        fault(c, age >= TIMEOUT ? STALE : INPUT);
        return false;
    }
    if (value >= 70 || (c->hot && value > 65)) {
        c->hot = true;
        fault(c, CRITICAL);
        return true;
    }
    c->hot = false;
    if (!c->sample || value >= c->anchor || c->anchor - value >= c->hysteresis)
        c->anchor = (uint8_t)value;
    c->temp = (uint8_t)value;
    c->sample = true;
    c->sample_at = now - age;
    return true;
}

uint8_t interpolate(const Control *c, unsigned temp) {
    if (temp <= knots[0]) return c->curve[0];
    for (unsigned i = 1; i < POINTS; ++i) {
        if (temp <= knots[i]) {
            unsigned width = knots[i] - knots[i-1];
            unsigned rise = (temp-knots[i-1]) * (c->curve[i]-c->curve[i-1]);
            return (uint8_t)(c->curve[i-1] + (rise + width - 1) / width);
        }
    }
    return 100;
}

void tick(Control *c, uint32_t now) {
    if (!c->heartbeat) {
        if (c->state == STARTUP && now >= TIMEOUT) fault(c, LINK);
        return;
    }
    if (now - c->beat_at >= TIMEOUT) { fault(c, LINK); return; }
    if (c->hot && !c->running) { fault(c, CRITICAL); return; }
    if (c->running && !c->sample) {
        // Keep the new heartbeat so the next temperature can complete recovery.
        c->state = FAILSAFE;
        if (c->reason == NONE) c->reason = STALE;
        c->applied = c->requested = 100;
        c->step_at = now;
        return;
    }
    if (c->running && now - c->sample_at >= TIMEOUT) { fault(c, STALE); return; }
    if (c->manual && now - c->manual_at >= MANUAL_LEASE_MS) c->manual = 0;
    State next = !c->running ? OFFLINE : c->manual ? MANUAL : AUTOMATIC;
    if (c->state != next) c->step_at = now;
    c->state = next;
    c->reason = NONE;
    c->requested = next == OFFLINE ? c->offline : interpolate(c,c->anchor);
    if (next == MANUAL && c->manual > c->requested) c->requested = c->manual;
    if (c->requested < c->minimum) c->requested = c->minimum;
    if (c->applied <= c->requested) {
        c->applied = c->requested;
        c->step_at = now;
    } else if (now - c->step_at >= 200) {
        --c->applied;
        c->step_at = now;
    }
}

uint16_t gate_compare(unsigned fan) {
    if (fan >= 100) return 0;
    if (fan < ABS_MIN) fan = ABS_MIN;
    return (uint16_t)(((100-fan)*TOP + 50)/100);
}
