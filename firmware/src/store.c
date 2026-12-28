// Patterns, settings and tuning live in RAM. Each change is appended to a log in flash, so playing never waits for an erase.
#include "app.h"

typedef struct { uint16_t id; uint8_t data[40]; uint16_t crc; } Rec;        // 44 bytes
#define HEAD 8                                        // bank header: sequence number and its complement, written last
#define SLOTS ((BANK-HEAD)/(int)sizeof(Rec))
#define NEARLY_FULL (SLOTS*3/4)
static uint32_t dirty[3], due;
static bool touched;
static uint32_t gen;
static int bank, used, moving = -1;                   // moving: next piece of the move to the other bank

typedef struct { void *p; int n; } Place;
static Place where(int id) {
    if (id == ID_SETTINGS) return (Place){&set, sizeof set};
    if (id == ID_TUNE) return (Place){&tune, sizeof tune};
    return (Place){&seq.pat[id], sizeof(Pattern)};
}

static uint16_t crc(const uint8_t *p, int n) {
    uint16_t c = 0xffff;
    while (n--) { c ^= *p++ << 8; for (int i = 0; i < 8; i++) c = c & 0x8000 ? c << 1 ^ 0x1021 : c << 1; }
    return c;
}

static void put(int b, int slot, int id) {
    union { Rec r; uint16_t h[sizeof(Rec)/2]; } u;
    memset(&u, 0, sizeof u);
    u.r.id = id;
    lock();
    memcpy(u.r.data, where(id).p, where(id).n);
    unlock();
    u.r.crc = crc((uint8_t *)&u, sizeof(Rec)-2);
    for (unsigned i = 0; i < sizeof(Rec)/2; i++) flash_half(b*BANK+HEAD+slot*sizeof(Rec)+2*i, u.h[i]);
}

static uint32_t word(uint32_t at) { uint32_t v; memcpy(&v, flash_mem+at, 4); return v; }

void store_load(void) {
    bank = -1;
    memset(dirty, 0, sizeof dirty);
    touched = false;
    moving = -1;
    for (int b = 0; b < 2; b++) {
        uint32_t g = word(b*BANK);
        if (g == ~word(b*BANK+4) && (bank < 0 || g > gen)) { bank = b; gen = g; }
    }
    if (bank < 0) { bank = 1; gen = 0; used = SLOTS; moving = 0; return; }                // blank: the first poll sets up bank 0
    for (used = 0; used < SLOTS; used++) {
        Rec r;
        memcpy(&r, flash_mem+bank*BANK+HEAD+used*sizeof(Rec), sizeof r);
        const uint8_t *q = (uint8_t *)&r;
        bool blank = true;
        for (unsigned i = 0; i < sizeof r; i++) blank &= q[i] == 0xff;
        if (blank) break;
        if (r.id < IDS && r.crc == crc(q, sizeof r-2)) memcpy(where(r.id).p, r.data, where(r.id).n);      // half-written ones are skipped
    }
    for (int i = 0; i < PATTERNS; i++) if (seq.pat[i].len < 1 || seq.pat[i].len > 16) seq.pat[i].len = 16;
}

void store_dirty(int id) { dirty[id >> 5] |= 1u << (id & 31); touched = true; }
bool store_pending(void) { return moving >= 0 || dirty[0] | dirty[1] | dirty[2]; }

// One small piece of work a call. idle: nothing is sounding, so a page erase (which stops the processor for up to 40 ms) can't be heard.
void store_poll(uint32_t ms, bool idle) {
    if (touched) { touched = false; due = ms+1000; }
    if (moving >= 0) {
        int to = 1-bank, pages = BANK/PAGE;
        if (moving < pages) { if (!idle) return; flash_erase(to*BANK+moving*PAGE); }
        else if (moving < pages+IDS) {
            int id = moving-pages;
            dirty[id >> 5] &= ~(1u << (id & 31));
            put(to, id, id);
        } else {
            uint32_t g = gen+1, n = ~g;
            flash_half(to*BANK+4, n); flash_half(to*BANK+6, n >> 16);
            flash_half(to*BANK, g); flash_half(to*BANK+2, g >> 16);
            bank = to; gen = g; used = IDS; moving = -1;
            return;
        }
        moving++;
        return;
    }
    if (used >= NEARLY_FULL && idle) { moving = 0; return; }
    if ((int32_t)(ms-due) < 0 || used >= SLOTS) return;
    for (int id = 0; id < IDS; id++) {
        if (!(dirty[id >> 5] >> (id & 31) & 1)) continue;
        dirty[id >> 5] &= ~(1u << (id & 31));
        put(bank, used++, id);
        return;
    }
}
