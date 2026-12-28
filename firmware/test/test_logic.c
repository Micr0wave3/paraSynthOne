// The parts that don't touch hardware, tested on the PC.
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include "app.h"

static int checks, fails;
#define CHECK(c) do { checks++; if (!(c)) { fails++; printf("FAILED %s:%d %s\n", __func__, __LINE__, #c); } } while (0)

static uint8_t rom[2*BANK];
const uint8_t *flash_mem = rom;
static int erases, power = -1;                        // power: writes left before the plug is pulled
void flash_erase(uint32_t at) { if (power && power > 0) power--; if (!power) return; CHECK(at % PAGE == 0); memset(rom+at, 0xff, PAGE); erases++; }
void flash_half(uint32_t at, uint16_t v) {
    if (power > 0) power--;
    if (!power) return;
    CHECK(rom[at] == 0xff && rom[at+1] == 0xff);
    rom[at] = v; rom[at+1] = v >> 8;
}
void lock(void) {}
void unlock(void) {}
static uint8_t out[4096][3];
static int out_n;
void midi_out(uint8_t a, uint8_t b, uint8_t c) { if (out_n < 4096) { out[out_n][0] = a; out[out_n][1] = b; out[out_n++][2] = c; } }

static uint32_t t_ms;
static int sense(void) { return tune.adc_lo+(vout.dac_a-512)*(tune.adc_hi-tune.adc_lo)/3072; }

static void fresh(void) {
    memset(rom, 0xff, sizeof rom);
    settings_default(); seq_init(); tune_default(&tune); store_load();
    for (int i = 0; i < 16; i++) seq.pat[0].s[i] = (Step){12, 0};
    for (int i = 0; i < TICK_HZ; i++) { app_tick(); voice_tick(sense(), 0); }
    set.send_clock = 0;
    out_n = 0;
}

typedef struct { int at, len, note; bool acc, slid; } Ev;                 // one gate, or one slide within it
static Ev ev[512];
static int ev_n;
static void run(int n) {                              // ticks; records gates and slides
    static bool was; static int note;
    for (int i = 0; i < n; i++) {
        app_tick(); voice_tick(sense(), 0);
        if (vout.gate && (!was || voice_now() != note)) ev[ev_n++ & 511] = (Ev){i, 0, note = voice_now(), vout.acc, vout.slide && was};
        if (vout.gate) ev[(ev_n-1) & 511].len++;
        was = vout.gate;
    }
}
#define STEP_TICKS (TICK_HZ/8)                         // a sixteenth at 120 bpm
static void set_step(int i, int note, int flags) { seq.pat[0].s[i] = (Step){note, flags}; }

static void sequencer(void) {
    fresh();
    set_step(0, 12, ON|ACC); set_step(1, 15, ON|SLIDE); set_step(2, 24, ON); set_step(4, 10, ON); set_step(5, 0, TIE); set_step(6, 0, TIE); set_step(8, 20, ON|SLIDE);
    app_play(); ev_n = 0;
    run(16*STEP_TICKS);
    CHECK(ev_n == 5);
    CHECK(ev[0].acc && !ev[1].acc && abs(ev[0].len-STEP_TICKS/2) < 12);
    CHECK(ev[1].note == 15 && !ev[1].slid && abs(ev[1].at-ev[0].at-STEP_TICKS) <= 1);
    CHECK(ev[2].note == 24 && ev[2].slid && abs(ev[2].at-ev[1].at-STEP_TICKS) < 12);      // no new envelope
    CHECK(ev[3].note == 10 && abs(ev[3].len-STEP_TICKS*5/2) < 12);                        // tied twice, then half a step
    CHECK(ev[4].note == 20 && abs(ev[4].len-STEP_TICKS) < 12);                            // slide into a rest: held to its end
    ev_n = 0; run(16*STEP_TICKS);
    CHECK(ev_n == 5 && ev[0].note == 12);                                                 // round again
    set_step(15, 30, ON|SLIDE); ev_n = 0; run(16*STEP_TICKS+8);
    CHECK(ev[ev_n-1].note == 12 && ev[ev_n-1].slid);                                      // slides across the end
    seq.oct = 2; seq.pat[0].len = 3; ev_n = 0; run(3*STEP_TICKS);
    CHECK(seq.step < 3);
    for (int i = 0; i < ev_n; i++) CHECK(ev[i].note <= TOP_NOTE);
    app_stop(); run(100);
    CHECK(!vout.gate && vout.rel);
}

