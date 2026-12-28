#include <stdio.h>
#include "app.h"

static uint64_t down, seen;                                   // debounced buttons, and the last raw reading
static uint32_t seen_at, now_ms;
static uint8_t sounding[13];                          // the note each held key started, plus one
static uint16_t away;                                 // held keys that play the synth at the outputs, not this one
static int8_t kb_oct;                                 // the keyboard: 0 = C2 to C3
static uint16_t held, edited;                         // steps held; whether that press changed something
static uint8_t chain[16], chain_n;
static bool used_mod;                                 // a held key has done something, so letting go does nothing more
static int8_t page = -1, bank;                        // settings page, pattern bank
static char msg[22];
static uint32_t msg_until;
static int request;
static Pattern undo;
static int8_t undo_at = -1;

enum { P_CLOCK, P_CHANNEL, P_KEYS, P_SEND, P_CV, P_FLIP, P_KNOB, P_TRIM, P_CVCAL, P_UPDATE, P_VERSION, PAGES };
#define KEY(b) (down >> (b) & 1)

void ui_message(const char *s) { snprintf(msg, sizeof msg, "%s", s); msg_until = now_ms+1500; }
int ui_request(void) { int r = request; request = DO_NOTHING; return r; }
bool ui_cv_test(void) { return page == P_TRIM; }

static void pattern_name(char *s, int p) { sprintf(s, "%c%d", 'A'+p/16, p%16+1); }
static void note_name(char *s, int n) {
    static const char names[] = "C C#D D#E F F#G G#A A#B ";
    int k = n%12*2;
    *s++ = names[k];
    if (names[k+1] != ' ') *s++ = names[k+1];
    sprintf(s, "%d", n/12+1);
}

static int clampi(int v, int lo, int hi) { return v < lo ? lo : v > hi ? hi : v; }

// ---------------------------------------------------------------- changing steps
static void edit(int i, int b) {
    Step *s = &seq_pat()->s[i];
    switch (b) {
    case B_ACC: s->flags ^= ACC; break;
    case B_SLIDE: s->flags ^= SLIDE; break;
    case B_TIE: s->flags = s->flags & TIE ? s->flags & ~TIE : (s->flags & ~ON) | TIE; break;
    case B_REST: s->flags &= ~(ON|TIE); break;
    case B_OCTDN: if (s->note >= 12) s->note -= 12; break;
    case B_OCTUP: if (s->note+12 <= TOP_NOTE) s->note += 12; break;
    }
    store_dirty(seq.cur);
}

static void copy_to(int p) {
    char a[8], b[8], t[32];
    undo = seq.pat[p]; undo_at = p;
    seq.pat[p] = *seq_pat();
    store_dirty(p);
    pattern_name(a, seq.cur); pattern_name(b, p);
    sprintf(t, "%s COPIED TO %s", a, b); ui_message(t);
}

static void clear(void) {                             // the same keys again bring it back
    int p = seq.cur;
    bool empty = true;
    for (int i = 0; i < 16; i++) empty &= !(seq.pat[p].s[i].flags & (ON|TIE));
    if (undo_at == p && empty) { seq.pat[p] = undo; undo_at = -1; ui_message("RESTORED"); }
    else {
        undo = seq.pat[p]; undo_at = p;
        for (int i = 0; i < 16; i++) seq.pat[p].s[i] = (Step){12, 0};
        ui_message("CLEARED");
    }
    store_dirty(p);
}

// ---------------------------------------------------------------- the keyboard
static int kb_low(void) { return 12+12*kb_oct; }

bool ui_key_held(uint8_t note) {
    for (int k = 0; k < 13; k++) if (sounding[k] == note+1) return true;
    return false;
}

static bool key_plays(uint8_t note, bool out) {
    for (int k = 0; k < 13; k++) if (sounding[k] == note+1 && (away >> k & 1) == out) return true;
    return false;
}

static void key_midi(int st, int n, int v) { midi_out(st | (set.channel ? set.channel-1 : 0), n+24, v); }

static void key_up(int k) {
    if (!sounding[k]) return;
    uint8_t n = sounding[k]-1;
    bool out = away >> k & 1;
    sounding[k] = 0;
    away &= ~(1 << k);
    if (key_plays(n, out)) return;                    // the other C still holds it
    if (out) other_off(n); else seq_live_off(n);
    if (out || !set.keys_out) key_midi(0x80, n, 0);
}

