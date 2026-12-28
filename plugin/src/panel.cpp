#include "panel.h"
#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>

static int64_t now_ms() { return std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::steady_clock::now().time_since_epoch()).count(); }
static bool sharp(int k) { return k >= KEY_C && 0x54a >> (k-KEY_C) & 1; }                // the black keys

const Piece &Panel::piece(int i) {
    static const Piece *const REST[] = {KEY_UP, KEY_DOWN, SHARP_UP, SHARP_DOWN, LENS_OFF, LENS_ON, SWITCH};
    return i < PIC_DIAL ? KNOB[i] : i < PIC_KEY ? DIAL[i-PIC_DIAL] : *REST[i-PIC_KEY];
}
int Panel::fit(double w, double h) { return std::clamp((int)std::min(w, h*PANEL_W/PANEL_H), 700, 2410); }
int Panel::around(int w, int h) { return std::clamp(std::max(w, (int)std::lround(h*PANEL_W/PANEL_H)), 700, 2410); }
int Panel::height_of(int w) { return (int)std::lround(w*PANEL_H/PANEL_W); }

Panel::Panel(Controls &controls) : c(controls) { std::fill(drawn, drawn+PARAMS, -1.); }

void Panel::open() { edits = c.synth.edits(); pattern = c.synth.pattern(); idled = now_ms(); paint_dots(); }

void Panel::close() {
    drop();
    if (asking >= 0) { c.synth.learn(-1); asking = NOTHING; }
    if (clicked) { clicked = 0; c.synth.key(KEY_ENCODER, false); }
    for (int k = 0; k < KEYS; k++) if (latched >> k & 1) setKey(k, false);
    latched = 0;
}

Area Panel::box(float x, float y, float w, float h) const { return {(int)floorf(px(x))-1, (int)floorf(px(y))-1, (int)ceilf(px(x+w))+1, (int)ceilf(px(y+h))+1}; }

// ---- drawing
void Panel::paint_dots() {                               // the display's 128 x 32 dots, each with a thin dark edge
    for (int y = 0; y < DOTS_H; y++) for (int x = 0; x < DOTS_W; x++) {
        bool on = bits[y/32*128+x/4] >> (y/4%8) & 1, edge = x%4 == 3 || y%4 == 3;
        screen[y*DOTS_W+x] = on ? edge ? 0xff6f8fb0 : 0xffdcefff : 0xff05070b;
    }
    dots(screen);
}

void Panel::draw(const Area &r) {
    for (int i = 0; i < KNOBS; i++) if (knobBox(i).meets(r)) {
        double a = -150+300*c.value(i); Spot p = KNOB_AT[i];
        picture(PIC_KNOB+(int)floor((a+360)/2+.5)%6, px(p.x), px(p.y));
        float s = (float)sin(a*3.14159265/180), k = (float)cos(a*3.14159265/180);
        needle(px(p.x+1.6f*s), px(p.y-1.6f*k), px(p.x+6.3f*s), px(p.y-6.3f*k), px(.9f));
        if (i == asking && glow) picture(PIC_LENS+1, px(p.x), px(p.y));
    }
    if (dialBox().meets(r)) picture(PIC_DIAL+((turned*3)%5+5)%5, px(DIAL_AT.x), px(DIAL_AT.y));
    if (switchBox().meets(r)) picture(PIC_SWITCH, px(SWITCH_AT.x+(c.value(WAVEFORM) >= .5 ? 1.3f : -1.3f)), px(SWITCH_AT.y));
    if (asking == WAVEFORM && glow && area_of(WAVEFORM).meets(r)) picture(PIC_LENS+1, px(SWITCH_AT.x), px(SWITCH_AT.y));
    for (int i = 0; i < KEYS; i++) {
        bool down = pressed >> i & 1;
        if (keyBox(i).meets(r)) picture(PIC_KEY+sharp(i)*2+down, px(KEY_AT[i].x+KEY_W/2), px(KEY_AT[i].y+KEY_H/2+(down ? .25f : 0)));
        if (lensBox(i).meets(r)) picture(PIC_LENS+(lit >> i & 1), px(LENS_AT[i].x), px(LENS_AT[i].y));
    }
    if (screenBox().meets(r)) {
        float w = SCREEN[2]-SCREEN[0]-1.6f, h = w/4, y = (SCREEN[1]+SCREEN[3]-h)/2;
        display(px(SCREEN[0]+.8f), px(y), px(w), px(h));
    }
}

