#pragma once
#include "control.h"
#define FAN_FW_VERSION "1.2.4"
enum { LINE = 96, RESPONSE = 144 };
typedef struct { char line[LINE]; uint8_t used; bool discard, overlap; } Receiver;
// On a hardware RX error discard the entire damaged line, including its suffix.
void rx_error(Receiver *r, Control *c);
bool receive(Receiver *r, Control *c, uint8_t byte, uint32_t now, bool tx_busy, char out[RESPONSE]);
uint8_t crc8(const char *s);