static void keys_up(void) { for (int k = 0; k < 13; k++) key_up(k); }

static void key_down(int k) {
    int n = kb_low()+k;
    if (KEY(B_PATTERN) || KEY(B_COPY) || KEY(B_LENGTH)) return;
    if (held) {                                       // give the held steps this note
        for (int i = 0; i < 16; i++) if (held >> i & 1) {
            Step *s = &seq_pat()->s[i];
            s->note = n;
            s->flags = (s->flags & ~TIE) | ON;
        }
        edited |= held;
        store_dirty(seq.cur);
        if (seq.playing || seq.rec) return;           // heard at once, unless that would disturb something
    }
    bool acc = KEY(B_ACC);
    if (acc || KEY(B_SLIDE)) used_mod = true;
    bool out = set.keys_out && !seq.rec && !held;     // recording and choosing a step's note are about the pattern: heard here
    if (key_plays(n, out) && (out || !set.keys_out)) key_midi(0x80, n, 0);
    sounding[k] = n+1;
    away |= out << k;
    if (out) other_on(n); else seq_live_on(n, acc);
    if (seq.rec && KEY(B_SLIDE) && seq.last_rec < 16) seq_pat()->s[seq.last_rec].flags |= SLIDE;
    if (out || !set.keys_out) key_midi(0x90, n, acc ? 120 : 80);
}

static void pressed(int b) {
    if (b >= B_C) { key_down(b-B_C); return; }
    if (b < 16) {
        if (KEY(B_PATTERN)) { if (chain_n < 16) chain[chain_n++] = bank*16+b; used_mod = true; }
        else if (KEY(B_COPY)) { copy_to(bank*16+b); used_mod = true; }
        else if (KEY(B_LENGTH)) { seq_pat()->len = b+1; store_dirty(seq.cur); used_mod = true; }
        else if (down >> B_ACC & 15) { for (int k = B_ACC; k <= B_REST; k++) if (KEY(k)) edit(b, k); used_mod = true; }
        else { page = -1; held |= 1 << b; edited &= ~(1 << b); }
        return;
    }
    if (held && ((b >= B_OCTDN && b <= B_REST))) {
        for (int i = 0; i < 16; i++) if (held >> i & 1) edit(i, b);
        edited |= held;
        return;
    }
    if (b >= B_ACC && b <= B_REST) { used_mod = false; return; }          // acts on release or with a step
    switch (b) {
    case B_PLAY:
        if (page == P_CVCAL) request = DO_CVCAL;
        else if (page == P_UPDATE) request = DO_UPDATE;
        else if (KEY(B_SHIFT)) request = DO_TUNE;
        else if (seq.playing) app_stop();
        else app_play();
        page = -1;
        break;
    case B_REC: seq.rec = !seq.rec; seq.rec_pos = 0; seq.last_rec = 255; break;
    case B_PATTERN: chain_n = 0; bank = seq.cur/16; used_mod = false; page = -1; break;
    case B_COPY:
        bank = seq.cur/16; used_mod = false; page = -1;
        if (KEY(B_SHIFT)) { clear(); used_mod = true; }
        break;
    case B_LENGTH: used_mod = false; page = -1; break;
    case B_OCTDN: case B_OCTUP: {
        int d = b == B_OCTUP ? 1 : -1;
        if (KEY(B_PATTERN) || KEY(B_COPY)) { bank = clampi(bank+d, 0, 3); break; }
        char t[22];
        if (KEY(B_SHIFT)) { seq.oct = clampi(seq.oct+d, -2, 2); sprintf(t, seq.oct ? "PATTERN %+d" : "PATTERN 0", seq.oct); }
        else { kb_oct = clampi(kb_oct+d, -1, 2); sprintf(t, "KEYS C%d-C%d", kb_oct+2, kb_oct+3); }
        ui_message(t);
        break; }
    case B_ENC:
        page = page+1 < PAGES ? page+1 : -1;
        break;
    }
}

