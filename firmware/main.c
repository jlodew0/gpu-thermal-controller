#include <avr/io.h>
#include <avr/interrupt.h>
#include <avr/wdt.h>
#include <util/atomic.h>
#include "lgtx8p.h"
#include "protocol.h"
#include "pwm.h"
#include "led.h"

enum { TICK_COMPARE = 249, UART_DIVISOR = 16, UART_SAMPLES = 8 };
#define UART_TARGET 115200UL
#define XTAL_STARTUP_CYCLES (F_CPU / 100UL)
#define UART_CLOCKS (UART_SAMPLES * (UART_DIVISOR + 1UL))
_Static_assert(F_CPU == 16000000UL, "Requires the 16 MHz crystal");
_Static_assert(F_CPU == 2UL * 1 * TOP * 25000 && TOP <= UINT16_MAX, "Timer1 mode 10, /1");
_Static_assert(F_CPU == 64UL * (TICK_COMPARE+1) * 1000 && TICK_COMPARE <= UINT8_MAX, "Timer0 CTC, /64");
_Static_assert(XTAL_STARTUP_CYCLES * 100UL == F_CPU, "Crystal settling delay");
_Static_assert(UART_SAMPLES == 8, "UART configured with U2X");
_Static_assert(UART_DIVISOR == (F_CPU + UART_TARGET*UART_SAMPLES/2) /
               (UART_TARGET*UART_SAMPLES) - 1 && UART_DIVISOR <= 4095, "Rounded U2X divider");
_Static_assert(F_CPU*100UL >= UART_TARGET*UART_CLOCKS*97UL &&
               F_CPU*100UL <= UART_TARGET*UART_CLOCKS*103UL, "UART nominal baud error exceeds 3%");
#define CLOCK_ENABLE (_BV(OSCMEN)|_BV(WCLKS)|_BV(RCKEN)|_BV(RCMEN))
#define CLOCK_EXTERNAL (CLOCK_ENABLE|_BV(CLKSS))
#define CLOCK_MASK (_BV(CLKFS)|CLOCK_EXTERNAL)

#define CLOCK_RUNNING (CLOCK_EXTERNAL & ~_BV(RCMEN))
#define UNUSED_CLOCKS (_BV(PRADC)|_BV(PRSPI)|_BV(PRTIM2)|_BV(PRTWI))
_Static_assert((UNUSED_CLOCKS & (_BV(PRUSART0)|_BV(PRTIM0)|_BV(PRTIM1))) == 0,
               "Keep serial, timebase and PWM clocks running");


static volatile uint32_t milliseconds;
static Control controller;
static Receiver receiver;
static char reply[RESPONSE];
ISR(TIMER0_COMPA_vect) { ++milliseconds; }

static PwmOutput pwm;
static uint8_t loader_flags __attribute__((section(".noinit"), used));

// The installed loader passes MCUSR in r2 and clears MCUSR before app entry.
void save_reset_cause(void) __attribute__((naked,used,section(".init3")));
void save_reset_cause(void) {
    __asm__ volatile ("sts loader_flags, r2");
}

