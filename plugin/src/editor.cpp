// The panel: a child window drawn with GDI+ from the pictures in art/.
#include "plugin.h"
#include "layout.h"
#include "pluginterfaces/gui/iplugviewcontentscalesupport.h"
#include <windows.h>
#include <windowsx.h>
#include <objidl.h>
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <memory>
using std::max; using std::min;
#include <gdiplus.h>
namespace G = Gdiplus;

extern "C" IMAGE_DOS_HEADER __ImageBase;
#define MODULE ((HINSTANCE)&__ImageBase)

static G::Bitmap *picture(int id) {
    HRSRC r = FindResourceW(MODULE, MAKEINTRESOURCEW(id), (LPCWSTR)RT_RCDATA);
    if (!r) return nullptr;
    DWORD n = SizeofResource(MODULE, r);
    HGLOBAL m = GlobalAlloc(GMEM_MOVEABLE, n);
    memcpy(GlobalLock(m), LockResource(LoadResource(MODULE, r)), n); GlobalUnlock(m);
    IStream *s = nullptr;
    if (CreateStreamOnHGlobal(m, TRUE, &s) != S_OK) { GlobalFree(m); return nullptr; }
    std::unique_ptr<G::Bitmap> file(new G::Bitmap(s));
    int w = file->GetWidth(), h = file->GetHeight();     // unpacked once, not at every use
    auto *b = new G::Bitmap(w, h, PixelFormat32bppPARGB);
    { G::Graphics g(b); g.DrawImage(file.get(), 0, 0, w, h); }
    file.reset(); s->Release();
    return b;
}

class Editor final : public IPlugView, public IPlugViewContentScaleSupport {
    enum { KNOBS = 11, NOTHING = -1, SWITCH_HIT = 100, DIAL_HIT = 101, KEY_HIT = 200 };
    std::atomic<uint32> refs{1};
    Plugin *plugin;
    IPlugFrame *frame = nullptr;
    HWND window = nullptr;
    ULONG_PTR gdi = 0;
    int width = 1205, height = 740;
    std::unique_ptr<G::Bitmap> panel, parts, back, canvas, knob[6], dial[5], key[4], lens[2], slider, screen;
    // what was drawn last
    double drawn[PARAMS]; uint64_t lit = 0, pressed = 0; uint8_t bits[512] = {}; int turned = 0;
    // hands
    int hold = NOTHING, grabbed_turns = 0; double start = 0; POINT from{}; bool fine = false, moved = false;
    uint64_t latched = 0;
    uint32_t edits = 0; int pattern = 0; DWORD idled = 0; int wheel = 0;

    float px(float mm) const { return mm*width/PANEL_W; }
    RECT box(float x, float y, float w, float h) const { return {(LONG)floorf(px(x))-1, (LONG)floorf(px(y))-1, (LONG)ceilf(px(x+w))+1, (LONG)ceilf(px(y+h))+1}; }

public:
    explicit Editor(Plugin *p) : plugin(p) { opening(1); p->addRef(); std::fill(drawn, drawn+PARAMS, -1.); }
    ~Editor() { removed(); if (frame) frame->release(); plugin->release(); }