static void released(int b) {
    if (b >= B_C) { key_up(b-B_C); return; }
    if (b < 16) {
        if (!(held >> b & 1)) return;
        held &= ~(1 << b);
        if (edited >> b & 1) return;
        Step *s = &seq_pat()->s[b];
        s->flags = s->flags & (ON|TIE) ? s->flags & ~(ON|TIE) : s->flags | ON;            // a tap switches the step on or off
        store_dirty(seq.cur);
        return;
    }
    if (b == B_PATTERN && chain_n) { seq_chain(chain, chain_n); chain_n = 0; set.cur = seq.playing ? set.cur : seq.cur; store_dirty(ID_SETTINGS); }
    if (seq.rec && !seq.playing && !used_mod && !held && (b == B_TIE || b == B_REST)) seq_step_entry(b == B_TIE ? TIE : 0);
}

static void turned(int d) {
    if (held) {
        for (int i = 0; i < 16; i++) if (held >> i & 1) {
            Step *s = &seq_pat()->s[i];
            s->note = clampi(s->note+d, 0, TOP_NOTE);
            if (!(edited >> i & 1)) s->flags = (s->flags & ~TIE) | ON;                    // choosing a note switches the step on
        }
        edited |= held;
        store_dirty(seq.cur);
        return;
    }
    switch (page) {
    case -1: set.tempo = clampi(KEY(B_SHIFT) ? set.tempo+d : (set.tempo+(d > 0 ? 0 : 9))/10*10+10*d, 200, 3000); break;
    case P_CLOCK: set.clock = clampi(set.clock+d, 0, 3); break;
    case P_CHANNEL: keys_up(); seq_live_clear(); set.channel = clampi(set.channel+d, 0, 16); break;
    case P_KEYS: keys_up(); set.keys_out = d > 0; break;
    case P_SEND: set.send_clock = d > 0; break;
    case P_CV: set.cv_in = d > 0; break;
    case P_FLIP: set.flip = d > 0; break;
    case P_KNOB: set.knob_rev = !set.knob_rev; break;
    case P_TRIM: set.cv_trim = clampi(set.cv_trim+d, -150, 95); break;
    default: return;
    }
    store_dirty(ID_SETTINGS);
}

void ui_scan(uint64_t raw, int turn, uint32_t ms) {
    now_ms = ms;
    if (set.cur != seq.cur) { set.cur = seq.cur; if (!seq.playing) store_dirty(ID_SETTINGS); }
    if (raw != seen) { seen = raw; seen_at = ms; }
    else if (raw != down && ms-seen_at >= 5) {        // steady for 5 ms
        uint64_t ch = raw ^ down;
        for (int b = BUTTONS-1; b >= 0; b--) if (ch >> b & 1) {
            down ^= 1ull << b;
            if (raw >> b & 1) pressed(b); else released(b);
        }
    }
    if (turn) turned(turn);
}

// ---------------------------------------------------------------- lights
uint64_t ui_lights(void) {
    uint64_t l = 0;
    const Pattern *p = seq_pat();
    bool blink = now_ms/125 & 1;
    int at = seq.playing ? seq.step : seq.rec ? seq.rec_pos : -1;
    if (KEY(B_PATTERN) || KEY(B_COPY)) {
        for (int i = 0; i < seq.chain_n && !chain_n; i++) if (seq.chain[i]/16 == bank) l |= 1 << seq.chain[i]%16;
        for (int i = 0; i < chain_n; i++) if (chain[i]/16 == bank) l |= 1 << chain[i]%16;
        if (seq.cur/16 == bank && blink) l ^= 1 << seq.cur%16;
        l |= KEY(B_PATTERN) ? 1 << B_PATTERN : 1 << B_COPY;
    } else if (KEY(B_LENGTH)) l |= ((1 << p->len)-1) | 1 << B_LENGTH;
    else {
        int k = KEY(B_ACC) ? ACC : KEY(B_SLIDE) ? SLIDE : KEY(B_TIE) ? TIE : ON;
        for (int i = 0; i < p->len; i++) if (p->s[i].flags & k) l |= 1 << i;
        if (at >= 0) l ^= 1 << at;                    // the playing step shows inverted
    }
    int show = held ? __builtin_ctz(held) : seq.playing ? seq.step : -1;
    if (show >= 0) {
        uint8_t f = p->s[show].flags;
        l |= (f & ACC ? 1 << B_ACC : 0) | (f & SLIDE ? 1 << B_SLIDE : 0) | (f & TIE ? 1 << B_TIE : 0) | (f & (ON|TIE) ? 0 : 1 << B_REST);
    }
    if (seq.playing) l |= 1 << B_PLAY;
    if (seq.rec) l |= 1 << B_REC;
    if (KEY(B_SHIFT)) l |= 1 << B_SHIFT;
    if (seq.oct ? seq.oct < 0 && blink : kb_oct < 0) l |= 1 << B_OCTDN;              // steady: the keyboard; blinking: the pattern
    if (seq.oct ? seq.oct > 0 && blink : kb_oct > 0) l |= 1 << B_OCTUP;
    if (held || vout.gate) {                          // the note sounding, or the held step's
        int n = held ? p->s[show].note : voice_now(), k = n-kb_low();
        l |= 1ull << (B_C+(k >= 0 && k <= 12 ? k : n%12));
    }
    return l | (uint64_t)away << B_C;                 // and the keys that play the other synth
}

