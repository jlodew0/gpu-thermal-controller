#include "protocol.h"
#include <stdio.h>
#include <string.h>

uint8_t crc8(const char *s) {
    uint8_t crc = 0;
    while (*s) {
        crc ^= (uint8_t)*s++;
        for (int bit=0; bit<8; ++bit)
            crc = (uint8_t)((crc << 1) ^ ((crc & 128) ? 7 : 0));
    }
    return crc;
}

static int hex(char ch) {
    if (ch >= '0' && ch <= '9') return ch-'0';
    if (ch >= 'A' && ch <= 'F') return ch-'A'+10;
    return -1;
}

static bool numbers(char *s, unsigned *values, unsigned count) {
    for (unsigned i=0; i<count; ++i) {
        unsigned n=0;
        if (*s<'0' || *s>'9') return false;
        while (*s>='0' && *s<='9') {
            if (n>999) return false;
            n=n*10+(*s++-'0');
        }
        values[i]=n;
        if (i+1<count && *s++ != ' ') return false;
    }
    return !*s;
}

static bool command(char *s, Control *c, uint32_t now, char *out) {
    static const char *const states[]={"STARTUP","VM_OFFLINE_CONFIRMED","AUTOMATIC","MANUAL","FAILSAFE"};
    static const char *const reasons[]={"NONE","LINK","STALE","CRITICAL","INPUT","UART","HOST","INTERNAL"};
    char *star=strchr(s,'*');
    if (!star || strlen(star)!=3) return false;
    *star=0;
    int hi=hex(star[1]), lo=hex(star[2]);
    if (hi<0 || lo<0 || crc8(s)!=hi*16+lo || strncmp(s,"1 ",2)) return false;
    s+=2;
    unsigned v[POINTS];
    strcpy(out,"OK\n");
    if (!strcmp(s,"ID")) {
#ifdef BENCH_HANG_AT_50
        strcpy(out,"OK P100-FAN-WDT-BENCH fw=" FAN_FW_VERSION " protocol=1\n");
#else
        strcpy(out,"OK P100-FAN fw=" FAN_FW_VERSION " protocol=1\n");
#endif
    }
#ifdef BENCH_HANG_AT_50
    else if (!strcmp(s,"HANG") && c->state==MANUAL && c->applied==50 && c->manual==50)
        c->hang_armed=true;
#endif
    else if (!strcmp(s,"STATUS")) {
        snprintf(out,RESPONSE,"OK %s %s req=%u applied=%u uptime_ms=%lu temp=%d age_ms=%ld reset_flags=%u\n",
            states[c->state], reasons[c->reason], (unsigned)c->requested,(unsigned)c->applied,
            (unsigned long)now,c->sample?(int)c->temp:-1,c->sample?(long)(uint32_t)(now-c->sample_at):-1L, (unsigned)c->reset_flags);
    } else if (!strcmp(s,"CONFIG")) {
        int n=snprintf(out,RESPONSE,"OK min=%u offline=%u hyst=%u curve=", (unsigned)c->minimum,(unsigned)c->offline,(unsigned)c->hysteresis);
        for (unsigned i=0;i<POINTS;++i)
            n+=snprintf(out+n,RESPONSE-n,"%u%c",(unsigned)c->curve[i],i+1==POINTS?'\n':',');
    } else if (!strcmp(s,"HB ON") || !strcmp(s,"HB OFF")) beat(c,s[4]=='N',now);
    else if (!strcmp(s,"FAULT")) fault(c,HOST);
    else if (!strcmp(s,"AUTO")) c->manual=0;
    else if (!strncmp(s,"TEMP ",5) && numbers(s+5,v,2)) {
        if (!temperature(c,v[0],v[1],now)) { strcpy(out,"ERR TEMP\n"); return true; }
    } else if (!strncmp(s,"MAN ",4) && numbers(s+4,v,1) && v[0]>=c->minimum && v[0]<=100 && c->sample && c->running) {
        c->manual=(uint8_t)v[0];
        c->manual_at=now;
    }
    else if (!strncmp(s,"MIN ",4) && numbers(s+4,v,1) && v[0]>=ABS_MIN && v[0]<=100)
        c->minimum=(uint8_t)v[0];
    else if (!strncmp(s,"OFFLINE ",8) && numbers(s+8,v,1) && v[0]>=c->minimum && v[0]<=100)
        c->offline=(uint8_t)v[0];
    else if (!strncmp(s,"HYST ",5) && numbers(s+5,v,1) && v[0]<=10)
        c->hysteresis=(uint8_t)v[0];
    else if (!strncmp(s,"CURVE ",6) && numbers(s+6,v,POINTS)) {
        for (unsigned i=0;i<POINTS;++i)
            if (v[i]<25 || v[i]>100 || (i && v[i]<v[i-1])) return false;
        if (v[POINTS-1]!=100) return false;
        for (unsigned i=0;i<POINTS;++i) c->curve[i]=(uint8_t)v[i];
    } else return false;
    tick(c,now);
    return true;
}

void rx_error(Receiver *r, Control *c) {
    r->discard=true;
    r->used=0;
    fault(c,UART);
}

bool receive(Receiver *r, Control *c, uint8_t byte, uint32_t now, bool tx_busy, char *out) {
    // Drop the whole overlapping frame, even if TX finishes halfway through it.
    if (tx_busy || r->overlap) {
        fault(c,UART);
        r->used=0;
        r->overlap=byte!='\n';
        r->discard=false;
        return false;
    }
    if (byte=='\n') {
        tick(c,now);
        r->line[r->used]=0;
        if (r->discard || !command(r->line,c,now,out)) {
            if (!r->discard) fault(c,INPUT);
            strcpy(out,"ERR FRAME\n");
        }
        r->used=0;
        r->discard=false;
        return true;
    }
    if (!r->discard) {
        if (byte<32 || byte>126 || r->used>=LINE-1) rx_error(r,c);
        else r->line[r->used++]=(char)byte;
    }
    return false;
}
