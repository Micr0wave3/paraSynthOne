// The panel without a window system: what is where, what gets drawn, and what hands do to it. editor.cpp (Windows) and editor_mac.mm add
// a window and a way to draw pictures. Everything is in the window's units, from its upper left corner.
#pragma once
#include "controls.h"
#include "layout.h"

struct Area {
    int left, top, right, bottom;
    bool has(int x, int y) const { return x >= left && x < right && y >= top && y < bottom; }
    bool meets(const Area &a) const { return left < a.right && a.left < right && top < a.bottom && a.top < bottom; }
};

class Panel {
public:
    enum { PIC_KNOB = 0, PIC_DIAL = 6, PIC_KEY = 11, PIC_LENS = 15, PIC_SWITCH = 17, PICTURES = 18, DOTS_W = 512, DOTS_H = 128 };
    static const Piece &piece(int picture);              // where it is in parts.png
    static int fit(double w, double h);                  // the width of the largest panel in w x h, within the limits
    static int around(int w, int h);                     // the width of the smallest panel that fills w x h, within the limits
    static int height_of(int w);

    int width = 1205, height = 740;
    explicit Panel(Controls &c);
    void open();                                         // the window is there
    void close();                                        // lets go of everything; the window is still there
    void tick();                                         // about every 30 ms
    void draw(const Area &a);
    // hands
    void press(int x, int y, bool twice, bool shift);
    void latch(int x, int y);                            // the right button: holds a key down, or lets it go; links a knob to a MIDI controller
    void drag(int x, int y, bool shift);
    void drop();
    void roll(int x, int y, int delta, bool shift);      // 120 for one notch of the wheel, up is positive

protected:
    ~Panel() = default;
    virtual void redraw(const Area &a) = 0;
    virtual void capture(bool on) = 0;                   // the mouse stays ours outside the window
    virtual void picture(int which, float x, float y) = 0;                                         // centred there
    virtual void needle(float x0, float y0, float x1, float y1, float w) = 0;
    virtual void dots(const uint32_t *argb) = 0;         // the display has a new picture
    virtual void display(float x, float y, float w, float h) = 0;
    float px(float mm) const { return mm*width/PANEL_W; }

private:
    enum { KNOBS = 11, NOTHING = -1, SWITCH_HIT = 100, DIAL_HIT = 101, KEY_HIT = 200 };
    Controls &c;
    int asking = NOTHING; int64_t asked = 0; bool glow = false;                                     // the parameter that waits for a controller, since when, and its light
    // what was drawn last
    double drawn[PARAMS]; uint64_t lit = 0, pressed = 0; uint8_t bits[512] = {}; int turned = 0; uint32_t screen[DOTS_W*DOTS_H];
    // hands
    int hold = NOTHING, grabbed_turns = 0; double start = 0; int from_x = 0, from_y = 0; bool fine = false, moved = false;
    uint64_t latched = 0;
    uint32_t edits = 0; int pattern = 0, wheel = 0; int64_t idled = 0, clicked = 0;               // clicked: when the dial was, until it is let go

    Area box(float x, float y, float w, float h) const;
    Area knobBox(int i) const { return box(KNOB_AT[i].x-7.6f, KNOB_AT[i].y-7.6f, 15.2f, 15.2f); }
    Area dialBox() const { return box(DIAL_AT.x-9.1f, DIAL_AT.y-9.1f, 18.2f, 18.2f); }
    Area switchBox() const { return box(SWITCH_AT.x-4, SWITCH_AT.y-3, 8, 6); }
    Area keyBox(int i) const { return box(KEY_AT[i].x-.3f, KEY_AT[i].y-.3f, KEY_W+.6f, KEY_H+.9f); }
    Area lensBox(int i) const { return box(LENS_AT[i].x-6, LENS_AT[i].y-6, 12, 12); }
    Area screenBox() const { return box(SCREEN[0], SCREEN[1], SCREEN[2]-SCREEN[0], SCREEN[3]-SCREEN[1]); }
    int hit(int x, int y) const;
    void paint_dots();
    void setKey(int k, bool down);
    void set(int id, double v);
    void once(int id, double v) { c.begin(id); set(id, v); c.end(id); }
    void turn(int n);
    void ask(int id);
    Area area_of(int id) const { return id == WAVEFORM ? glowBox(SWITCH_AT) : knobBox(id); }
    Area glowBox(Spot p) const { return box(p.x-6, p.y-6, 12, 12); }
    void say(int id, const char *before, const char *after);                                        // the parameter's name on the display
};