// ---------------------------------------------------------------- display
static const uint8_t font[64][5] = {                  // 5 x 7, space to underscore, one byte per column, top row in bit 0
    {0,0,0,0,0},{0,0,0x5f,0,0},{0,7,0,7,0},{0x14,0x7f,0x14,0x7f,0x14},{0x24,0x2a,0x7f,0x2a,0x12},{0x23,0x13,8,0x64,0x62},{0x36,0x49,0x55,0x22,0x50},{0,5,3,0,0},
    {0,0x1c,0x22,0x41,0},{0,0x41,0x22,0x1c,0},{0x14,8,0x3e,8,0x14},{8,8,0x3e,8,8},{0,0x50,0x30,0,0},{8,8,8,8,8},{0,0x60,0x60,0,0},{0x20,0x10,8,4,2},
    {0x3e,0x51,0x49,0x45,0x3e},{0,0x42,0x7f,0x40,0},{0x42,0x61,0x51,0x49,0x46},{0x21,0x41,0x45,0x4b,0x31},{0x18,0x14,0x12,0x7f,0x10},{0x27,0x45,0x45,0x45,0x39},{0x3c,0x4a,0x49,0x49,0x30},{1,0x71,9,5,3},
    {0x36,0x49,0x49,0x49,0x36},{6,0x49,0x49,0x29,0x1e},{0,0x36,0x36,0,0},{0,0x56,0x36,0,0},{8,0x14,0x22,0x41,0},{0x14,0x14,0x14,0x14,0x14},{0,0x41,0x22,0x14,8},{2,1,0x51,9,6},
    {0x32,0x49,0x79,0x41,0x3e},{0x7e,0x11,0x11,0x11,0x7e},{0x7f,0x49,0x49,0x49,0x36},{0x3e,0x41,0x41,0x41,0x22},{0x7f,0x41,0x41,0x22,0x1c},{0x7f,0x49,0x49,0x49,0x41},{0x7f,9,9,9,1},{0x3e,0x41,0x49,0x49,0x7a},
    {0x7f,8,8,8,0x7f},{0,0x41,0x7f,0x41,0},{0x20,0x40,0x41,0x3f,1},{0x7f,8,0x14,0x22,0x41},{0x7f,0x40,0x40,0x40,0x40},{0x7f,2,0xc,2,0x7f},{0x7f,4,8,0x10,0x7f},{0x3e,0x41,0x41,0x41,0x3e},
    {0x7f,9,9,9,6},{0x3e,0x41,0x51,0x21,0x5e},{0x7f,9,0x19,0x29,0x46},{0x46,0x49,0x49,0x49,0x31},{1,1,0x7f,1,1},{0x3f,0x40,0x40,0x40,0x3f},{0x1f,0x20,0x40,0x20,0x1f},{0x3f,0x40,0x38,0x40,0x3f},
    {0x63,0x14,8,0x14,0x63},{7,8,0x70,8,7},{0x61,0x51,0x49,0x45,0x43},{0,0x7f,0x41,0x41,0},{2,4,8,0x10,0x20},{0,0x41,0x41,0x7f,0},{4,2,1,2,4},{0x40,0x40,0x40,0x40,0x40}};

void draw_text(uint8_t *fb, int x, int row, const char *s, bool big) {
    for (; *s; s++, x += big ? 12 : 6) {
        const uint8_t *g = font[((*s >= 'a' ? *s-32 : *s)-32) & 63];
        for (int i = 0; i < 5; i++) {
            if (!big) { if (x+i < 128) fb[row*128+x+i] |= g[i]; continue; }
            uint16_t v = 0;
            for (int b = 0; b < 7; b++) if (g[i] >> b & 1) v |= 3 << 2*b;
            for (int k = 0; k < 2; k++) if (x+2*i+k < 128) { fb[row*128+x+2*i+k] |= v; fb[row*128+128+x+2*i+k] |= v >> 8; }
        }
    }
}

