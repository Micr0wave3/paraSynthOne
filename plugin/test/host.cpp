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
#include "pluginterfaces/base/ibstream.h"
#include "pluginterfaces/base/ipluginbase.h"
#include "pluginterfaces/gui/iplugview.h"
#include "pluginterfaces/gui/iplugviewcontentscalesupport.h"
#include "pluginterfaces/vst/ivstaudioprocessor.h"
#include "pluginterfaces/vst/ivstcomponent.h"
#include "pluginterfaces/vst/ivsteditcontroller.h"
#include "pluginterfaces/vst/ivstevents.h"
#include "pluginterfaces/vst/ivstparameterchanges.h"
#include "pluginterfaces/vst/ivstprocesscontext.h"
#include "layout.h"
using namespace Steinberg;

static int checks, failed;
#define CHECK(c) do { checks++; if (!(c)) { failed++; printf("FAILED line %d: %s\n", __LINE__, #c); } } while (0)
#define COMMON(I) uint32 PLUGIN_API addRef() override { return 100; } uint32 PLUGIN_API release() override { return 100; } \
    tresult PLUGIN_API queryInterface(const TUID i, void **o) override { if (!memcmp(i, I##_iid, 16) || !memcmp(i, FUnknown_iid, 16)) { *o = (I *)this; return kResultOk; } *o = nullptr; return kNoInterface; }

struct Stream : IBStream {
    std::vector<char> d; size_t at = 0; COMMON(IBStream)
    tresult PLUGIN_API read(void *b, int32 n, int32 *got) override { n = (int32)min<size_t>(min(n, 700), d.size()-at); memcpy(b, d.data()+at, n); at += n; if (got) *got = n; return kResultOk; }
    tresult PLUGIN_API write(void *b, int32 n, int32 *got) override { d.insert(d.end(), (char *)b, (char *)b+n); if (got) *got = n; return kResultOk; }
    tresult PLUGIN_API seek(int64 p, int32, int64 *r) override { at = (size_t)p; if (r) *r = p; return kResultOk; }
    tresult PLUGIN_API tell(int64 *p) override { *p = at; return kResultOk; }
};
struct Queue : Vst::IParamValueQueue {
    Vst::ParamID id = 0; std::vector<std::pair<int32, double>> p; COMMON(Vst::IParamValueQueue)
    Vst::ParamID PLUGIN_API getParameterId() override { return id; }
    int32 PLUGIN_API getPointCount() override { return (int32)p.size(); }
    tresult PLUGIN_API getPoint(int32 i, int32 &o, Vst::ParamValue &v) override { o = p[i].first; v = p[i].second; return kResultOk; }
    tresult PLUGIN_API addPoint(int32, Vst::ParamValue, int32 &) override { return kResultFalse; }
};
struct Changes : Vst::IParameterChanges {
    std::vector<Queue> q; COMMON(Vst::IParameterChanges)
    int32 PLUGIN_API getParameterCount() override { return (int32)q.size(); }
    Vst::IParamValueQueue *PLUGIN_API getParameterData(int32 i) override { return &q[i]; }
    Vst::IParamValueQueue *PLUGIN_API addParameterData(const Vst::ParamID &, int32 &) override { return nullptr; }
};
struct Events : Vst::IEventList {
    std::vector<Vst::Event> e; COMMON(Vst::IEventList)
    int32 PLUGIN_API getEventCount() override { return (int32)e.size(); }
    tresult PLUGIN_API getEvent(int32 i, Vst::Event &x) override { x = e[i]; return kResultOk; }
    tresult PLUGIN_API addEvent(Vst::Event &x) override { e.push_back(x); return kResultOk; }
};
struct Handler : Vst::IComponentHandler, Vst::IComponentHandler2 {
    int open = 0, edits = 0, dirty = 0; Vst::ParamID last = 99; double value = -1; Changes next;
    uint32 PLUGIN_API addRef() override { return 100; }
    uint32 PLUGIN_API release() override { return 100; }
    tresult PLUGIN_API queryInterface(const TUID i, void **o) override {
        if (!memcmp(i, Vst::IComponentHandler2_iid, 16)) *o = (Vst::IComponentHandler2 *)this; else if (!memcmp(i, Vst::IComponentHandler_iid, 16)) *o = (Vst::IComponentHandler *)this; else { *o = nullptr; return kNoInterface; }
        return kResultOk;
    }
    tresult PLUGIN_API beginEdit(Vst::ParamID) override { open++; return kResultOk; }
    tresult PLUGIN_API performEdit(Vst::ParamID i, Vst::ParamValue v) override { CHECK(open == 1); edits++; last = i; value = v; Queue q; q.id = i; q.p = {{0, v}}; next.q.push_back(q); return kResultOk; }
    tresult PLUGIN_API endEdit(Vst::ParamID) override { open--; return kResultOk; }
    tresult PLUGIN_API restartComponent(int32) override { return kResultOk; }
    tresult PLUGIN_API setDirty(TBool) override { dirty++; return kResultOk; }
    tresult PLUGIN_API requestOpenEditor(FIDString) override { return kResultOk; }
    tresult PLUGIN_API startGroupEdit() override { return kResultOk; }
    tresult PLUGIN_API finishGroupEdit() override { return kResultOk; }
};

struct Rack {                                            // one instance and its transport
    Vst::IComponent *c = nullptr; Vst::IAudioProcessor *a = nullptr; Vst::IEditController *e = nullptr; Handler h;
    double rate, ppq = 0; bool playing = false; int size; std::vector<float> out; Events played; int64_t pos = 0;
    Rack(IPluginFactory *f, double r = 48000, int32 fmt = Vst::kSample32) : rate(r), size(fmt) {
        PClassInfo i; f->getClassInfo(0, &i);
        CHECK(f->createInstance((FIDString)i.cid, (FIDString)Vst::IComponent_iid, (void **)&c) == kResultOk);
        CHECK(c->initialize(nullptr) == kResultOk);
        CHECK(c->queryInterface(Vst::IAudioProcessor_iid, (void **)&a) == kResultOk);
        CHECK(c->queryInterface(Vst::IEditController_iid, (void **)&e) == kResultOk);
        e->setComponentHandler(&h);
        Vst::SpeakerArrangement st = Vst::SpeakerArr::kStereo; CHECK(a->setBusArrangements(nullptr, 0, &st, 1) == kResultTrue);
        Vst::ProcessSetup s{Vst::kRealtime, fmt, 512, r}; CHECK(a->setupProcessing(s) == kResultOk);
        CHECK(c->setActive(true) == kResultOk); a->setProcessing(true);
    }
    ~Rack() { a->setProcessing(false); c->setActive(false); e->setComponentHandler(nullptr); c->terminate(); a->release(); e->release(); CHECK(c->release() == 0); }
    void run(double sec, Changes *extra = nullptr, Events *in = nullptr) {
        for (int64_t left = (int64_t)(sec*rate); left > 0; left -= 512) {
            int n = (int)min<int64_t>(left, 512);
            std::vector<float> l(n), r(n); std::vector<double> dl(n), dr(n); float *f[2] = {l.data(), r.data()}; double *d[2] = {dl.data(), dr.data()};
            Vst::AudioBusBuffers b; b.numChannels = 2; if (size == Vst::kSample64) b.channelBuffers64 = d; else b.channelBuffers32 = f;
            Vst::ProcessContext t; memset(&t, 0, sizeof t); t.state = Vst::ProcessContext::kProjectTimeMusicValid | Vst::ProcessContext::kTempoValid | (playing ? Vst::ProcessContext::kPlaying : 0); t.tempo = 125; t.projectTimeMusic = ppq; t.sampleRate = rate;
            Changes ch = extra ? *extra : h.next; if (!extra) h.next.q.clear(); extra = nullptr;
            Events o;
            Vst::ProcessData p; p.processMode = Vst::kRealtime; p.symbolicSampleSize = size; p.numSamples = n; p.numInputs = 0; p.numOutputs = 1; p.inputs = nullptr; p.outputs = &b; p.inputParameterChanges = &ch; p.outputParameterChanges = nullptr; p.inputEvents = in; p.outputEvents = &o; p.processContext = &t;
            CHECK(a->process(p) == kResultOk); in = nullptr;
            for (int i = 0; i < n; i++) { float x = size == Vst::kSample64 ? (float)dl[i] : l[i], y = size == Vst::kSample64 ? (float)dr[i] : r[i]; if (x != y || !std::isfinite(x)) { CHECK(x == y); break; } out.push_back(x); }
            for (auto v : o.e) { v.sampleOffset += (int32)pos; played.e.push_back(v); }
            pos += n; if (playing) ppq += n*125/60./rate;
        }
    }
    float peak(size_t from) const { float m = 0; for (size_t i = from; i < out.size(); i++) m = max(m, std::fabs(out[i])); return m; }
};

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

    {   // parameters: text both ways, plain values both ways
        Rack r(f); CHECK(r.e->getParameterCount() == 13);
        for (int k = 0; k < 13; k++) {
            Vst::ParameterInfo p; CHECK(r.e->getParameterInfo(k, p) == kResultOk && (int)p.id == k && p.title[0]);
            CHECK(r.e->getParamNormalized(k) == p.defaultNormalizedValue);
            for (double v : {0., .25, .5, 1.}) {
                if (p.stepCount) v = std::round(v*p.stepCount)/p.stepCount;
                Vst::String128 s; double back = -1; CHECK(r.e->getParamStringByValue(k, v, s) == kResultOk); CHECK(r.e->getParamValueByString(k, s, back) == kResultOk);
                CHECK(std::fabs(back-v) < 1e-3); CHECK(std::fabs(r.e->plainParamToNormalized(k, r.e->normalizedParamToPlain(k, v))-v) < 1e-9);
            }
        }
        Vst::ParameterInfo p; CHECK(r.e->getParameterInfo(13, p) != kResultOk);
        Vst::IMidiMapping *m; CHECK(r.c->queryInterface(Vst::IMidiMapping_iid, (void **)&m) == kResultOk); Vst::ParamID id; CHECK(m->getMidiControllerAssignment(0, 3, 74, id) == kResultTrue && id == 1); CHECK(m->getMidiControllerAssignment(0, 0, 1, id) != kResultTrue); m->release();
    }
    {   // pattern plays with the host and goes out as MIDI; both sample formats sound the same
        Rack r(f), d(f, 48000, Vst::kSample64); r.playing = d.playing = true; r.run(4); d.run(4);
        int on = 0, off = 0; for (auto &e : r.played.e) (e.type == Vst::Event::kNoteOnEvent ? on : off)++;
        printf("pattern: %d notes, %d ends, peak %.2f, latency %u samples\n", on, off, r.peak(0), r.a->getLatencySamples());
        CHECK(on > 24 && std::abs(on-off) <= 1); CHECK(r.peak(0) > .1); CHECK(r.out == d.out);
        for (auto &e : r.played.e) if (e.type == Vst::Event::kNoteOnEvent) { double q = e.sampleOffset/48000.*125/60*4; CHECK(q-std::floor(q+.01) < .01); }
    }
    {   // a note, automation inside a block, and a saved project
        Rack r(f); Events in; Vst::Event e; memset(&e, 0, sizeof e); e.type = Vst::Event::kNoteOnEvent; e.sampleOffset = 100; e.noteOn.pitch = 45; e.noteOn.velocity = .8f; in.e.push_back(e);
        Changes c; c.q.resize(2); c.q[0].id = 1; c.q[0].p = {{0, .2}, {400, .9}}; c.q[1].id = 11; c.q[1].p = {{0, 1.}};
        r.run(.5, &c, &in); CHECK(r.peak(0) > .05); float before = 0; for (int k = 0; k < 100; k++) before = max(before, std::fabs(r.out[k])); CHECK(before < 1e-4);
        Stream s; CHECK(r.c->getState(&s) == kResultOk);
        Rack q(f); CHECK(q.c->setState(&s) == kResultOk); s.at = 0; CHECK(q.e->setComponentState(&s) == kResultOk); CHECK(std::fabs(q.e->getParamNormalized(1)-.9) < 1e-6 && q.e->getParamNormalized(11) == 1);
        Stream junk; junk.d.assign(3000, 'x'); CHECK(q.c->setState(&junk) != kResultOk);
        q.run(.2); CHECK(q.peak(0) < 1e-4);                                                                       // no hanging note
    }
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
