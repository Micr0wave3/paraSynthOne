// A small VST3 host that tests the finished plugin file: host <plugin dll> <folder for the panel's picture>. Its window stays hidden.
#include <windows.h>
#include <objidl.h>
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <string>
#include <vector>
using std::max; using std::min;
#include <gdiplus.h>
#include "pluginterfaces/gui/iplugviewcontentscalesupport.h"
#include "rack.h"

static void pump(int ms) { DWORD end = GetTickCount()+ms; MSG m; do { while (PeekMessageW(&m, nullptr, 0, 0, PM_REMOVE)) DispatchMessageW(&m); Sleep(3); } while (GetTickCount() < end); }

static bool save(const std::string &path, HWND w, int W, int H) {
    Gdiplus::Bitmap b(W, H, PixelFormat32bppRGB);
    { Gdiplus::Graphics g(&b); HDC dc = g.GetHDC(); SendMessageW(w, WM_PRINTCLIENT, (WPARAM)dc, 0); g.ReleaseHDC(dc); }
    CLSID png; CLSIDFromString(L"{557CF406-1A04-11D3-9A73-0000F81EF32E}", &png);
    return b.Save(std::wstring(path.begin(), path.end()).c_str(), &png, nullptr) == Gdiplus::Ok;
}

int main(int argc, char **argv) {
    if (argc < 3) return 2;
    HMODULE lib = LoadLibraryA(argv[1]);
    if (!lib) { printf("cannot load the plugin: %lu\n", GetLastError()); return 1; }
    CHECK(((bool (*)())GetProcAddress(lib, "InitDll"))());
    auto *f = ((IPluginFactory * (PLUGIN_API *)())GetProcAddress(lib, "GetPluginFactory"))();
    IPluginFactory2 *f2 = nullptr; IPluginFactory3 *f3 = nullptr;
    CHECK(f->queryInterface(IPluginFactory2_iid, (void **)&f2) == kResultOk); CHECK(f->queryInterface(IPluginFactory3_iid, (void **)&f3) == kResultOk);
    PClassInfo2 i; CHECK(f->countClasses() == 1 && f2->getClassInfo2(0, &i) == kResultOk); printf("%s %s, %s, %s\n", i.name, i.version, i.subCategories, i.sdkVersion);

    sound_checks(f);
    {   // the panel
        ULONG_PTR gdi; Gdiplus::GdiplusStartupInput gi; Gdiplus::GdiplusStartup(&gdi, &gi, nullptr);
        WNDCLASSW wc{}; wc.lpfnWndProc = DefWindowProcW; wc.lpszClassName = L"testhost"; wc.hInstance = GetModuleHandleW(nullptr); RegisterClassW(&wc);
        HWND top = CreateWindowExW(0, L"testhost", L"", WS_POPUP, 0, 0, 1205, 740, nullptr, nullptr, wc.hInstance, nullptr);
        std::string folder = argv[2];
        Rack r(f); IPlugView *v = r.e->createView("editor"); CHECK(v);
        CHECK(v->isPlatformTypeSupported("HWND") == kResultTrue); CHECK(v->attached(top, "HWND") == kResultOk);
        ViewRect z; v->getSize(&z); HWND w = GetWindow(top, GW_CHILD); CHECK(w);
        auto at = [&](float x, float y) { float s = z.getWidth()/PANEL_W; return MAKELPARAM((int)(x*s), (int)(y*s)); };
        auto send = [&](UINT m, float x, float y, WPARAM a = 0) { SendMessageW(w, m, a, at(x, y)); };
        auto live = [&](double s) { for (int k = 0; k < 4; k++) { r.run(s/4); pump(12); } pump(35); };
        auto keyAt = [&](int k) { return Spot{KEY_AT[k].x+3, KEY_AT[k].y+4}; };
        auto press = [&](int k) { Spot p = keyAt(k); send(WM_LBUTTONDOWN, p.x, p.y); live(.04); send(WM_LBUTTONUP, p.x, p.y); live(.04); };
        auto state = [&]() { Stream s; r.c->getState(&s); return s.d; };
        live(.1);
        // cutoff: drag up, then double-click back
        send(WM_LBUTTONDOWN, KNOB_AT[1].x, KNOB_AT[1].y); send(WM_MOUSEMOVE, KNOB_AT[1].x, KNOB_AT[1].y-10); CHECK(r.h.open == 1); send(WM_LBUTTONUP, KNOB_AT[1].x, KNOB_AT[1].y-10); CHECK(r.h.open == 0);
        CHECK(r.h.last == 1 && r.h.value > .5 && r.h.value < .7); live(.05); CHECK(std::fabs(r.e->getParamNormalized(1)-r.h.value) < 1e-9); CHECK(save(folder+"/panel_drag.png", w, z.getWidth(), z.getHeight()));
        send(WM_LBUTTONDBLCLK, KNOB_AT[1].x, KNOB_AT[1].y); CHECK(std::fabs(r.h.value-.35) < 1e-9);
        // waveform switch
        send(WM_LBUTTONDOWN, SWITCH_AT.x, SWITCH_AT.y); send(WM_LBUTTONUP, SWITCH_AT.x, SWITCH_AT.y); CHECK(r.h.last == 11 && r.h.value == 1);
        // a step key changes the pattern, and the host hears that there is something to save
        live(.1); auto was = state(); int dirty = r.h.dirty; press(4); CHECK(state() != was); CHECK(r.h.dirty > dirty); press(4); CHECK(state() == was);
        // PATTERN held by a right click, then key 6: the host's Pattern control follows
        { Spot p = keyAt(18); send(WM_RBUTTONDOWN, p.x, p.y); live(.05); press(5); CHECK(save(folder+"/panel_pattern.png", w, z.getWidth(), z.getHeight())); send(WM_RBUTTONDOWN, p.x, p.y); live(.1); }
        CHECK(r.h.last == 12 && std::lround(r.h.value*63) == 5); live(.1);
        { Spot p = keyAt(18); send(WM_RBUTTONDOWN, p.x, p.y); live(.05); press(0); send(WM_RBUTTONDOWN, p.x, p.y); live(.1); } CHECK(std::lround(r.h.value*63) == 0);
        // wheel over a step moves its note
        { was = state(); Spot p = keyAt(2); POINT s = {(LONG)(p.x*z.getWidth()/PANEL_W), (LONG)(p.y*z.getWidth()/PANEL_W)}; ClientToScreen(w, &s); SendMessageW(w, WM_MOUSEWHEEL, MAKEWPARAM(0, WHEEL_DELTA), MAKELPARAM(s.x, s.y)); live(.05); CHECK(state() != was); CHECK(save(folder+"/panel_note.png", w, z.getWidth(), z.getHeight())); }
        // the keyboard: a black key sounds and goes out as MIDI; with a step held it sets that step's note
        { was = state(); size_t e = r.played.e.size(), o = r.out.size(); Spot p = keyAt(33); send(WM_LBUTTONDOWN, p.x, p.y); live(.3); CHECK(save(folder+"/panel_key.png", w, z.getWidth(), z.getHeight())); send(WM_LBUTTONUP, p.x, p.y); live(.1);
          CHECK(r.peak(o) > .05 && state() == was && r.played.e.size() == e+2 && r.played.e[e].noteOn.pitch == 37);
          p = keyAt(6); send(WM_RBUTTONDOWN, p.x, p.y); live(.05); press(42); send(WM_RBUTTONDOWN, p.x, p.y); live(.1); CHECK(state() != was); }
        // MIDI learn: right-click RESONANCE, move controller 21; again on the switch, then taken back; a left click gives up
        { was = state(); send(WM_RBUTTONDOWN, KNOB_AT[2].x, KNOB_AT[2].y); live(.1); pump(100); CHECK(save(folder+"/panel_learn.png", w, z.getWidth(), z.getHeight())); int d = r.h.dirty; r.cc(21, 1); live(.1); CHECK(r.e->getParamNormalized(2) == 1); CHECK(state() != was && r.h.dirty > d); CHECK(save(folder+"/panel_learned.png", w, z.getWidth(), z.getHeight()));
          r.cc(71, 0); CHECK(r.e->getParamNormalized(2) == 1);
          send(WM_RBUTTONDOWN, SWITCH_AT.x, SWITCH_AT.y); r.cc(22, 0); CHECK(r.e->getParamNormalized(11) == 0); r.cc(22, 1); CHECK(r.e->getParamNormalized(11) == 1);
          send(WM_RBUTTONDOWN, SWITCH_AT.x, SWITCH_AT.y); send(WM_RBUTTONDOWN, SWITCH_AT.x, SWITCH_AT.y); r.cc(22, 0); CHECK(r.e->getParamNormalized(11) == 1);
          send(WM_RBUTTONDOWN, KNOB_AT[3].x, KNOB_AT[3].y); send(WM_LBUTTONDOWN, KNOB_AT[4].x, KNOB_AT[4].y); send(WM_LBUTTONUP, KNOB_AT[4].x, KNOB_AT[4].y); r.cc(23, 1); CHECK(r.e->getParamNormalized(3) == .5); }
        // playing
        r.playing = true; live(1.7); CHECK(save(folder+"/panel_play.png", w, z.getWidth(), z.getHeight())); CHECK(r.peak(0) > .1);
        // no audio at all: the panel still answers
        { was = state(); pump(400); Spot p = keyAt(9); send(WM_LBUTTONDOWN, p.x, p.y); pump(120); send(WM_LBUTTONUP, p.x, p.y); pump(120); CHECK(state() != was); }
        // sizes
        ViewRect n(0, 0, 723, 900); CHECK(v->checkSizeConstraint(&n) == kResultTrue); CHECK(std::abs(n.getWidth()*148-n.getHeight()*241) < 241);
        n = ViewRect(0, 0, 723, 444); CHECK(v->onSize(&n) == kResultOk); pump(50); CHECK(save(folder+"/panel_small.png", w, 723, 444));
        IPlugViewContentScaleSupport *cs; CHECK(v->queryInterface(IPlugViewContentScaleSupport_iid, (void **)&cs) == kResultOk); cs->release();
        // closed with a knob in hand, opened again, many times
        for (int k = 0; k < 20; k++) { send(WM_LBUTTONDOWN, KNOB_AT[2].x*.6f, KNOB_AT[2].y*.6f); v->removed(); CHECK(r.h.open == 0); CHECK(v->attached(top, "HWND") == kResultOk); w = GetWindow(top, GW_CHILD); pump(5); }
        v->removed(); CHECK(v->release() == 0); CHECK(!GetWindow(top, GW_CHILD));
        LARGE_INTEGER t0, t1, fq; QueryPerformanceFrequency(&fq); v = r.e->createView("editor"); v->attached(top, "HWND"); w = GetWindow(top, GW_CHILD);
        QueryPerformanceCounter(&t0); for (int k = 0; k < 30; k++) save(folder+"/speed.png", w, 1205, 740); QueryPerformanceCounter(&t1); printf("whole panel drawn and saved in %.1f ms\n", (t1.QuadPart-t0.QuadPart)*1000./fq.QuadPart/30); DeleteFileA((folder+"/speed.png").c_str());
        v->removed(); v->release(); DestroyWindow(top); Gdiplus::GdiplusShutdown(gdi);
    }
    f2->release(); f3->release();
    CHECK(((bool (*)())GetProcAddress(lib, "ExitDll"))());
    CHECK(FreeLibrary(lib));
    printf("host: %d checks, %d failed\n", checks, failed);
    return failed != 0;
}
