#pragma once
#include <stdbool.h>
#include <stdint.h>

enum { ABS_MIN = 25, POINTS = 9, TOP = 320, TIMEOUT = 5000, MANUAL_LEASE_MS = 5000 };
typedef enum { STARTUP, OFFLINE, AUTOMATIC, MANUAL, FAILSAFE } State;
typedef enum { NONE, LINK, STALE, CRITICAL, INPUT, UART, HOST, INTERNAL } Reason;
typedef struct {
#ifdef BENCH_HANG_AT_50
    bool hang_armed;
#endif
    State state;
    Reason reason;
    bool heartbeat, running, sample, hot;
    uint32_t beat_at, sample_at, step_at, manual_at;
    uint8_t minimum, offline, hysteresis, curve[POINTS];
    uint8_t reset_flags, temp, anchor, manual, requested, applied;
} Control;
void init_control(Control *c);
void fault(Control *c, Reason why);
void beat(Control *c, bool running, uint32_t now);
bool temperature(Control *c, unsigned value, unsigned age, uint32_t now);
void tick(Control *c, uint32_t now);
uint8_t interpolate(const Control *c, unsigned temp);
uint16_t gate_compare(unsigned fan);
