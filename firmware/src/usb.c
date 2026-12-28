// USB MIDI device, polled from the engine's tick. No interrupts and no library.
#include "app.h"
#include "mcu.h"
#include "hw.h"

enum { EP0_TX = 64, EP0_RX = 128, EP1_TX = 192, EP1_RX = 256 };           // places in the packet memory
#define CTR_RX 0x8000
#define CTR_TX 0x0080
#define KEEP 0x070f                                   // type, kind and address: written back unchanged
#define STALL 1
#define NAK 2
#define VALID 3

// 0x1209:0x0001 is pid.codes' shared number for private tests. A product on sale needs its own.
static const uint8_t device[] = {18, 1, 0x00, 2, 0, 0, 0, 64, 0x09, 0x12, 0x01, 0x00, 0x00, 1, 1, 2, 0, 1};
static const uint8_t config[] = {
    9, 2, 101, 0, 2, 1, 0, 0x80, 250,                                     // two interfaces, bus powered, 500 mA
    9, 4, 0, 0, 0, 1, 1, 0, 0,   9, 0x24, 1, 0, 1, 9, 0, 1, 1,            // audio control, which only points at the next one
    9, 4, 1, 0, 2, 1, 3, 0, 0,   7, 0x24, 1, 0, 1, 65, 0,                 // MIDI streaming
    6, 0x24, 2, 1, 1, 0,   6, 0x24, 2, 2, 2, 0,                           // jacks in: embedded 1, external 2
    9, 0x24, 3, 1, 3, 1, 2, 1, 0,   9, 0x24, 3, 2, 4, 1, 1, 1, 0,         // jacks out: embedded 3, external 4
    9, 5, 0x01, 2, 64, 0, 0, 0, 0,   5, 0x25, 1, 1, 1,                    // bulk out
    9, 5, 0x81, 2, 64, 0, 0, 0, 0,   5, 0x25, 1, 1, 3};                   // bulk in
_Static_assert(sizeof config == 101, "descriptor length");
static const char *const strings[] = {"paraSynth", "paraSynth One"};

static uint8_t reply[64], address, configured;
static const uint8_t *tx;
static uint16_t tx_left;
static bool tx_zero;
static uint32_t ring[64];                             // MIDI packets waiting to go out
static uint8_t head, tail;
static bool sending;

static void ep_tx(int n, int stat) { uint32_t v = USB_EPR(n); USB_EPR(n) = (v & KEEP) | CTR_RX | CTR_TX | ((v & 0x30) ^ (stat << 4)); }
static void ep_rx(int n, int stat) { uint32_t v = USB_EPR(n); USB_EPR(n) = (v & KEEP) | CTR_RX | CTR_TX | ((v & 0x3000) ^ (stat << 12)); }
static void ack(int n, int which) { USB_EPR(n) = (USB_EPR(n) & KEEP) | ((CTR_RX | CTR_TX) & ~which); }

static void put(int at, const uint8_t *p, int n) { for (int i = 0; i < n; i += 2) PMA(at+i) = p[i] | (i+1 < n ? p[i+1] << 8 : 0); }

static void send0(void) {                             // the next piece of a control reply
    int n = tx_left < 64 ? tx_left : 64;
    put(EP0_TX, tx, n);
    PMA(2) = n;
    tx += n;
    tx_left -= n;
    if (n < 64) tx_zero = false;
    ep_tx(0, VALID);
}

static void start_reply(const uint8_t *p, int n, int asked) {
    tx = p;
    tx_left = n < asked ? n : asked;
    tx_zero = n < asked && n % 64 == 0 && n;          // a full last packet needs an empty one after it
    send0();
}

static void bus_reset(void) {
    USB_BTABLE = 0;
    PMA(0) = EP0_TX; PMA(2) = 0; PMA(4) = EP0_RX; PMA(6) = 0x8400;        // receive buffers of 64 bytes
    PMA(8) = EP1_TX; PMA(10) = 0; PMA(12) = EP1_RX; PMA(14) = 0x8400;
    USB_EPR(0) = 0x0200;                              // control
    ep_rx(0, VALID); ep_tx(0, NAK);
    address = configured = 0;
    sending = tx_zero = false;
    tx_left = 0;
    head = tail = 0;
    USB_DADDR = 0x80;
}