static void timing(void) {                            // 16 steps at every tempo keep to the clock
    for (int bpm = 20; bpm <= 300; bpm += 56) {
        fresh(); set.tempo = bpm*10;
        for (int i = 0; i < 16; i++) set_step(i, 12, ON);
        app_play(); ev_n = 0;
        double step = TICK_HZ*60.0/bpm/4;
        run((int)(64*step));
        CHECK(abs(ev_n-64) <= 1);
        for (int i = 1; i < 60; i++) CHECK(fabs(ev[i].at-ev[0].at-i*step) <= 1.01);
    }
}

static void patterns(void) {
    fresh();
    for (int p = 0; p < 4; p++) { seq.pat[p].len = 2; seq.pat[p].s[0] = (Step){p, ON}; seq.pat[p].s[1] = (Step){p, 0}; }
    app_play(); run(STEP_TICKS/2); seq_select(3);
    CHECK(seq.cur == 0 && seq.queued == 3);
    ev_n = 0; run(4*STEP_TICKS);
    CHECK(seq.cur == 3 && ev[0].note == 3);
    uint8_t c[] = {1, 2, 2};
    seq_chain(c, 3); ev_n = 0; run(16*STEP_TICKS);
    int k = 0; while (ev[k].note == 3) k++;
    CHECK(ev[k].note == 1 && ev[k+1].note == 2 && ev[k+2].note == 2 && ev[k+3].note == 1);
    app_stop(); app_play();
    CHECK(seq.cur == 1);
    app_stop(); seq_select(0);
    CHECK(seq.cur == 0 && !seq.chain_n);
}

static void bytes(int src, const char *hex) { for (unsigned v; sscanf(hex, "%2x", &v) == 1; ) { midi_byte(src, v); hex += 2; while (*hex == ' ') hex++; } }

static void midi(void) {
    fresh(); ev_n = 0;
    bytes(SRC_DIN, "90 30 50"); run(400);
    CHECK(vout.gate && voice_now() == 24 && !vout.acc);
    bytes(SRC_DIN, "34 7f"); run(100);                 // running status; overlapping, loud
    CHECK(voice_now() == 28 && vout.slide && vout.acc && ev_n == 2 && ev[1].slid);
    bytes(SRC_DIN, "34 f8 00"); run(100);              // a clock in the middle of a message
    CHECK(voice_now() == 24 && vout.gate);
    bytes(SRC_DIN, "80 30 00"); run(100);
    CHECK(!vout.gate);
    bytes(SRC_DIN, "f0 90 30 50 f7 30 50"); run(100);  // nothing plays from system exclusive... but 90 ends it
    seq_live_clear(); run(100);
    bytes(SRC_USB, "f0 7e 7f 06 01 f7"); bytes(SRC_USB, "c0 05"); bytes(SRC_USB, "05"); run(50);
    CHECK(!vout.gate);
    set.channel = 3; bytes(SRC_USB, "90 30 50"); run(50); CHECK(!vout.gate);
    bytes(SRC_USB, "92 30 50"); run(50); CHECK(vout.gate);
    bytes(SRC_USB, "b2 7b 00"); run(50); CHECK(!vout.gate);
    for (int n = 0; n < 128; n++) { midi_byte(SRC_USB, 0x92); midi_byte(SRC_USB, n); midi_byte(SRC_USB, 60); CHECK(voice_now() <= TOP_NOTE && voice_now() % 12 == n % 12); }
    CHECK(seq.live_n <= 8);
    seq_live_clear();
    // a short note still gets its envelope, then stops
    set.channel = 0; run(100); ev_n = 0;
    bytes(SRC_USB, "90 30 50"); bytes(SRC_USB, "80 30 00"); run(200);
    CHECK(ev_n == 1 && !vout.gate && ev[0].len >= TICK_HZ*3/1000);
}

