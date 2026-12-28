// The panel on Windows: a child window drawn with GDI+ from the pictures in art/.
#include "plugin.h"
#include "panel.h"
#include "pluginterfaces/gui/iplugviewcontentscalesupport.h"
#include <windows.h>
#include <windowsx.h>
#include <objidl.h>
#include <algorithm>
#include <cmath>
#include <cstring>
#include <memory>
using std::max; using std::min;
#include <gdiplus.h>
namespace G = Gdiplus;

extern "C" IMAGE_DOS_HEADER __ImageBase;
#define MODULE ((HINSTANCE)&__ImageBase)

static G::Bitmap *load(int id) {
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

class Editor final : public IPlugView, public IPlugViewContentScaleSupport, private Panel {
    std::atomic<uint32> refs{1};
    Plugin *plugin;
    IPlugFrame *frame = nullptr;
    HWND window = nullptr;
    ULONG_PTR gdi = 0;
    std::unique_ptr<G::Bitmap> panel, parts, back, canvas, cut[PICTURES], glass;
    G::Graphics *on = nullptr;                           // while drawing

public:
    explicit Editor(Plugin *p) : Panel(*p), plugin(p) { opening(1); p->addRef(); }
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
    tresult PLUGIN_API checkSizeConstraint(ViewRect *r) override { return constrain(r); }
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
        panel.reset(load(1)); parts.reset(load(2));
        if (!panel || !parts) { removed(); return kResultFalse; }
        glass.reset(new G::Bitmap(DOTS_W, DOTS_H, PixelFormat32bppPARGB));
        scale();
        WNDCLASSW c{};
        c.style = CS_DBLCLKS; c.lpfnWndProc = proc; c.hInstance = MODULE; c.hCursor = LoadCursorW(nullptr, (LPCWSTR)IDC_ARROW); c.lpszClassName = L"paraSynthOnePanel";
        RegisterClassW(&c);                              // fails harmlessly when another copy has done it
        open();
        window = CreateWindowExW(0, c.lpszClassName, L"paraSynth One", WS_CHILD | WS_VISIBLE, 0, 0, width, height, (HWND)parent, nullptr, MODULE, this);
        if (!window) { removed(); return kResultFalse; }
        SetTimer(window, 1, 30, nullptr);
        return kResultOk;
    }
    tresult PLUGIN_API removed() override {
        if (window) { close(); HWND w = window; window = nullptr; DestroyWindow(w); }
        for (auto *a : {&panel, &parts, &back, &canvas, &glass}) a->reset();
        for (auto &a : cut) a.reset();
        if (gdi) { G::GdiplusShutdown(gdi); gdi = 0; }
        return kResultOk;
    }

private:
    static tresult constrain(ViewRect *r) {
        int w = around(r->getWidth(), r->getHeight());
        r->right = r->left+w; r->bottom = r->top+height_of(w);
        return kResultTrue;
    }
    void opening(float f) {                              // half the pictures' size, and at most three quarters of the screen
        width = fit(min(1205.*f, GetSystemMetrics(SM_CXSCREEN)*.75), GetSystemMetrics(SM_CYSCREEN)*.75);
        height = height_of(width);
    }
    // ---- drawing
    static void smooth(G::Graphics &g) { g.SetInterpolationMode(G::InterpolationModeHighQualityBicubic); g.SetPixelOffsetMode(G::PixelOffsetModeHighQuality); }
    void scale() {
        back.reset(new G::Bitmap(width, height, PixelFormat32bppPARGB)); canvas.reset(new G::Bitmap(width, height, PixelFormat32bppPARGB));
        G::ImageAttributes a; a.SetWrapMode(G::WrapModeTileFlipXY);
        { G::Graphics g(back.get()); smooth(g); g.DrawImage(panel.get(), G::Rect(0, 0, width, height), 0, 0, panel->GetWidth(), panel->GetHeight(), G::UnitPixel, &a); }
        for (int i = 0; i < PICTURES; i++) {
            const Piece &p = piece(i);
            int w = max(1, (int)lroundf(px(p.w/PER_MM))), h = max(1, (int)lroundf(px(p.h/PER_MM)));
            cut[i].reset(new G::Bitmap(w, h, PixelFormat32bppPARGB));
            G::Graphics g(cut[i].get()); smooth(g);
            std::unique_ptr<G::Bitmap> own(parts->Clone(p.x, p.y, p.w, p.h, PixelFormat32bppPARGB));            // so neighbours don't bleed in
            g.DrawImage(own.get(), G::Rect(0, 0, w, h), 0, 0, p.w, p.h, G::UnitPixel, &a);
        }
    }
    void dots(const uint32_t *argb) override {
        G::BitmapData d; G::Rect r(0, 0, DOTS_W, DOTS_H);
        if (!glass || glass->LockBits(&r, G::ImageLockModeWrite, PixelFormat32bppPARGB, &d) != G::Ok) return;
        for (int y = 0; y < DOTS_H; y++) memcpy((char *)d.Scan0+y*d.Stride, argb+y*DOTS_W, DOTS_W*4);
        glass->UnlockBits(&d);
    }
    void picture(int i, float x, float y) override { G::Bitmap *b = cut[i].get(); on->DrawImage(b, (int)lroundf(x-b->GetWidth()/2.f), (int)lroundf(y-b->GetHeight()/2.f), (int)b->GetWidth(), (int)b->GetHeight()); }
    void needle(float x0, float y0, float x1, float y1, float w) override {
        on->SetSmoothingMode(G::SmoothingModeAntiAlias);
        G::Pen pen(G::Color(255, 24, 24, 26), w); pen.SetStartCap(G::LineCapRound);
        on->DrawLine(&pen, x0, y0, x1, y1);
        on->SetSmoothingMode(G::SmoothingModeDefault);
    }
    void display(float x, float y, float w, float h) override {
        smooth(*on);
        G::ImageAttributes a; a.SetWrapMode(G::WrapModeTileFlipXY);
        on->DrawImage(glass.get(), G::RectF(x, y, w, h), 0, 0, DOTS_W, DOTS_H, G::UnitPixel, &a);
    }
    void paint(HDC dc, const RECT &r) {
        if (!canvas) return;
        G::Rect all(r.left, r.top, r.right-r.left, r.bottom-r.top);
        {
            G::Graphics g(canvas.get());
            g.SetClip(all);
            g.SetInterpolationMode(G::InterpolationModeNearestNeighbor); g.SetPixelOffsetMode(G::PixelOffsetModeHalf);
            g.SetCompositingMode(G::CompositingModeSourceCopy);
            g.DrawImage(back.get(), 0, 0, width, height);
            g.SetCompositingMode(G::CompositingModeSourceOver);
            on = &g; draw({(int)r.left, (int)r.top, (int)r.right, (int)r.bottom}); on = nullptr;
        }
        G::Graphics g(dc);
        g.SetClip(all);
        g.SetCompositingMode(G::CompositingModeSourceCopy); g.SetInterpolationMode(G::InterpolationModeNearestNeighbor); g.SetPixelOffsetMode(G::PixelOffsetModeHalf);
        g.DrawImage(canvas.get(), 0, 0, width, height);
    }
    void redraw(const Area &a) override { if (window) { RECT r = {a.left, a.top, a.right, a.bottom}; InvalidateRect(window, &r, FALSE); } }
    void capture(bool c) override { if (c) SetCapture(window); else if (GetCapture() == window) ReleaseCapture(); }

    LRESULT message(HWND w, UINT m, WPARAM a, LPARAM b) {
        POINT p = {GET_X_LPARAM(b), GET_Y_LPARAM(b)};
        bool shift = GetKeyState(VK_SHIFT) < 0;
        switch (m) {
        case WM_PAINT: { PAINTSTRUCT s; HDC dc = BeginPaint(w, &s); paint(dc, s.rcPaint); EndPaint(w, &s); return 0; }
        case WM_PRINTCLIENT: { RECT r = {0, 0, width, height}; paint((HDC)a, r); return 0; }
        case WM_ERASEBKGND: return 1;
        case WM_TIMER: tick(); return 0;
        case WM_LBUTTONDOWN: case WM_LBUTTONDBLCLK: press(p.x, p.y, m == WM_LBUTTONDBLCLK, shift); return 0;
        case WM_MOUSEMOVE: drag(p.x, p.y, shift); return 0;
        case WM_LBUTTONUP: drop(); return 0;
        case WM_CAPTURECHANGED: if ((HWND)b != w) drop(); return 0;
        case WM_RBUTTONDOWN: case WM_RBUTTONDBLCLK: latch(p.x, p.y); return 0;
        case WM_RBUTTONUP: return 0;
        case WM_MOUSEWHEEL: ScreenToClient(w, &p); roll(p.x, p.y, GET_WHEEL_DELTA_WPARAM(a), shift); return 0;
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
