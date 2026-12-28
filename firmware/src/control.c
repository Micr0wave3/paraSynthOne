// MIDI in, clock sources, CV and gate in, and what goes out over MIDI.
#include "app.h"

Settings set;
static struct { uint8_t status, d, n; } par[2];
static uint32_t acc_clock;
static uint16_t quiet[2] = {0xffff, 0xffff};          // ticks since each input's last clock
static int8_t runs_on = SRC_INT;
#define LOST (TICK_HZ/2)

void settings_default(void) {
    memset(&set, 0, sizeof set);
    set.send_clock = set.cv_in = 1;
    set.tempo = 1200;
    set.cvin_full = 1587*8;                           // 4 V x 47/147 against 3.3 V, times 8
}

static bool alive(int src) { return quiet[src] < LOST; }
static bool allowed(int src) { return set.clock == CLK_AUTO || set.clock == (src == SRC_USB ? CLK_USB : CLK_DIN); }

int app_clock_source(void) {
    if (seq.playing) return runs_on;
    if (set.clock == CLK_USB) return SRC_USB;
    if (set.clock == CLK_DIN) return SRC_DIN;
    if (set.clock == CLK_INT) return SRC_INT;
    return alive(SRC_USB) ? SRC_USB : alive(SRC_DIN) ? SRC_DIN : SRC_INT;
}

static void begin(int src, bool cont) {
    runs_on = src;
    acc_clock = 100000;                               // the first step plays on the next tick
    if (cont) seq_continue(); else seq_start();
    if (src == SRC_INT && set.send_clock) midi_out(cont ? 0xfb : 0xfa, 0, 0);
}

void app_play(void) { begin(app_clock_source(), false); }

void app_stop(void) {
    if (seq.playing && runs_on == SRC_INT && set.send_clock) midi_out(0xfc, 0, 0);
    seq_stop();
}

static void message(int src, uint8_t st, uint8_t a, uint8_t b) {
    uint8_t ch = (st & 15)+1;
    if (set.channel && set.channel != ch) return;
    if ((st & 0xe0) == 0x80 && ui_key_held(fold(a-24, 0, TOP_NOTE))) return;             // our own key coming back from a computer
    switch (st & 0xf0) {
    case 0x90:
        if (b) { seq_live_on(fold(a-24, 0, TOP_NOTE), b >= 100); break; }
        // fall through
    case 0x80: seq_live_off(fold(a-24, 0, TOP_NOTE)); break;
    case 0xb0: if (a == 120 || a == 123) seq_live_clear(); break;
    }
    (void)src;
}

static void realtime(int src, uint8_t b) {
    if (b == 0xf8) quiet[src] = 0;
    if (!allowed(src)) return;
    if (b == 0xf8 && seq.playing && runs_on == src) seq_clock();
    if (b == 0xfa) begin(src, false);
    if (b == 0xfb) begin(src, true);
    if (b == 0xfc && seq.playing && runs_on == src) app_stop();
}

void midi_byte(int src, uint8_t b) {
    if (b >= 0xf8) { realtime(src, b); return; }
    if (b & 0x80) { par[src].status = b < 0xf0 ? b : 0; par[src].n = 0; return; }
    uint8_t st = par[src].status;
    if (!st) return;                                  // system exclusive and stray data
    if ((st & 0xe0) == 0xc0) return;                  // program change and pressure carry one byte; nothing here uses them
    if (!par[src].n) { par[src].d = b; par[src].n = 1; return; }
    par[src].n = 0;
    message(src, st, par[src].d, b);
}

// ---------------------------------------------------------------- CV and gate
int cv_to_qc(int r) {                                 // 4 V = 4 octaves
    int span = set.cvin_full-set.cvin_zero;
    return (r-set.cvin_zero)*19200/(span ? span : 1);
}

void app_cv(int reading, bool gate) {
    static uint8_t since;                             // ticks since the gate rose, up to the 2 ms the pitch gets to settle
    static uint8_t note, steady;
    static bool on;
    if (!set.cv_in) gate = false;
    if (!gate) {
        if (on) { seq_live_off(note); on = false; }
        since = 0;
        return;
    }
    int qc = cv_to_qc(reading);
    if (qc < 0) qc = 0;
    if (!on) {
        if (++since < TICK_HZ/500) return;
        note = fold((qc+200)/400, 0, TOP_NOTE);
        on = true;
        steady = 0;
        seq_live_on(note, false);
        return;
    }
    int off = qc-note*400;
    while (off > 2400 && qc > TOP_NOTE*400) { qc -= 4800; off = qc-note*400; }
    if (off > -240 && off < 240) { steady = 0; return; }          // past the half-way point, so a wobble can't flip it
    if (++steady < TICK_HZ/333) return;
    steady = 0;
    uint8_t old = note;
    note = fold((qc+200)/400, 0, TOP_NOTE);
    if (note == old) return;
    seq_live_on(note, false);                         // the pitch moved while the gate was on: slide there
    seq_live_off(old);
}

// ---------------------------------------------------------------- every tick
static void clock_out(void) { if (set.send_clock) midi_out(0xf8, 0, 0); }

static void notes_out(void) {                         // whatever the sequencer plays goes out too, unless the outputs belong to the keys: slides overlap, accents are loud
    static uint8_t sent = 255;
    static bool was;
    static uint8_t last;
    bool g = vout.gate && !seq.live_n && !set.keys_out;
    uint8_t n = voice_now(), ch = set.channel ? set.channel-1 : 0;
    if (g && (!was || n != last || sent == 255)) {
        uint8_t old = sent;
        midi_out(0x90 | ch, n+24, vout.acc ? 120 : 80);
        if (old != 255 && old != n+24) midi_out(0x80 | ch, old, 0);
        sent = n+24;
    }
    if (!g && sent != 255) { midi_out(0x80 | ch, sent, 0); sent = 255; }
    was = g;
    last = n;
}

void app_tick(void) {
    for (int s = 0; s < 2; s++) if (quiet[s] != 0xffff) quiet[s]++;
    if (seq.playing && runs_on != SRC_INT && quiet[runs_on] == LOST) app_stop();         // the clock went away
    acc_clock += set.tempo;                           // tempo/10 x 24/60 clocks a second = tempo/100000 a tick
    if (acc_clock >= 100000) {
        acc_clock -= 100000;
        if (acc_clock >= 100000) acc_clock = 0;
        if (app_clock_source() == SRC_INT) {
            clock_out();
            if (seq.playing) seq_clock();
        }
    }
    notes_out();
}
