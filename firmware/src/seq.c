#include "app.h"

Seq seq;

uint8_t fold(int n, int lo, int hi) {                 // out of range: same note in the nearest octave that fits
    while (n < lo) n += 12;
    while (n > hi) n -= 12;
    return n;
}

void seq_init(void) {
    memset(&seq, 0, sizeof seq);
    for (int p = 0; p < PATTERNS; p++) {
        seq.pat[p].len = 16;
        for (int i = 0; i < 16; i++) seq.pat[p].s[i].note = 12;
    }
    // something to hear the first time it is switched on
    static const uint8_t demo[16][2] = {{12, ON|ACC}, {12, ON}, {24, ON|SLIDE}, {12, ON}, {0, 0}, {15, ON|ACC|SLIDE}, {12, ON}, {12, ON},
                                        {10, ON}, {22, ON|ACC}, {12, 0}, {12, ON|SLIDE}, {19, ON}, {12, TIE}, {12, ON|ACC}, {13, ON}};
    for (int i = 0; i < 16; i++) seq.pat[0].s[i] = (Step){demo[i][0] ? demo[i][0] : 12, demo[i][1]};
    seq.queued = -1;
    seq.step = -1;
    seq.held_at = seq.skip = -1;
}

static void changed(void) { store_dirty(seq.cur); }

static uint8_t next_pattern(void) {
    if (seq.queued >= 0) return seq.queued;
    return seq.chain_n ? seq.chain[(seq.chain_i+1) % seq.chain_n] : seq.cur;
}

static Step peek(void) {                              // the step after this one, across pattern changes
    const Pattern *p = seq_pat();
    return seq.step+1 < p->len ? p->s[seq.step+1] : seq.pat[next_pattern()].s[0];
}

static void gate_off(void) {
    if (seq.gate && !seq.live_n) voice_off();
    seq.gate = false;
}

static void rewind(void) {
    if (seq.chain_n) { seq.chain_i = 0; seq.cur = seq.chain[0]; }
    seq.step = -1;
    seq.clk = 0;
    seq.held_at = seq.skip = -1;
}

void seq_start(void) {
    gate_off();
    rewind();
    seq.playing = true;
}

void seq_continue(void) { seq.playing = true; }

void seq_stop(void) {
    seq.playing = false;
    gate_off();
    if (seq.queued >= 0) { seq.cur = seq.queued; seq.queued = -1; }
    seq.step = -1;
    seq.clk = 0;
    seq.rec_pos = 0;
    seq.held_at = -1;
}

static void play_step(void) {
    bool slid = seq.gate && seq.step >= 0 && (seq_pat()->s[seq.step].flags & SLIDE);
    if (++seq.step >= seq_pat()->len) {
        seq.step = 0;
        uint8_t n = next_pattern();
        if (seq.queued < 0 && seq.chain_n) seq.chain_i = (seq.chain_i+1) % seq.chain_n;
        seq.queued = -1;
        seq.cur = n;
        seq.held_at = -1;                             // a key held over the end starts nothing new
    }
    Step s = seq_pat()->s[seq.step];
    if (s.flags & TIE) return;                        // the note before carries on, or silence does
    if (!(s.flags & ON)) { gate_off(); return; }
    if (seq.live_n || seq.skip == seq.step) { seq.gate = false; seq.skip = -1; return; }           // a held key has the voice, or it was just played by hand
    seq.skip = -1;
    voice_note(fold(s.note+12*seq.oct, 0, TOP_NOTE), s.flags & ACC, slid);
    seq.gate = true;
}

void seq_clock(void) {
    if (!seq.playing) return;
    if (seq.clk == 0) play_step();
    if (seq.clk == 3 && seq.step >= 0) {
        Step *s = &seq_pat()->s[seq.step];
        if (seq.rec && seq.live_n && seq.held_at >= 0 && seq.held_at != seq.step) {       // still holding the recorded key
            s->flags = TIE;
            changed();
        }
        if (!(s->flags & SLIDE && s->flags & (ON|TIE)) && !(peek().flags & TIE)) gate_off();
    }
    if (++seq.clk == 6) seq.clk = 0;
}

static void record(uint8_t note, bool acc, bool legato) {
    Pattern *p = seq_pat();
    int at;
    if (seq.playing) {
        at = seq.step < 0 ? 0 : seq.step;
        if (seq.clk > 3 || (seq.clk == 0 && seq.step >= 0)) at = seq.skip = (at+1) % p->len;         // nearest step; clk is already the next clock's
        seq.held_at = at;
    } else {
        at = seq.rec_pos < p->len ? seq.rec_pos : 0;
        seq.rec_pos = (at+1) % p->len;
    }
    if (legato && seq.last_rec != at && seq.last_rec < p->len) p->s[seq.last_rec].flags |= SLIDE;
    p->s[at] = (Step){fold(note-12*seq.oct, 0, TOP_NOTE), ON | (acc ? ACC : 0)};
    seq.last_rec = at;
    changed();
}

void seq_step_entry(uint8_t flags) {
    Pattern *p = seq_pat();
    uint8_t at = seq.rec_pos < p->len ? seq.rec_pos : 0;
    p->s[at].flags = flags;
    seq.rec_pos = (at+1) % p->len;
    changed();
}

void keys_add(uint8_t *k, uint8_t *n, uint8_t note) {
    keys_drop(k, n, note);
    if (*n == KEYS) memmove(k, k+1, --*n);
    k[(*n)++] = note;
}

int keys_drop(uint8_t *k, uint8_t *n, uint8_t note) {
    for (int i = 0; i < *n; i++) {
        if (k[i] != note) continue;
        bool top = i == *n-1;
        memmove(k+i, k+i+1, --*n-i);
        return top ? 2 : 1;
    }
    return 0;
}

void seq_live_on(uint8_t note, bool acc) {
    bool legato = seq.live_n > 0;
    keys_add(seq.live, &seq.live_n, note);
    voice_note(note, acc, legato);
    if (seq.rec) record(note, acc, legato);
}

void seq_live_off(uint8_t note) {
    int was = keys_drop(seq.live, &seq.live_n, note);
    if (!was) return;
    if (!seq.live_n) { voice_off(); seq.gate = false; seq.held_at = -1; }
    else if (was == 2) voice_note(seq.live[seq.live_n-1], vout.acc, true);                // back to the key still held
}

void seq_live_clear(void) {
    if (seq.live_n) voice_off();
    seq.live_n = 0;
    seq.held_at = -1;
}

void seq_select(uint8_t p) {
    seq.chain_n = 0;
    if (seq.playing) seq.queued = p == seq.cur ? -1 : p;
    else { seq.cur = p; seq.rec_pos = 0; }
}

void seq_chain(const uint8_t *p, uint8_t n) {
    if (n < 2) { seq_select(p[0]); return; }
    memcpy(seq.chain, p, n);
    seq.chain_n = n;
    seq.chain_i = seq.playing ? n-1 : 0;              // playing: the chain begins when this pattern ends
    seq.queued = -1;
    if (!seq.playing) { seq.cur = p[0]; seq.rec_pos = 0; }
}