static void clocks(void) {
    fresh();
    for (int i = 0; i < 16; i++) set_step(i, i, ON);
    midi_byte(SRC_DIN, 0xfa); ev_n = 0;
    CHECK(seq.playing && app_clock_source() == SRC_DIN);
    for (int i = 0; i < 48; i++) { midi_byte(SRC_DIN, 0xf8); run(50); }                   // 48 clocks: 8 steps, faster than the tempo
    CHECK(ev_n == 8 && ev[7].note == 7);
    midi_byte(SRC_USB, 0xfc); CHECK(seq.playing);      // another input can't stop it
    midi_byte(SRC_DIN, 0xfc); CHECK(!seq.playing);
    midi_byte(SRC_DIN, 0xfb); midi_byte(SRC_DIN, 0xf8); CHECK(seq.playing);
    run(TICK_HZ); CHECK(!seq.playing && !vout.gate);   // the cable was pulled
    set.clock = CLK_INT; midi_byte(SRC_DIN, 0xfa); CHECK(!seq.playing);
    set.clock = CLK_USB; midi_byte(SRC_DIN, 0xfa); CHECK(!seq.playing);
    midi_byte(SRC_USB, 0xfa); CHECK(seq.playing); app_stop();
    set.clock = CLK_AUTO; set.send_clock = 1; run(TICK_HZ); out_n = 0;
    app_play(); run(TICK_HZ-100); app_stop(); run(50);
    int c = 0, on = 0, off = 0;
    for (int i = 0; i < out_n; i++) { c += out[i][0] == 0xf8; on += out[i][0] == 0x90; off += out[i][0] == 0x80; }
    CHECK(out[0][0] == 0xfa && abs(c-48) <= 1 && on == 8 && off == 8);
}

static void recording(void) {
    fresh();
    seq.rec = true;                                   // stopped: note by note
    seq_live_on(12, false); seq_live_off(12); seq_live_on(15, true); seq_live_on(19, false); seq_live_off(15); seq_live_off(19); seq_step_entry(TIE); seq_step_entry(0);
    Step *s = seq.pat[0].s;
    CHECK(s[0].flags == ON && s[0].note == 12 && s[1].flags == (ON|ACC|SLIDE) && s[2].note == 19 && s[2].flags == ON && s[3].flags == TIE && s[4].flags == 0);
    app_stop();
    fresh(); seq.rec = true; app_play(); s = seq.pat[0].s;
    run(3*STEP_TICKS+STEP_TICKS*3/4); ev_n = 0;       // just before step 5
    seq_live_on(20, false); run(STEP_TICKS/2); seq_live_off(20); run(STEP_TICKS);
    CHECK(s[4].flags == ON && s[4].note == 20 && s[3].flags == 0 && ev_n == 1);           // heard once, not twice
    run(STEP_TICKS*4/10); seq_live_on(22, false); run(3*STEP_TICKS); seq_live_off(22);
    int n = 0, tie = 0; for (int i = 0; i < 16; i++) { n += (s[i].flags & ON) != 0; tie += (s[i].flags & TIE) != 0; }
    CHECK(n == 2 && tie == 2);                         // held across two more steps
}

static void cv_gate(void) {
    fresh();
    for (int n = 0; n <= 120; n++) {                   // 0 to 10 V, with 1/3 semitone of error
        int r = n*set.cvin_full/48, err = (n%3-1)*set.cvin_full/48/3;
        for (int i = 0; i < 40; i++) app_cv(r+err, true);
        CHECK(voice_now() % 12 == n % 12 && (n > 48 || voice_now() == n));
        for (int i = 0; i < 40; i++) app_cv(r-err, true);
        CHECK(voice_now() % 12 == n % 12);
        app_cv(r, false); CHECK(!seq.live_n);
    }
    for (int i = 0; i < 40; i++) { app_cv(set.cvin_full/4, true); run(1); }
    for (int i = 0; i < 40; i++) { app_cv(set.cvin_full/2, true); run(1); }
    CHECK(voice_now() == 24 && vout.slide && seq.live_n == 1);
    app_cv(0, false); run(100); CHECK(!vout.gate);
    for (int n = 0; n <= 48; n++) CHECK(cv_code(n*400) == (n*1000+6)/12);
}