static void lines(uint8_t *fb, const char *a, const char *b) {            // small line, then a big one
    draw_text(fb, 0, 0, a, false);
    draw_text(fb, 0, 2, b, strlen(b) <= 10);
}

void ui_draw(uint8_t *fb) {
    char t[24], n[8];
    memset(fb, 0, 512);
    if (msg_until) {
        if ((int32_t)(msg_until-now_ms) > 0) { draw_text(fb, 0, 1, msg, strlen(msg) <= 10); return; }
        msg_until = 0;
    }
    if (held) {
        const Step *s = &seq_pat()->s[__builtin_ctz(held)];
        sprintf(t, "STEP %d", __builtin_ctz(held)+1);
        note_name(n, s->note);
        lines(fb, t, s->flags & TIE ? "TIE" : s->flags & ON ? n : "REST");
        if (s->flags & ACC) draw_text(fb, 80, 0, "ACCENT", false);
        if (s->flags & SLIDE) draw_text(fb, 80, 1, "SLIDE", false);
        return;
    }
    if (KEY(B_PATTERN) || KEY(B_COPY)) {
        sprintf(t, "BANK %c", 'A'+bank);
        lines(fb, KEY(B_COPY) ? "COPY THIS PATTERN TO" : "PATTERN OR CHAIN", t);
        return;
    }
    if (KEY(B_LENGTH)) { sprintf(t, "%d STEPS", seq_pat()->len); lines(fb, "LENGTH", t); return; }
    static const char *const clocks[] = {"AUTO", "INTERNAL", "USB", "MIDI IN"};
    switch (page) {
    case P_CLOCK: lines(fb, "CLOCK FROM", clocks[set.clock]); return;
    case P_CHANNEL: sprintf(t, set.channel ? "%d" : "ALL", set.channel); lines(fb, "MIDI CHANNEL", t); return;
    case P_KEYS: lines(fb, "KEYS PLAY", set.keys_out ? "OUTPUTS" : "THIS SYNTH"); return;
    case P_SEND: lines(fb, "SEND CLOCK", set.send_clock ? "ON" : "OFF"); return;
    case P_CV: lines(fb, "CV AND GATE IN", set.cv_in ? "ON" : "OFF"); return;
    case P_FLIP: lines(fb, "DISPLAY", set.flip ? "FLIPPED" : "NORMAL"); return;
    case P_KNOB: lines(fb, "TEMPO KNOB", set.knob_rev ? "REVERSED" : "NORMAL"); return;
    case P_TRIM: sprintf(t, "%+d", set.cv_trim); lines(fb, "SET CV OUT TO 4.000 V", t); return;
    case P_CVCAL: lines(fb, "CV OUT TO CV IN: PLAY", "CV IN CAL"); return;
    case P_UPDATE: lines(fb, "PLAY TO START", "UPDATE"); return;
    case P_VERSION: lines(fb, "PARASYNTH ONE", "V" VERSION); return;
    }
    static const char *const src[] = {"USB CLOCK", "MIDI CLOCK", "INTERNAL"};
    pattern_name(n, seq.cur);
    draw_text(fb, 0, 0, n, true);
    if (app_clock_source() == SRC_INT) sprintf(t, "%d.%d", set.tempo/10, set.tempo%10); else strcpy(t, "EXT");
    draw_text(fb, 128-12*(int)strlen(t), 0, t, true);
    draw_text(fb, 0, 3, src[app_clock_source()], false);
    if (seq.queued >= 0) { pattern_name(n, seq.queued); sprintf(t, "NEXT %s", n); draw_text(fb, 66, 3, t, false); }
    else if (seq.chain_n) { sprintf(t, "CHAIN %d/%d", seq.chain_i+1, seq.chain_n); draw_text(fb, 66, 3, t, false); }
    else if (seq.rec && seq.playing) draw_text(fb, 66, 3, "REC", false);
    else if (seq.rec) { sprintf(t, "REC AT %d", (seq.rec_pos < seq_pat()->len ? seq.rec_pos : 0)+1); draw_text(fb, 66, 3, t, false); }
    else if (set.keys_out) draw_text(fb, 66, 3, "KEYS OUT", false);
}
