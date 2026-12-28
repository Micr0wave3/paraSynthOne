// One instance of the VST3 plugin and the checks of it that need no window, for the test hosts on Windows and macOS.
#pragma once
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <string>
#include <vector>
#include "pluginterfaces/base/ibstream.h"
#include "pluginterfaces/base/ipluginbase.h"
#include "pluginterfaces/gui/iplugview.h"
#include "pluginterfaces/vst/ivstaudioprocessor.h"
#include "pluginterfaces/vst/ivstcomponent.h"
#include "pluginterfaces/vst/ivsteditcontroller.h"
#include "pluginterfaces/vst/ivstevents.h"
#include "pluginterfaces/vst/ivstparameterchanges.h"
#include "pluginterfaces/vst/ivstprocesscontext.h"
#include "layout.h"
using namespace Steinberg;
using std::max; using std::min;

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

static void sound_checks(IPluginFactory *f) {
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
}
