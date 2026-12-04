#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "protocol.h"

static Control c;
static Receiver rx;
static char out[RESPONSE];
static void raw(const char *s, uint32_t now) {
    while (*s) receive(&rx,&c,(uint8_t)*s++,now,false,out);
}
static void send(const char *body,uint32_t now) {
    char wire[120];
    snprintf(wire,sizeof wire,"%s*%02X\n",body,(unsigned)crc8(body));
    raw(wire,now);
}
static void ok(const char *body,uint32_t now) {
    send(body,now);
    assert(!strncmp(out,"OK",2));
}
static void start(void) { init_control(&c); memset(&rx,0,sizeof rx); }
static void online(uint32_t now) {
    ok("1 HB ON",now);
    ok("1 TEMP 40 0",now);
    assert(c.state==AUTOMATIC);
}

// Register doubles exercise the same output sequencing used by the board.
static uint8_t DDRB, PORTB, TCCR1A;
static uint16_t OCR1A;
enum { PB1=1, PB5=5, WGM11=1, COM1A1=7 };
#define _BV(n) (1U << (n))
#include "pwm.h"
#include "led.h"

static void test_pwm_reentry(void) {
    PwmOutput p = {0};
    apply_pwm(&p,100,0);
    assert(DDRB==2 && TCCR1A==2);
    apply_pwm(&p,25,UINT32_MAX);
    assert(!DDRB && OCR1A==240 && TCCR1A==130);
    apply_pwm(&p,25,0);
    assert(!DDRB);
    apply_pwm(&p,75,1); // pending TOP changes while priming
    apply_pwm(&p,75,2);
    assert(!DDRB && OCR1A==80);
    apply_pwm(&p,75,3);
    assert(DDRB==2 && !p.priming);
    apply_pwm(&p,100,3);
    assert(DDRB==2 && TCCR1A==2 && !p.compare);
    apply_pwm(&p,99,4);
    assert(!DDRB && OCR1A==3);
    apply_pwm(&p,100,4); // immediate cancellation even before first latch
    assert(DDRB==2 && TCCR1A==2 && !p.priming);
}

static void test_manual_protection(void) {
    start();
    uint32_t base=UINT32_MAX-2000;
    online(base);
    ok("1 MAN 25",base);
    assert(c.state==MANUAL && c.requested==30);
    ok("1 TEMP 65 0",base+1000);
    assert(c.requested==90 && c.applied>=90);
    ok("1 TEMP 64 0",base+1500);
    assert(c.requested==90); // includes falling hysteresis
    ok("1 MAN 95",base+2000);
    ok("1 HB ON",base+4500);
    ok("1 TEMP 60 0",base+4500);
    tick(&c,base+6999);
    assert(c.state==MANUAL && c.requested==95);
    tick(&c,base+7000);
    assert(c.state==AUTOMATIC && !c.manual && c.requested==75);
}

static void test_overlap(void) {
    start();
    online(0);
    ok("1 CONFIG",1);
    char original[RESPONSE];
    strcpy(original,out);
    char wire[LINE];
    snprintf(wire,sizeof wire,"1 MIN 90*%02X\n",(unsigned)crc8("1 MIN 90"));
    for (unsigned i=0; wire[i]; ++i) {
        assert(!receive(&rx,&c,(uint8_t)wire[i],2,i==0,out));
        assert(!strcmp(out,original));
    }
    assert(c.state==FAILSAFE && c.reason==UART && c.minimum==25);
    ok("1 CONFIG",3);
    assert(strstr(out,"min=25 "));
    // Multiple frames may arrive during the same long response.
    for (int j=0;j<2;++j)
        for (unsigned i=0;wire[i];++i)
            assert(!receive(&rx,&c,(uint8_t)wire[i],4,true,out));
    assert(!strcmp(out,original) && c.minimum==25);
}

static void test_bench_isolation(void) {
    start();
    online(0);
    ok("1 MAN 50",0);
    c.applied=50;
    send("1 HANG",1);
#ifdef BENCH_HANG_AT_50
    assert(c.hang_armed && !strcmp(out,"OK\n"));
    ok("1 ID",2);
    assert(strstr(out,"P100-FAN-WDT-BENCH "));
#else
    assert(c.state==FAILSAFE && !strcmp(out,"ERR FRAME\n"));
    ok("1 ID",2);
    assert(!strcmp(out,"OK P100-FAN fw=" FAN_FW_VERSION " protocol=1\n"));
#endif
}