int main(void) {
    cli();
    PORTB &= ~_BV(PB1);
    TCCR1A=0;
    DDRB |= _BV(PB1);
    disable_onboard_led();
    // Databook 1.0.5 pp. 40-41: keep the current source while starting XTAL.
    CLKPR=_BV(CLKPCE);
    CLKPR=1;                       // At most 16 MHz until the switch completes.
    uint8_t enabled=PMCR | CLOCK_ENABLE;
    PMCR=_BV(PMCE);
    PMCR=enabled;
    MCUSR=0;
    wdt_enable(4);                 // Independent LFRC protects the clock switch.
    __builtin_avr_delay_cycles(XTAL_STARTUP_CYCLES); // Allow the external oscillator to settle.
    PMCR=_BV(PMCE);
    PMCR=CLOCK_EXTERNAL;
    __asm__ volatile ("nop\n\tnop");
    CLKPR=_BV(CLKPCE);
    CLKPR=0;
    if ((PMCR & CLOCK_MASK) != CLOCK_EXTERNAL || (CLKPR & 15)) {
        for (;;) {}                // Gate stays low until watchdog reset.
    }
    TCKCSR=0;
    // External source/divider checked above. No E2PCTL or boosted timers in this image.
    PMCR=_BV(PMCE);
    PMCR=CLOCK_RUNNING;
    // LQFP32 MiniEVB. Release unused header GPIO before enabling weak pull-ups.
    // Leave PB1 low for full cooling; PB6/7 XTAL, PC6 RESET, PD0/1 UART,
    // PE0/2 SWD and PE6 AVREF have dedicated electrical roles.
    const uint8_t spare_b = 0x1d, spare_c = 0x3f, spare_d = 0xfc, spare_e = 0x3a;
    DDRB &= ~spare_b;
    DDRC &= ~spare_c;
    DDRD &= ~spare_d;
    DDRE &= ~spare_e;
    PORTB |= spare_b;
    PORTC |= spare_c;
    PORTD |= spare_d;
    PORTE |= spare_e;
    C0SR = _BV(C0D);
    C1SR = _BV(C1D);
    DIDR0 = UINT8_MAX;             // PC0..5, PE1 and PE3.
    DIDR1 = _BV(PE6D) | _BV(PD7D) | _BV(PD6D); // AVREF and unused digital inputs.
    ADCSRA &= ~_BV(ADEN);
    PRR=UNUSED_CLOCKS;
    PRR1=_BV(PRTC3);               // Keep WDT, flash interface and external interrupts ungated.
    TCCR1B=0;
    TCCR1C=0;
    TCCR1D=0;
    TCNT1=0;
    // Select ICR1 as TOP before writing it. Keep the timer stopped during setup.
    TCCR1A=_BV(WGM11);
    TCCR1B=_BV(WGM13);
    ICR1=TOP;
    OCR1A=0;
    TCCR1B=_BV(WGM13)|_BV(CS10);
    // 16 MHz / 64 / 250 = 1 kHz.
    TCCR0A=_BV(WGM01);
    OCR0A=TICK_COMPARE;
    TCNT0=0;
    TCCR0B=_BV(CS01)|_BV(CS00);
    TIMSK0=_BV(OCIE0A);
    UCSR0A=_BV(U2X0);
    UBRR0=UART_DIVISOR;
    UCSR0C=_BV(UCSZ01)|_BV(UCSZ00);
    UCSR0B=_BV(RXEN0)|_BV(TXEN0);
    init_control(&controller);
    sei();
    controller.reset_flags=loader_flags;
    char *tx=0;
    const uint8_t watchdog_mask=_BV(WDIE)|_BV(WDE)|_BV(WDP3)|_BV(WDP2)|_BV(WDP1)|_BV(WDP0);
    uint32_t fed=0;
    for (;;) {
        uint32_t now;
        ATOMIC_BLOCK(ATOMIC_RESTORESTATE) { now=milliseconds; }
        tick(&controller,now);
        uint8_t status=UCSR0A;
        if (tx && !*tx && (status & _BV(TXC0))) tx=0;
        if (status & _BV(RXC0)) {
            uint8_t byte=UDR0;
            if (status & (_BV(FE0)|_BV(DOR0)|_BV(UPE0))) rx_error(&receiver,&controller);
            else if (receive(&receiver,&controller,byte,now,tx!=0,reply)) tx=reply;
        }
        if (tx && *tx && (UCSR0A & _BV(UDRE0))) {
            UDR0=*tx++;
            UCSR0A=_BV(TXC0)|_BV(U2X0); // Clear TXC without changing the baud rate.
        }
        if (
            PRR!=UNUSED_CLOCKS || PRR1!=_BV(PRTC3) ||
            (PMCR & CLOCK_MASK)!=CLOCK_RUNNING || (CLKPR & 15) || (WDTCSR & watchdog_mask)!=(_BV(WDE)|_BV(WDP2)) || ICR1!=TOP ||
            TCCR1B!=(_BV(WGM13)|_BV(CS10))) {
            fault(&controller,INTERNAL);
            apply_pwm(&pwm,100,now);
            for (;;) {} // watchdog restarts; output already open
        }
        apply_pwm(&pwm,controller.applied,now);
#ifdef BENCH_HANG_AT_50
        if (controller.hang_armed && !tx && controller.state==MANUAL && controller.applied==50) for (;;) {}
#endif
        if (fed!=now) { wdt_reset(); fed=now; }
    }
}