void Panel::tick() {
    Synth &s = c.synth;
    int64_t now = now_ms();
    if (s.sleeping()) s.idle(std::min<int64_t>(now-idled, 200)/1000.);
    idled = now;
    if (clicked && now-clicked >= 60) { clicked = 0; s.key(KEY_ENCODER, false); }
    if (asking >= 0) {
        int64_t t = now-asked;
        if (s.learning() != asking) { redraw(area_of(asking)); asking = NOTHING; }                 // it has its controller
        else if (t > 30000) { s.learn(-1); say(asking, "", " UNCHANGED"); redraw(area_of(asking)); asking = NOTHING; }
        else {
            if (bool g = t/300%2 == 0; g != glow) { glow = g; redraw(area_of(asking)); }
            char w[24]; snprintf(w, sizeof w, "NOW CC %d", s.cc_of(asking));
            if (t/1200%2 && s.cc_of(asking) >= 0) s.show(w); else say(asking, "LEARN ", "");
        }
    }
    for (int i = 0; i < PARAMS; i++) if (double v = c.value(i); v != drawn[i]) { drawn[i] = v; if (i < KNOBS) redraw(knobBox(i)); else if (i == WAVEFORM) redraw(switchBox()); }
    uint64_t l = s.lights() & ((1ull << KEYS)-1);
    for (uint64_t d = l^lit; d; d &= d-1) redraw(lensBox(__builtin_ctzll(d)));
    lit = l;
    uint8_t b[512]; s.display(b);
    if (memcmp(b, bits, 512)) { memcpy(bits, b, 512); paint_dots(); redraw(screenBox()); }
    if (int p = s.pattern(); p != pattern) {             // chosen with the keys: the host's Pattern control follows
        pattern = p;
        if (p != (int)std::lround(c.value(PATTERN_NO)*63)) { c.begin(PATTERN_NO); c.edit(PATTERN_NO, p/63.); c.end(PATTERN_NO); }
    }
    if (uint32_t e = s.edits(); e != edits) { edits = e; c.dirty(); }
}

// ---- hands
int Panel::hit(int x, int y) const {
    for (int i = 0; i < KNOBS; i++) if (knobBox(i).has(x, y)) return i;
    if (dialBox().has(x, y)) return DIAL_HIT;
    if (box(SWITCH_AT.x-11, SWITCH_AT.y-4, 23, 8).has(x, y)) return SWITCH_HIT;
    for (int i = 0; i < KEYS; i++)                       // the light belongs to its key
        if (box(KEY_AT[i].x-1.5f, LENS_AT[i].y-2.8f, KEY_W+3, KEY_AT[i].y+KEY_H+1-LENS_AT[i].y+2.8f).has(x, y)) return KEY_HIT+i;
    return NOTHING;
}

void Panel::setKey(int k, bool down) {
    c.synth.key(k, down);
    pressed = down ? pressed | 1ull << k : pressed & ~(1ull << k);
    redraw(keyBox(k));
}

void Panel::say(int id, const char *before, const char *after) { char t[64]; snprintf(t, sizeof t, "%s%s%s", before, PARAM_NAMES[id], after); c.synth.show(t); }

void Panel::ask(int id) {                                // -1: not any more
    if (asking >= 0) redraw(area_of(asking));
    asking = id < 0 ? NOTHING : id; asked = now_ms(); glow = true;
    c.synth.learn(id);
    if (id >= 0) { say(id, "LEARN ", ""); redraw(area_of(id)); }
}