static void test_disabled_led(void) {
    DDRB = _BV(PB1);
    PORTB = 0xff; // Include a high PB5 latch inherited from prior code.
    disable_onboard_led();
    assert(DDRB == (_BV(PB1) | _BV(PB5)) && PORTB == 0xdf);
}

int main(void) {
    test_pwm_reentry();
    test_disabled_led();
    test_manual_protection();
    test_overlap();
    test_bench_isolation();
    start();
    assert(c.state==STARTUP && c.applied==100);
    tick(&c,4999); assert(c.state==STARTUP);
    tick(&c,5000); assert(c.state==FAILSAFE && c.reason==LINK);
    assert(interpolate(&c,24)==25 && interpolate(&c,37)==27 && interpolate(&c,43)==36);
    assert(interpolate(&c,70)==100 && interpolate(&c,99)==100);
    assert(gate_compare(0)==240 && gate_compare(25)==240 && gate_compare(50)==160);
    assert(gate_compare(75)==80 && gate_compare(100)==0 && gate_compare(101)==0);
    online(5001);
    tick(&c,5200); assert(c.applied==100);
    tick(&c,5201); assert(c.applied==99);
    for (unsigned i=1;i<=70;i++) {
        uint32_t now=5201+i*200;
        ok("1 HB ON",now); ok("1 TEMP 40 0",now);
    }
    assert(c.applied==30);
    ok("1 TEMP 55 0",20000); assert(c.applied==60);
    ok("1 TEMP 54 0",20001); assert(c.requested==60);
    ok("1 TEMP 53 0",20002); assert(c.requested==56 && c.applied==60);
    ok("1 MIN 65",20003); assert(c.applied==65);
    send("1 MAN 64",20004); assert(c.state==FAILSAFE && c.applied==100);
    online(20100); ok("1 MAN 75",20101); assert(c.state==MANUAL);
    tick(&c,25100); assert(c.reason==LINK && !c.manual);
    online(25101); ok("1 MAN 80",25102);
    ok("1 HB ON",29100); tick(&c,30101); assert(c.reason==STALE && !c.manual);
    ok("1 HB OFF",30102); assert(c.state==OFFLINE && c.applied==100);
    ok("1 OFFLINE 80",30103); assert(c.requested==80);
    ok("1 HB ON",30104); assert(c.state==FAILSAFE && c.reason==STALE);
    ok("1 TEMP 66 4999",30105); tick(&c,30106); assert(c.reason==STALE);
    online(30200); ok("1 MAN 65",30201); ok("1 TEMP 70 0",30202);
    assert(c.reason==CRITICAL && c.applied==100);
    ok("1 HB OFF",30203); assert(c.reason==CRITICAL);
    ok("1 HB ON",30204); ok("1 TEMP 66 0",30205); assert(c.reason==CRITICAL);
    online(30206);
    send("1 TEMP 126 0",30207); assert(c.state==FAILSAFE);
    const char *bad[]={"1 MAN 101","1 TEMP -1 0","1 TEMP 40","1 TEMP 40 0 x",
        "2 ID","1 MIN 0","1 MIN 65536","1 HYST 11","1 OFFLINE 24","1 CURVE 25 25 30 40 38 60 75 90 100"};
    for (unsigned i=0;i<sizeof bad/sizeof bad[0];++i) {
        send(bad[i],30300); assert(!strncmp(out,"ERR",3) && c.applied==100);
    }
    ok("1 CURVE 26 26 30 40 50 60 75 90 100",30301);
    ok("1 CONFIG",30301); assert(strstr(out,"curve=26,26,30"));
    raw("1 HB OFF*FF\n",30302); assert(c.reason==INPUT);
    for (int i=0;i<100;++i) raw("x",30303);
    assert(c.reason==UART); send("1 HB OFF",30303); assert(c.state==FAILSAFE);
    online(30304); rx_error(&rx,&c); send("1 HB OFF",30305); assert(c.state==FAILSAFE);
    start(); online(UINT32_MAX-2000); tick(&c,2998); assert(c.state==AUTOMATIC);
    tick(&c,2999); assert(c.reason==LINK && c.applied==100);
    puts("Controller, frame parser, timer arithmetic and PWM assertions passed");
    return 0;
}