    tresult PLUGIN_API queryInterface(const TUID iid, void **obj) override {
        if (!memcmp(iid, FUnknown_iid, 16) || !memcmp(iid, IPlugView_iid, 16)) *obj = static_cast<IPlugView *>(this);
        else if (!memcmp(iid, IPlugViewContentScaleSupport_iid, 16)) *obj = static_cast<IPlugViewContentScaleSupport *>(this);
        else { *obj = nullptr; return kNoInterface; }
        addRef();
        return kResultOk;
    }
    uint32 PLUGIN_API addRef() override { return ++refs; }
    uint32 PLUGIN_API release() override { uint32 r = --refs; if (!r) delete this; return r; }
    tresult PLUGIN_API isPlatformTypeSupported(FIDString t) override { return t && !strcmp(t, kPlatformTypeHWND) ? kResultTrue : kResultFalse; }
    tresult PLUGIN_API onWheel(float) override { return kResultFalse; }
    tresult PLUGIN_API onKeyDown(char16, int16, int16) override { return kResultFalse; }
    tresult PLUGIN_API onKeyUp(char16, int16, int16) override { return kResultFalse; }
    tresult PLUGIN_API onFocus(TBool) override { return kResultOk; }
    tresult PLUGIN_API canResize() override { return kResultTrue; }
    tresult PLUGIN_API getSize(ViewRect *r) override { *r = ViewRect(0, 0, width, height); return kResultOk; }
    tresult PLUGIN_API setFrame(IPlugFrame *f) override { if (f) f->addRef(); if (frame) frame->release(); frame = f; return kResultOk; }
    tresult PLUGIN_API checkSizeConstraint(ViewRect *r) override {
        int w = std::clamp<int>(max<int>(r->getWidth(), lround(r->getHeight()*PANEL_W/PANEL_H)), 700, 2410);
        r->right = r->left+w; r->bottom = r->top+(int)lround(w*PANEL_H/PANEL_W);
        return kResultTrue;
    }
    tresult PLUGIN_API setContentScaleFactor(ScaleFactor f) override {
        if (!(f >= .5 && f <= 4)) return kInvalidArgument;
        int w = width, h = height;
        opening(f);
        if (frame && window) { ViewRect r(0, 0, width, height); width = w; height = h; frame->resizeView(this, &r); }
        return kResultOk;
    }
    tresult PLUGIN_API onSize(ViewRect *r) override {
        width = max<int>(r->getWidth(), 1); height = max<int>(r->getHeight(), 1);
        if (window) { MoveWindow(window, 0, 0, width, height, TRUE); scale(); InvalidateRect(window, nullptr, FALSE); }
        return kResultOk;
    }
    tresult PLUGIN_API attached(void *parent, FIDString type) override {
        if (window || isPlatformTypeSupported(type) != kResultTrue) return kResultFalse;
        G::GdiplusStartupInput in;
        if (G::GdiplusStartup(&gdi, &in, nullptr) != G::Ok) { gdi = 0; return kResultFalse; }
        panel.reset(picture(1)); parts.reset(picture(2));
        if (!panel || !parts) { removed(); return kResultFalse; }
        scale();
        WNDCLASSW c{};
        c.style = CS_DBLCLKS; c.lpfnWndProc = proc; c.hInstance = MODULE; c.hCursor = LoadCursorW(nullptr, (LPCWSTR)IDC_ARROW); c.lpszClassName = L"paraSynthOnePanel";
        RegisterClassW(&c);                              // fails harmlessly when another copy has done it
        edits = plugin->synth.edits(); pattern = plugin->synth.pattern(); idled = GetTickCount();
        window = CreateWindowExW(0, c.lpszClassName, L"paraSynth One", WS_CHILD | WS_VISIBLE, 0, 0, width, height, (HWND)parent, nullptr, MODULE, this);
        if (!window) { removed(); return kResultFalse; }
        SetTimer(window, 1, 30, nullptr);
        return kResultOk;
    }
    tresult PLUGIN_API removed() override {
        if (window) { drop(); for (int k = 0; k < KEYS; k++) if (latched >> k & 1) plugin->synth.key(k, false); latched = 0; HWND w = window; window = nullptr; DestroyWindow(w); }
        for (auto *a : {&panel, &parts, &back, &canvas, &key[0], &key[1], &key[2], &key[3], &lens[0], &lens[1], &slider, &screen}) a->reset();
        for (auto &a : knob) a.reset();
        for (auto &a : dial) a.reset();
        if (gdi) { G::GdiplusShutdown(gdi); gdi = 0; }
        return kResultOk;
    }

private:
    void opening(float f) {                              // half the pictures' size, and at most three quarters of the screen
        ViewRect r(0, 0, (int)min({1205*f, GetSystemMetrics(SM_CXSCREEN)*.75f, GetSystemMetrics(SM_CYSCREEN)*.75f*PANEL_W/PANEL_H}), 1);
        checkSizeConstraint(&r);
        width = r.getWidth(); height = r.getHeight();
    }
    // ---- drawing
    G::Bitmap *cut(const Piece &p) {
        int w = max(1, (int)lroundf(px(p.w/PER_MM))), h = max(1, (int)lroundf(px(p.h/PER_MM)));
        auto *b = new G::Bitmap(w, h, PixelFormat32bppPARGB);
        G::Graphics g(b); g.SetInterpolationMode(G::InterpolationModeHighQualityBicubic); g.SetPixelOffsetMode(G::PixelOffsetModeHighQuality);
        G::ImageAttributes a; a.SetWrapMode(G::WrapModeTileFlipXY);
        std::unique_ptr<G::Bitmap> own(parts->Clone(p.x, p.y, p.w, p.h, PixelFormat32bppPARGB));                // so neighbours don't bleed in
        g.DrawImage(own.get(), G::Rect(0, 0, w, h), 0, 0, p.w, p.h, G::UnitPixel, &a);
        return b;
    }
    void scale() {
        back.reset(new G::Bitmap(width, height, PixelFormat32bppPARGB)); canvas.reset(new G::Bitmap(width, height, PixelFormat32bppPARGB));
        G::Graphics g(back.get()); g.SetInterpolationMode(G::InterpolationModeHighQualityBicubic); g.SetPixelOffsetMode(G::PixelOffsetModeHighQuality);
        G::ImageAttributes a; a.SetWrapMode(G::WrapModeTileFlipXY);
        g.DrawImage(panel.get(), G::Rect(0, 0, width, height), 0, 0, panel->GetWidth(), panel->GetHeight(), G::UnitPixel, &a);
        for (int i = 0; i < 6; i++) knob[i].reset(cut(KNOB[i]));
        for (int i = 0; i < 5; i++) dial[i].reset(cut(DIAL[i]));
        key[0].reset(cut(KEY_UP[0])); key[1].reset(cut(KEY_DOWN[0])); key[2].reset(cut(SHARP_UP[0])); key[3].reset(cut(SHARP_DOWN[0])); lens[0].reset(cut(LENS_OFF[0])); lens[1].reset(cut(LENS_ON[0])); slider.reset(cut(SWITCH[0]));
        screen.reset(new G::Bitmap(512, 128, PixelFormat32bppPARGB)); dots();
    }
    void dots() {                                        // the display's 128 x 32 dots, each with a thin dark edge
        G::BitmapData d; G::Rect r(0, 0, 512, 128);
        if (screen->LockBits(&r, G::ImageLockModeWrite, PixelFormat32bppPARGB, &d) != G::Ok) return;
        for (int y = 0; y < 128; y++) for (int x = 0; x < 512; x++) {
            bool on = bits[y/32*128+x/4] >> (y/4%8) & 1, edge = x%4 == 3 || y%4 == 3;
            ((uint32_t *)((char *)d.Scan0+y*d.Stride))[x] = on ? edge ? 0xff6f8fb0 : 0xffdcefff : 0xff05070b;
        }
        screen->UnlockBits(&d);
    }
    void place(G::Graphics &g, G::Bitmap *b, float x, float y) { g.DrawImage(b, (int)lroundf(px(x)-b->GetWidth()/2.f), (int)lroundf(px(y)-b->GetHeight()/2.f), (int)b->GetWidth(), (int)b->GetHeight()); }
    static bool sharp(int k) { return k >= KEY_C && 0x54a >> (k-KEY_C) & 1; }            // the black keys
    static double angle(double v) { return -150+300*v; }
    void draw(const RECT &r) {
        G::Graphics g(canvas.get());
        g.SetClip(G::Rect(r.left, r.top, r.right-r.left, r.bottom-r.top));
        g.SetInterpolationMode(G::InterpolationModeNearestNeighbor); g.SetPixelOffsetMode(G::PixelOffsetModeHalf);
        g.SetCompositingMode(G::CompositingModeSourceCopy);
        g.DrawImage(back.get(), 0, 0, width, height);
        g.SetCompositingMode(G::CompositingModeSourceOver);
        auto seen = [&](const RECT &a) { RECT o; return IntersectRect(&o, &a, &r); };
        for (int i = 0; i < KNOBS; i++) if (seen(knobBox(i))) {
            double a = angle(plugin->value(i)); Spot p = KNOB_AT[i];
            int f = (int)floor((a+360)/2+.5)%6;
            place(g, knob[f].get(), p.x, p.y);
            g.SetSmoothingMode(G::SmoothingModeAntiAlias);
            G::Pen pen(G::Color(255, 24, 24, 26), px(.9f)); pen.SetStartCap(G::LineCapRound);
            float s = (float)sin(a*3.14159265/180), c = (float)cos(a*3.14159265/180);
            g.DrawLine(&pen, px(p.x+1.6f*s), px(p.y-1.6f*c), px(p.x+6.3f*s), px(p.y-6.3f*c));
            g.SetSmoothingMode(G::SmoothingModeDefault);
        }
        if (seen(dialBox())) place(g, dial[((turned*3)%5+5)%5].get(), DIAL_AT.x, DIAL_AT.y);
        if (seen(switchBox())) place(g, slider.get(), SWITCH_AT.x+(plugin->value(WAVEFORM) >= .5 ? 1.3f : -1.3f), SWITCH_AT.y);
        for (int i = 0; i < KEYS; i++) {
            if (seen(keyBox(i))) place(g, key[sharp(i)*2+(pressed >> i & 1)].get(), KEY_AT[i].x+KEY_W/2, KEY_AT[i].y+KEY_H/2+(pressed >> i & 1 ? .25f : 0));
            if (seen(lensBox(i))) place(g, lens[lit >> i & 1].get(), LENS_AT[i].x, LENS_AT[i].y);
        }
        if (seen(screenBox())) {
            float w = SCREEN[2]-SCREEN[0]-1.6f, h = w/4, y = (SCREEN[1]+SCREEN[3]-h)/2;
            g.SetInterpolationMode(G::InterpolationModeHighQualityBicubic); g.SetPixelOffsetMode(G::PixelOffsetModeHighQuality);
            G::ImageAttributes a; a.SetWrapMode(G::WrapModeTileFlipXY);
            g.DrawImage(screen.get(), G::RectF(px(SCREEN[0]+.8f), px(y), px(w), px(h)), 0, 0, 512, 128, G::UnitPixel, &a);
        }
    }
    void paint(HDC dc, const RECT &r) {
        if (!canvas) return;
        draw(r);
        G::Graphics g(dc);
        g.SetClip(G::Rect(r.left, r.top, r.right-r.left, r.bottom-r.top));
        g.SetCompositingMode(G::CompositingModeSourceCopy); g.SetInterpolationMode(G::InterpolationModeNearestNeighbor); g.SetPixelOffsetMode(G::PixelOffsetModeHalf);
        g.DrawImage(canvas.get(), 0, 0, width, height);
    }
    RECT knobBox(int i) const { return box(KNOB_AT[i].x-7.6f, KNOB_AT[i].y-7.6f, 15.2f, 15.2f); }
    RECT dialBox() const { return box(DIAL_AT.x-9.1f, DIAL_AT.y-9.1f, 18.2f, 18.2f); }
    RECT switchBox() const { return box(SWITCH_AT.x-4, SWITCH_AT.y-3, 8, 6); }
    RECT keyBox(int i) const { return box(KEY_AT[i].x-.3f, KEY_AT[i].y-.3f, KEY_W+.6f, KEY_H+.9f); }
    RECT lensBox(int i) const { return box(LENS_AT[i].x-6, LENS_AT[i].y-6, 12, 12); }
    RECT screenBox() const { return box(SCREEN[0], SCREEN[1], SCREEN[2]-SCREEN[0], SCREEN[3]-SCREEN[1]); }
    void redraw(const RECT &r) { InvalidateRect(window, &r, FALSE); }