static void pitch(void) {
    CHECK(tune_ok(&tune));
    CHECK(tune_from_ticks(48000000/440*8, 8, 48000000)-4800*3.75 < 3);
    // an oscillator 1.5 semitones flat, 3% narrow, and bending at the top
    Tune t = {.adc_lo = 480, .adc_hi = 3400};
    #define TRUE(code) (-2600+(23191*.97)*(code)/4096.0-250*pow((code)/4096.0, 6))
    for (int i = 0; i < TUNE_N; i++) t.qc[i] = lrint(TRUE(i*256));
    CHECK(tune_ok(&t));
    double worst = 0;
    for (int n = 0; n <= 46; n++) { double e = fabs(TRUE(tune_code(&t, n*400))-n*400)/4; if (e > worst) worst = e; }
    printf("pitch after tuning: worst error %.1f cents\n", worst);
    CHECK(worst < 3);
    for (int c = 0; c < 4096; c += 7) CHECK(abs(tune_code(&t, tune_qc(&t, c))-c) <= 1);
    t.qc[4] = t.qc[3]; CHECK(!tune_ok(&t));
    // TUNE at its ends keeps every note in key and in range
    fresh();
    for (int k = -4800; k <= 4800; k += 400) for (int n = 0; n <= 48; n++) {
        voice_note(n, false, false); voice_tick(sense(), k);
        int q = tune_qc(&tune, vout.dac_a)-n*400-k; q = ((q % 4800)+4800+2400) % 4800-2400;
        CHECK(abs(q) <= 6);
    }
    // CV OUT follows a glide and lands exactly on the note
    fresh(); voice_note(0, false, false); for (int i = 0; i < 100; i++) voice_tick(sense(), 0);
    int from = sense();
    voice_note(12, false, true);
    voice_tick(from, 0); CHECK(vout.dac_b < 100);
    for (int i = 0; i < 100; i++) voice_tick((from+sense())/2, 0);
    CHECK(abs(vout.dac_b-500) < 5);
    for (int i = 0; i < 100; i++) voice_tick(sense()+2, 0);
    CHECK(vout.dac_b == 1000);
}

static void storage(void) {
    fresh(); erases = 0;
    while (store_pending()) store_poll(t_ms += 1, true);
    CHECK(erases == 8);
    seq.pat[7].s[3] = (Step){33, ON|ACC}; store_dirty(7); set.tempo = 1337; store_dirty(ID_SETTINGS);
    for (int i = 0; i < 500; i++) store_poll(++t_ms, false);
    CHECK(store_pending());                            // waits for a quiet second
    for (int i = 0; i < 1500; i++) store_poll(++t_ms, false);
    CHECK(!store_pending());
    seq_init(); settings_default(); store_load();
    CHECK(seq.pat[7].s[3].note == 33 && set.tempo == 1337);
    // thousands of saves; the plug is pulled at a random moment each time, and nothing already saved may be lost
    srand(1);
    int kept = 33;
    for (int round = 0; round < 3000; round++) {
        int v = rand() % 49;
        seq.pat[7].s[3].note = v; seq.pat[9].s[1].note = v; store_dirty(7);
        power = round % 3 ? -1 : 1+rand() % 400;
        for (int i = 0; i < 12; i++) store_poll(t_ms += 300, round % 5 != 1);
        bool cut = power == 0, saved = !store_pending();
        power = -1;
        seq_init(); store_load();
        int now = seq.pat[7].s[3].note;
        CHECK(now == v || (cut && now == kept) || (!saved && now == kept));
        kept = now;
        while (store_pending()) store_poll(t_ms += 300, true);
    }
    CHECK(erases > 100);
}

static uint32_t raw;
static void hold(int b) { raw |= 1u << b; for (int i = 0; i < 8; i++) ui_scan(raw, 0, ++t_ms); }
static void let(int b) { raw &= ~(1u << b); for (int i = 0; i < 8; i++) ui_scan(raw, 0, ++t_ms); }
static void tap(int b) { hold(b); let(b); }
static void turn(int d) { ui_scan(raw, d, ++t_ms); }