static void open_midi(void) {
    uint32_t v = USB_EPR(1);
    USB_EPR(1) = 0x0001 | (v & 0x4040);               // bulk, address 1; both data toggles back to 0
    ep_rx(1, VALID); ep_tx(1, NAK);
    sending = false;
}

static void setup(void) {
    uint8_t s[8];
    for (int i = 0; i < 8; i += 2) { uint16_t v = PMA(EP0_RX+i); s[i] = v; s[i+1] = v >> 8; }
    int value = s[2] | s[3] << 8, len = s[6] | s[7] << 8;
    tx_left = 0; tx_zero = false;
    if ((s[0] & 0x60) == 0) switch (s[1]) {
    case 0:                                           // status
        reply[0] = reply[1] = 0; start_reply(reply, 2, len); return;
    case 1: case 3: start_reply(0, 0, 0); return;     // clear or set a feature: nothing here can halt
    case 5: address = value & 127; start_reply(0, 0, 0); return;
    case 6:
        if (s[3] == 1) { start_reply(device, sizeof device, len); return; }
        if (s[3] == 2) { start_reply(config, sizeof config, len); return; }
        if (s[3] == 3 && s[2] <= 2) {
            int n = 0;
            if (s[2]) for (const char *c = strings[s[2]-1]; *c; c++, n++) { reply[2+2*n] = *c; reply[3+2*n] = 0; }
            else { reply[2] = 9; reply[3] = 4; n = 1; }
            reply[0] = 2+2*n; reply[1] = 3;
            start_reply(reply, 2+2*n, len); return;
        }
        break;
    case 8: reply[0] = configured; start_reply(reply, 1, len); return;
    case 9:
        if (value > 1) break;
        configured = value;
        if (value) open_midi();
        start_reply(0, 0, 0); return;
    case 10: reply[0] = 0; start_reply(reply, 1, len); return;
    case 11: open_midi(); start_reply(0, 0, 0); return;
    }
    ep_tx(0, STALL);
}

void usb_init(void) {
    USB_CNTR = 1;                                     // out of power-down, still in reset
    for (volatile int i = 0; i < 100; i++) ;
    USB_CNTR = 0;
    USB_ISTR = 0;
    USB_BCDR = 0x8000;                                // connect
}

void usb_send(uint32_t packet) {
    if (!configured) return;
    uint8_t n = (head+1) & 63;
    if (n == tail) { tail = (tail+1) & 63; }          // nobody is reading: drop the oldest
    ring[head] = packet;
    head = n;
}

void usb_poll(void) {
    uint32_t is = USB_ISTR;
    if (is & 0x0400) { USB_ISTR = (uint16_t)~0x0400; bus_reset(); return; }
    if (is & 0x7b00) USB_ISTR = (uint16_t)~(is & 0x7b00);                 // suspend, wake-up and the rest need no action
    for (int guard = 0; guard < 4 && USB_ISTR & 0x8000; guard++) {
        int n = USB_ISTR & 15;
        uint32_t v = USB_EPR(n);
        if (v & CTR_TX) {                             // first: a new request can arrive in the same tick as the end of the last one
            ack(n, CTR_TX);
            if (n == 0) {
                if (address) { USB_DADDR = 0x80 | address; address = 0; }                 // only after the reply has gone out
                if (tx_left || tx_zero) send0();
            } else sending = false;
        }
        if (v & CTR_RX) {
            ack(n, CTR_RX);
            if (n == 0) {
                if (v & 0x0800) setup();
                ep_rx(0, VALID);
            } else {
                int len = PMA(14) & 0x3ff;
                for (int i = 0; i+3 < len; i += 4) {
                    uint16_t a = PMA(EP1_RX+i), b = PMA(EP1_RX+i+2);
                    static const uint8_t size[16] = {0, 0, 2, 3, 3, 1, 2, 3, 3, 3, 3, 3, 2, 2, 3, 1};
                    uint8_t d[3] = {a >> 8, b, b >> 8};
                    for (int k = 0; k < size[a & 15]; k++) midi_byte(SRC_USB, d[k]);
                }
                ep_rx(1, VALID);
            }
        }
    }
    if (configured && !sending && head != tail) {
        int n = 0;
        while (head != tail && n < 64) {
            uint32_t p = ring[tail];
            tail = (tail+1) & 63;
            PMA(EP1_TX+n) = p; PMA(EP1_TX+n+2) = p >> 16;
            n += 4;
        }
        PMA(10) = n;
        sending = true;
        ep_tx(1, VALID);
    }
}