void Panel::set(int id, double v) {
    c.edit(id, v);
    char a[32], t[64]; param_text(id, c.value(id), a, sizeof a);
    if (id != TUNE && id != WAVEFORM) if (char *dot = strchr(a, '.')) *dot = 0;
    snprintf(t, sizeof t, "%s %s", PARAM_NAMES[id], a);
    c.synth.show(t);
}

void Panel::press(int x, int y, bool twice, bool shift) {
    if (asking >= 0) { if (c.synth.learning() == asking) say(asking, "", " UNCHANGED"); ask(-1); }
    if (int h = hit(x, y); twice && h >= 0 && h < KNOBS) { drop(); once(h, PARAM_DEFAULTS[h]); return; }
    drop();
    hold = hit(x, y); from_x = x; from_y = y; moved = false; fine = shift; grabbed_turns = 0;
    if (hold == NOTHING) return;
    capture(true);
    if (hold < KNOBS) { start = c.value(hold); c.begin(hold); }
    else if (hold == SWITCH_HIT) once(WAVEFORM, c.value(WAVEFORM) < .5);
    else if (hold >= KEY_HIT) {
        int k = hold-KEY_HIT;
        if (latched >> k & 1) { latched &= ~(1ull << k); setKey(k, false); hold = NOTHING; capture(false); } else setKey(k, true);
    }
}

void Panel::latch(int x, int y) {
    int h = hit(x, y);
    if (int id = h == SWITCH_HIT ? (int)WAVEFORM : h; id >= 0 && (id < KNOBS || h == SWITCH_HIT)) {   // a knob: once to learn, once more to unlink
        if (hold != NOTHING) return;
        if (asking != id || c.synth.learning() != id) { ask(id); return; }
        ask(-1); c.synth.forget(id); say(id, "", " NO CC");
        return;
    }
    if (h < KEY_HIT || h == hold) return;
    latched ^= 1ull << (h-KEY_HIT);
    setKey(h-KEY_HIT, latched >> (h-KEY_HIT) & 1);
}

void Panel::drag(int x, int y, bool shift) {
    if (hold == NOTHING) return;
    int up = from_y-y+(x-from_x);
    if (abs(up) > 3) moved = true;
    if (hold < KNOBS) {
        if (shift != fine) { fine = shift; from_x = x; from_y = y; start = c.value(hold); up = 0; }
        double v = std::clamp(start+up/(fine ? 1500. : 200.), 0., 1.);
        if (moved && v != c.value(hold)) set(hold, v);
    } else if (hold == DIAL_HIT) {
        int n = up/8;
        if (n != grabbed_turns) { turn(n-grabbed_turns); grabbed_turns = n; }
    }
}

void Panel::drop() {
    int h = hold; hold = NOTHING;
    if (h == NOTHING) return;
    capture(false);
    if (h < KNOBS) c.end(h);
    else if (h == DIAL_HIT && !moved) { c.synth.key(KEY_ENCODER, true); clicked = now_ms(); }
    else if (h >= KEY_HIT) setKey(h-KEY_HIT, false);
}

void Panel::turn(int n) { c.synth.turn(n); turned += n; redraw(dialBox()); }

void Panel::roll(int x, int y, int delta, bool shift) {
    int h = hold != NOTHING ? hold : hit(x, y);
    wheel += delta;
    int n = wheel/120;
    if (h >= 0 && h < KNOBS) { double d = wheel/120.*(shift ? .002 : .02); wheel = 0; if (hold == h) { start += d; set(h, c.value(h)+d); } else once(h, c.value(h)+d); return; }
    if (!n) return;
    wheel -= n*120;
    if (h == DIAL_HIT || (hold >= KEY_HIT && hold < KEY_HIT+16)) turn(n);                 // over a held step: as on the real one
    else if (h >= KEY_HIT && h < KEY_HIT+16) c.synth.nudge(h-KEY_HIT, n);
}