    void tick() {
        Synth &s = plugin->synth;
        DWORD now = GetTickCount();
        if (s.sleeping()) s.idle(min<DWORD>(now-idled, 200)/1000.);
        idled = now;
        for (int i = 0; i < PARAMS; i++) if (double v = plugin->value(i); v != drawn[i]) { drawn[i] = v; if (i < KNOBS) redraw(knobBox(i)); else if (i == WAVEFORM) redraw(switchBox()); }
        uint64_t l = s.lights() & ((1ull << KEYS)-1);
        for (uint64_t d = l^lit; d; d &= d-1) redraw(lensBox(__builtin_ctzll(d)));
        lit = l;
        uint8_t b[512]; s.display(b);
        if (memcmp(b, bits, 512)) { memcpy(bits, b, 512); dots(); redraw(screenBox()); }
        if (int p = s.pattern(); p != pattern) {         // chosen with the keys: the host's Pattern control follows
            pattern = p;
            if (p != (int)std::lround(plugin->value(PATTERN_NO)*63)) { plugin->begin(PATTERN_NO); plugin->edit(PATTERN_NO, p/63.); plugin->end(PATTERN_NO); }
        }
        if (uint32_t e = s.edits(); e != edits) { edits = e; plugin->dirty(); }
    }

    // ---- hands
    static bool in(const RECT &r, POINT p) { return PtInRect(&r, p); }
    int hit(POINT p) const {
        for (int i = 0; i < KNOBS; i++) if (in(knobBox(i), p)) return i;
        if (in(dialBox(), p)) return DIAL_HIT;
        RECT s = box(SWITCH_AT.x-11, SWITCH_AT.y-4, 23, 8);
        if (in(s, p)) return SWITCH_HIT;
        for (int i = 0; i < KEYS; i++) {                 // the light belongs to its key
            RECT r = box(KEY_AT[i].x-1.5f, LENS_AT[i].y-2.8f, KEY_W+3, KEY_AT[i].y+KEY_H+1-LENS_AT[i].y+2.8f);
            if (in(r, p)) return KEY_HIT+i;
        }
        return NOTHING;
    }
    void setKey(int k, bool down) {
        plugin->synth.key(k, down);
        pressed = down ? pressed | 1ull << k : pressed & ~(1ull << k);
        redraw(keyBox(k));
    }
    void set(int id, double v) {
        plugin->edit(id, v);
        char a[32], n[24], t[64]; Plugin::text(id, plugin->value(id), a, sizeof a); snprintf(n, sizeof n, "%s", PARAM_NAMES[id]);
        if (id != TUNE && id != WAVEFORM) if (char *dot = strchr(a, '.')) *dot = 0;
        snprintf(t, sizeof t, "%s %s", n, a);
        for (char *c = t; *c; c++) *c = (char)toupper(*c);
        plugin->synth.show(t);
    }
    void once(int id, double v) { plugin->begin(id); set(id, v); plugin->end(id); }
    void grab(POINT p) {
        drop();
        hold = hit(p); from = p; moved = false; fine = GetKeyState(VK_SHIFT) < 0; grabbed_turns = 0;
        if (hold == NOTHING) return;
        SetCapture(window);
        if (hold < KNOBS) { start = plugin->value(hold); plugin->begin(hold); }
        else if (hold == SWITCH_HIT) once(WAVEFORM, plugin->value(WAVEFORM) < .5);
        else if (hold >= KEY_HIT) { int k = hold-KEY_HIT; if (latched >> k & 1) { latched &= ~(1ull << k); setKey(k, false); hold = NOTHING; ReleaseCapture(); } else setKey(k, true); }
    }
    void drag(POINT p) {
        if (hold == NOTHING) return;
        int up = from.y-p.y+(p.x-from.x);
        if (abs(up) > 3) moved = true;
        if (hold < KNOBS) {
            bool f = GetKeyState(VK_SHIFT) < 0;
            if (f != fine) { fine = f; from = p; start = plugin->value(hold); up = 0; }
            double v = std::clamp(start+up/(fine ? 1500. : 200.), 0., 1.);
            if (moved && v != plugin->value(hold)) set(hold, v);
        } else if (hold == DIAL_HIT) {
            int n = up/8;
            if (n != grabbed_turns) { turn(n-grabbed_turns); grabbed_turns = n; }
        }
    }
    void drop() {
        int h = hold; hold = NOTHING;
        if (h == NOTHING) return;
        if (GetCapture() == window) ReleaseCapture();
        if (h < KNOBS) plugin->end(h);
        else if (h == DIAL_HIT && !moved) { plugin->synth.key(KEY_ENCODER, true); SetTimer(window, 2, 60, nullptr); }
        else if (h >= KEY_HIT) {
            int k = h-KEY_HIT;
            setKey(k, false);
        }
    }
    void turn(int n) { plugin->synth.turn(n); turned += n; redraw(dialBox()); }
    void roll(POINT p, int delta) {
        int h = hold != NOTHING ? hold : hit(p);
        wheel += delta;
        int n = wheel/WHEEL_DELTA;
        if (h >= 0 && h < KNOBS) { double d = wheel/(double)WHEEL_DELTA*(GetKeyState(VK_SHIFT) < 0 ? .002 : .02); wheel = 0; if (hold == h) { start += d; set(h, plugin->value(h)+d); } else once(h, plugin->value(h)+d); return; }
        if (!n) return;
        wheel -= n*WHEEL_DELTA;
        if (h == DIAL_HIT || (hold >= KEY_HIT && hold < KEY_HIT+16)) turn(n);             // over a held step: as on the real one
        else if (h >= KEY_HIT && h < KEY_HIT+16) plugin->synth.nudge(h-KEY_HIT, n);
    }