static void panel(void) {
    fresh(); raw = 0; Step *s = seq.pat[0].s;
    tap(4); CHECK(s[4].flags == ON); CHECK(ui_lights() & 1 << 4);
    tap(4); CHECK(s[4].flags == 0);
    ui_scan(1, 0, ++t_ms); ui_scan(0, 0, ++t_ms); for (int i = 0; i < 9; i++) ui_scan(0, 0, ++t_ms);
    CHECK(s[0].flags == 0);                            // contact bounce isn't a press
    hold(2); turn(5); tap(B_ACC); tap(B_SLIDE); tap(B_OCTUP); let(2);
    CHECK(s[2].note == 29 && s[2].flags == (ON|ACC|SLIDE));
    hold(2); tap(B_TIE); let(2); CHECK(s[2].flags & TIE && !(s[2].flags & ON));
    hold(2); tap(B_REST); let(2); CHECK(!(s[2].flags & (ON|TIE)));
    hold(B_ACC); tap(7); tap(8); let(B_ACC); CHECK(s[7].flags == ACC && s[8].flags == ACC && !seq.rec);
    hold(B_LENGTH); tap(11); let(B_LENGTH); CHECK(seq.pat[0].len == 12);
    hold(B_COPY); tap(B_OCTUP); tap(5); let(B_COPY); CHECK(!memcmp(&seq.pat[21], &seq.pat[0], sizeof(Pattern)) && seq.oct == 0);
    hold(B_PATTERN); tap(3); let(B_PATTERN); CHECK(seq.cur == 3 && !seq.chain_n);
    hold(B_PATTERN); tap(0); tap(3); tap(0); let(B_PATTERN); CHECK(seq.chain_n == 3 && seq.cur == 0);
    hold(B_PATTERN); tap(0); let(B_PATTERN); CHECK(!seq.chain_n);
    Pattern was = seq.pat[0]; s[5].flags = ON; was = seq.pat[0];
    hold(B_SHIFT); tap(B_COPY); CHECK(s[5].flags == 0); tap(B_COPY); CHECK(!memcmp(&was, &seq.pat[0], sizeof was)); let(B_SHIFT);
    tap(B_PLAY); CHECK(seq.playing); tap(B_PLAY); CHECK(!seq.playing);
    hold(B_SHIFT); tap(B_PLAY); let(B_SHIFT); CHECK(ui_request() == DO_TUNE && !seq.playing);
    turn(3); CHECK(set.tempo == 1230); hold(B_SHIFT); turn(-4); let(B_SHIFT); CHECK(set.tempo == 1226); turn(-1); CHECK(set.tempo == 1220);
    turn(-500); CHECK(set.tempo == 200); turn(900); CHECK(set.tempo == 3000);
    tap(B_ENC); turn(1); CHECK(set.clock == CLK_INT && set.tempo == 3000); tap(B_ENC); turn(4); CHECK(set.channel == 4);
    for (int i = 0; i < 6; i++) tap(B_ENC);
    tap(B_PLAY); CHECK(ui_request() == DO_CVCAL && !seq.playing);
    tap(B_REC); CHECK(seq.rec); tap(B_TIE); tap(B_REST); CHECK(seq.rec_pos == 2 && s[0].flags == TIE && s[1].flags == 0); tap(B_REC);
    srand(2);                                          // every key at random: nothing goes out of range
    uint8_t fb[512];
    for (int i = 0; i < 60000; i++) {
        raw ^= 1u << rand() % 29;
        for (int k = 0; k < 6; k++) ui_scan(raw, rand() % 9 ? 0 : rand() % 7-3, ++t_ms);
        run(4); ui_draw(fb); ui_lights(); ui_request();
        CHECK(seq.cur < PATTERNS && seq_pat()->len >= 1 && seq_pat()->len <= 16 && seq.step < 16 && voice_now() <= TOP_NOTE && seq.chain_n <= 16);
        for (int k = 0; k < 16; k++) CHECK(seq_pat()->s[k].note <= TOP_NOTE && (seq_pat()->s[k].flags & (ON|TIE)) != (ON|TIE));
    }
}

int main(void) {
    _Static_assert(sizeof(Pattern) == 36 && sizeof(Settings) == 34 && sizeof(Tune) <= 40, "record size");
    fresh();
    sequencer(); timing(); patterns(); midi(); clocks(); recording(); cv_gate(); pitch(); storage(); panel();
    printf("logic: %d checks, %d failed\n", checks, fails);
    return fails != 0;
}