    LRESULT message(HWND w, UINT m, WPARAM a, LPARAM b) {
        POINT p = {GET_X_LPARAM(b), GET_Y_LPARAM(b)};
        switch (m) {
        case WM_PAINT: { PAINTSTRUCT s; HDC dc = BeginPaint(w, &s); paint(dc, s.rcPaint); EndPaint(w, &s); return 0; }
        case WM_PRINTCLIENT: { RECT r = {0, 0, width, height}; paint((HDC)a, r); return 0; }
        case WM_ERASEBKGND: return 1;
        case WM_TIMER: if (a == 2) { KillTimer(w, 2); plugin->synth.key(KEY_ENCODER, false); } else tick(); return 0;
        case WM_LBUTTONDOWN: grab(p); return 0;
        case WM_LBUTTONDBLCLK: { int h = hit(p); if (h >= 0 && h < KNOBS) once(h, PARAM_DEFAULTS[h]); else grab(p); return 0; }
        case WM_MOUSEMOVE: drag(p); return 0;
        case WM_LBUTTONUP: drop(); return 0;
        case WM_CAPTURECHANGED: if ((HWND)b != w) drop(); return 0;
        case WM_RBUTTONDOWN: case WM_RBUTTONDBLCLK: { int h = hit(p); if (h >= KEY_HIT && h != hold) { int k = h-KEY_HIT; latched ^= 1ull << k; setKey(k, latched >> k & 1); } return 0; }
        case WM_RBUTTONUP: return 0;
        case WM_MOUSEWHEEL: ScreenToClient(w, &p); roll(p, GET_WHEEL_DELTA_WPARAM(a)); return 0;
        }
        return DefWindowProcW(w, m, a, b);
    }
    static LRESULT CALLBACK proc(HWND w, UINT m, WPARAM a, LPARAM b) {
        if (m == WM_NCCREATE) SetWindowLongPtrW(w, GWLP_USERDATA, (LONG_PTR)((CREATESTRUCTW *)b)->lpCreateParams);
        if (m == WM_NCDESTROY) SetWindowLongPtrW(w, GWLP_USERDATA, 0);
        auto *e = (Editor *)GetWindowLongPtrW(w, GWLP_USERDATA);
        return e && e->window ? e->message(w, m, a, b) : DefWindowProcW(w, m, a, b);
    }
};

IPlugView *makeEditor(Plugin *p) { return new Editor(p); }
