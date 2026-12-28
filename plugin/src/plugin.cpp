#include "plugin.h"
#include "pluginterfaces/base/ipluginbase.h"
#include "pluginterfaces/vst/ivstevents.h"
#include "pluginterfaces/vst/ivstmidicontrollers.h"
#include "pluginterfaces/vst/ivstparameterchanges.h"
#include "pluginterfaces/vst/ivstprocesscontext.h"
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>

static bool is(const TUID a, const TUID b) { return !memcmp(a, b, sizeof(TUID)); }
static void wide(Vst::TChar *to, const char *s, size_t n) { size_t i = 0; for (; s[i] && i+1 < n; i++) to[i] = (unsigned char)s[i]; to[i] = 0; }
template <size_t N> static void copy(char8 (&to)[N], const char *s) { snprintf(to, N, "%s", s); }

Plugin::Plugin() { for (int i = 0; i < PARAMS; i++) shown[i] = PARAM_DEFAULTS[i]; }

tresult Plugin::queryInterface(const TUID iid, void **obj) {
    if (!obj) return kInvalidArgument;
    if (is(iid, FUnknown_iid) || is(iid, IPluginBase_iid) || is(iid, Vst::IComponent_iid)) *obj = static_cast<Vst::IComponent *>(this);
    else if (is(iid, Vst::IAudioProcessor_iid)) *obj = static_cast<Vst::IAudioProcessor *>(this);
    else if (is(iid, Vst::IEditController_iid)) *obj = static_cast<Vst::IEditController *>(this);
    else if (is(iid, Vst::IMidiMapping_iid)) *obj = static_cast<Vst::IMidiMapping *>(this);
    else if (is(iid, Vst::IProcessContextRequirements_iid)) *obj = static_cast<Vst::IProcessContextRequirements *>(this);
    else { *obj = nullptr; return kNoInterface; }
    addRef();
    return kResultOk;
}

tresult Plugin::getBusInfo(Vst::MediaType type, Vst::BusDirection dir, int32 index, Vst::BusInfo &b) {
    if (index || !getBusCount(type, dir)) return kInvalidArgument;
    b.mediaType = type; b.direction = dir; b.busType = Vst::kMain; b.flags = Vst::BusInfo::kDefaultActive;
    b.channelCount = type == Vst::kEvent ? 16 : arrangement == Vst::SpeakerArr::kMono ? 1 : 2;
    wide(b.name, type == Vst::kAudio ? "Line" : dir == Vst::kInput ? "MIDI In" : "MIDI Out", 128);
    return kResultOk;
}

tresult Plugin::setBusArrangements(Vst::SpeakerArrangement *, int32 ins, Vst::SpeakerArrangement *out, int32 outs) {
    if (ins || outs != 1 || !out || (out[0] != Vst::SpeakerArr::kStereo && out[0] != Vst::SpeakerArr::kMono)) return kResultFalse;
    arrangement = out[0];
    return kResultTrue;
}

tresult Plugin::getBusArrangement(Vst::BusDirection dir, int32 index, Vst::SpeakerArrangement &a) {
    if (dir != Vst::kOutput || index) return kInvalidArgument;
    a = arrangement;
    return kResultOk;
}

tresult Plugin::setupProcessing(Vst::ProcessSetup &s) {
    if (canProcessSampleSize(s.symbolicSampleSize) != kResultTrue || !(s.sampleRate >= 8000 && s.sampleRate <= 1536000)) return kResultFalse;
    rate = s.sampleRate;
    synth.setRate(rate);
    return kResultOk;
}

tresult Plugin::process(Vst::ProcessData &d) {
    enum { CHUNK = 64 };                                 // automation moves in steps this long, and the engine smooths them
    Vst::IParameterChanges *changes = d.inputParameterChanges;
    int queues = changes ? changes->getParameterCount() : 0;
    Transport t;
    if (const Vst::ProcessContext *c = d.processContext) {
        t.playing = c->state & Vst::ProcessContext::kPlaying;
        t.valid = c->state & Vst::ProcessContext::kProjectTimeMusicValid;
        t.ppq = c->projectTimeMusic;
        if (c->state & Vst::ProcessContext::kTempoValid && c->tempo > 1) t.tempo = c->tempo;
    }
    const bool stopping = synth.stopping(t);
    auto turn = [&](int from, int to) {                  // the last value of every parameter that changes between two samples
        for (int q = 0; q < queues; q++) {
            Vst::IParamValueQueue *v = changes->getParameterData(q);
            if (!v) continue;
            Vst::ParamID id = v->getParameterId();
            if (id >= PARAMS && !is_cc(id)) continue;
            for (int i = 0, n = v->getPointCount(); i < n; i++) {
                int32 at; Vst::ParamValue x;
                if (v->getPoint(i, at, x) == kResultOk && at >= from && at < to) {
                    x = std::clamp(x, 0., 1.);
                    if (id < PARAMS) { synth.param[id] = x; continue; }
                    int k = synth.controller(id-CC_PARAM, x, stopping);
                    if (k < 0) continue;
                    shown[k] = x;                        // the panel and the host see the knob move
                    Vst::ParamID to_id = k; int32 q_at = 0, p_at = 0;
                    if (d.outputParameterChanges) if (auto *o = d.outputParameterChanges->addParameterData(to_id, q_at)) o->addPoint(std::max<int32>(at, 0), x, p_at);
                }
            }
        }
    };
    if (d.numSamples <= 0) { turn(INT32_MIN, INT32_MAX); return kResultOk; }
    NoteEvent notes[256];
    int count = 0, events = d.inputEvents ? d.inputEvents->getEventCount() : 0;
    for (int i = 0; i < events && count < 256; i++) {
        Vst::Event e;
        if (d.inputEvents->getEvent(i, e) != kResultOk) continue;
        int at = std::clamp<int>(e.sampleOffset, 0, d.numSamples-1);
        if (e.type == Vst::Event::kNoteOnEvent) {
            int v = std::clamp((int)std::lround(e.noteOn.velocity*127), 0, 127);
            notes[count++] = {at, v > 0, (uint8_t)(e.noteOn.channel & 15), (uint8_t)(e.noteOn.pitch & 127), (uint8_t)v};
        } else if (e.type == Vst::Event::kNoteOffEvent) notes[count++] = {at, false, (uint8_t)(e.noteOff.channel & 15), (uint8_t)(e.noteOff.pitch & 127), 0};
    }
    std::stable_sort(notes, notes+count, [](const NoteEvent &a, const NoteEvent &b) { return a.at < b.at; });
    Vst::AudioBusBuffers *out = d.numOutputs > 0 ? d.outputs : nullptr;
    int first = 0;
    for (int at = 0; at < d.numSamples; at += CHUNK) {
        int n = std::min<int>(CHUNK, d.numSamples-at), last = first;
        bool end = at+n == d.numSamples;
        turn(at ? at : INT32_MIN, end ? INT32_MAX : at+n);
        while (last < count && notes[last].at < at+n) notes[last++].at -= at;
        float x[CHUNK];
        synth.process(x, n, t, notes+first, last-first);
        first = last;
        if (t.playing) t.ppq += n*t.tempo/60/rate;
        for (int c = 0; out && c < out->numChannels; c++) {
            if (d.symbolicSampleSize == Vst::kSample64) { if (double *p = out->channelBuffers64[c]) std::copy(x, x+n, p+at); }
            else if (float *p = out->channelBuffers32[c]) std::copy(x, x+n, p+at);
        }
        if (d.outputEvents) for (const NoteEvent &p : synth.played) {
            Vst::Event e; memset(&e, 0, sizeof e);
            e.sampleOffset = at+p.at; e.ppqPosition = t.ppq;
            if (p.on) { e.type = Vst::Event::kNoteOnEvent; e.noteOn.channel = p.channel; e.noteOn.pitch = p.note; e.noteOn.velocity = p.velocity/127.f; e.noteOn.noteId = -1; }
            else { e.type = Vst::Event::kNoteOffEvent; e.noteOff.channel = p.channel; e.noteOff.pitch = p.note; e.noteOff.noteId = -1; }
            d.outputEvents->addEvent(e);
        }
    }
    if (out) out->silenceFlags = 0;
    return kResultOk;
}

// ---- project state
tresult Plugin::getState(IBStream *s) {
    if (!s) return kInvalidArgument;
    auto v = synth.save();
    int32 done = 0;
    return s->write(v.data(), (int32)v.size(), &done) == kResultOk && done == (int32)v.size() ? kResultOk : kResultFalse;
}

tresult Plugin::setState(IBStream *s) {
    if (!s) return kInvalidArgument;
    std::vector<uint8_t> v(65536);
    int32 got = 0, n = 0;
    while (got < (int32)v.size() && s->read(v.data()+got, (int32)v.size()-got, &n) == kResultOk && n > 0) got += n;
    if (!synth.load(v.data(), got)) return kResultFalse;
    for (int i = 0; i < PARAMS; i++) shown[i] = synth.param[i].load();
    return kResultOk;
}

// ---- parameters
tresult Plugin::getParameterInfo(int32 i, Vst::ParameterInfo &p) {
    if (i < 0 || i >= PARAMS+CONTROLLERS) return kInvalidArgument;
    memset(&p, 0, sizeof p);
    if (i >= PARAMS) {
        char t[16]; snprintf(t, sizeof t, "MIDI CC %d", i-PARAMS);
        p.id = CC_PARAM+i-PARAMS; wide(p.title, t, 128); wide(p.shortTitle, t, 128);
        return kResultOk;
    }
    p.id = i;
    wide(p.title, PARAM_NAMES[i], 128); wide(p.shortTitle, PARAM_NAMES[i], 128);
    wide(p.units, i == TUNE ? "st" : i == WAVEFORM || i == PATTERN_NO ? "" : "%", 128);
    p.stepCount = i == WAVEFORM ? 1 : i == PATTERN_NO ? 63 : 0;
    p.defaultNormalizedValue = PARAM_DEFAULTS[i];
    p.flags = Vst::ParameterInfo::kCanAutomate | (p.stepCount ? (int)Vst::ParameterInfo::kIsList : 0);
    return kResultOk;
}

tresult Plugin::getParamStringByValue(Vst::ParamID id, Vst::ParamValue v, Vst::String128 s) {
    if (id >= PARAMS && !is_cc(id)) return kInvalidArgument;
    char t[32];
    if (is_cc(id)) snprintf(t, sizeof t, "%d", (int)std::lround(v*127)); else param_text(id, v, t, sizeof t);
    wide(s, t, 128);
    return kResultOk;
}

tresult Plugin::getParamValueByString(Vst::ParamID id, Vst::TChar *w, Vst::ParamValue &v) {
    if ((id >= PARAMS && !is_cc(id)) || !w) return kInvalidArgument;
    char s[32]; int n = 0; while (w[n] && n < 31) { s[n] = w[n] < 128 ? (char)w[n] : '?'; n++; } s[n] = 0;
    char c = s[0] & ~32;
    if (id == WAVEFORM) { if (c != 'S') return kResultFalse; v = (s[1] & ~32) == 'Q'; return kResultOk; }
    if (id == PATTERN_NO) { int k = atoi(s+(n > 0)); if (c < 'A' || c > 'D' || k < 1 || k > 16) return kResultFalse; v = ((c-'A')*16+k-1)/63.; return kResultOk; }
    char *end; double x = strtod(s, &end);
    if (end == s || !std::isfinite(x)) return kResultFalse;
    v = std::clamp(plainParamToNormalized(id, x), 0., 1.);
    return kResultOk;
}

Vst::ParamValue Plugin::normalizedParamToPlain(Vst::ParamID id, Vst::ParamValue v) { return is_cc(id) ? v*127 : param_plain(id, v); }
Vst::ParamValue Plugin::plainParamToNormalized(Vst::ParamID id, Vst::ParamValue v) { return is_cc(id) ? v/127 : param_normal(id, v); }

tresult Plugin::setParamNormalized(Vst::ParamID id, Vst::ParamValue v) {
    v = std::clamp(v, 0., 1.);
    if (is_cc(id)) {
        moved[id-CC_PARAM] = v;                          // only to be asked for again: process() is where controllers arrive
        return kResultOk;
    }
    if (id >= PARAMS) return kInvalidArgument;
    shown[id] = v;
    if (synth.sleeping()) synth.param[id] = shown[id].load();                       // otherwise the audio thread is told by the host
    return kResultOk;
}

void Plugin::edit(int id, double v) {
    v = std::clamp(v, 0., 1.);
    shown[id] = v; synth.param[id] = v;
    if (handler) handler->performEdit(id, v);
}

tresult Plugin::setComponentHandler(Vst::IComponentHandler *h) {
    if (h == handler) return kResultOk;
    if (h) h->addRef();
    if (handler) handler->release();
    handler = h;
    return kResultOk;
}

void Plugin::dirty() {
    Vst::IComponentHandler2 *h = nullptr;
    if (handler && handler->queryInterface(Vst::IComponentHandler2_iid, (void **)&h) == kResultOk && h) { h->setDirty(true); h->release(); }
}

IPlugView *Plugin::createView(FIDString name) { return name && !strcmp(name, Vst::ViewType::kEditor) ? makeEditor(this) : nullptr; }

tresult Plugin::getMidiControllerAssignment(int32 bus, int16, Vst::CtrlNumber cc, Vst::ParamID &id) {
    if (bus || cc < 0 || cc >= CONTROLLERS) return kResultFalse;
    id = CC_PARAM+cc;
    return kResultTrue;
}

// ---- factory
static const TUID CLASS_ID = INLINE_UID(0x9C1E5A37, 0x4D2B4F60, 0xA7E38B15, 0xD06F42C9);
static const char *const VENDOR = "Micr0wave3", *const URL = "https://github.com/Micr0wave3/paraSynthOne", *const NAME = "paraSynth One", *const KIND = "Instrument|Synth";

class Factory final : public IPluginFactory3 {
public:
    tresult PLUGIN_API queryInterface(const TUID iid, void **obj) override {
        if (is(iid, FUnknown_iid) || is(iid, IPluginFactory_iid) || is(iid, IPluginFactory2_iid) || is(iid, IPluginFactory3_iid)) { *obj = this; return kResultOk; }
        *obj = nullptr; return kNoInterface;
    }
    uint32 PLUGIN_API addRef() override { return 1; }    // lives as long as the DLL
    uint32 PLUGIN_API release() override { return 1; }
    tresult PLUGIN_API getFactoryInfo(PFactoryInfo *i) override {
        memset(i, 0, sizeof *i); copy(i->vendor, VENDOR); copy(i->url, URL); i->flags = Vst::kDefaultFactoryFlags; return kResultOk;
    }
    int32 PLUGIN_API countClasses() override { return 1; }
    tresult PLUGIN_API getClassInfo(int32 n, PClassInfo *i) override {
        if (n) return kInvalidArgument;
        memset(i, 0, sizeof *i); memcpy(i->cid, CLASS_ID, 16); i->cardinality = PClassInfo::kManyInstances; copy(i->category, kVstAudioEffectClass); copy(i->name, NAME); return kResultOk;
    }
    tresult PLUGIN_API getClassInfo2(int32 n, PClassInfo2 *i) override {
        if (n) return kInvalidArgument;
        memset(i, 0, sizeof *i); memcpy(i->cid, CLASS_ID, 16); i->cardinality = PClassInfo::kManyInstances; copy(i->category, kVstAudioEffectClass); copy(i->name, NAME);
        copy(i->subCategories, KIND); copy(i->vendor, VENDOR); copy(i->version, PLUGIN_VERSION); copy(i->sdkVersion, kVstVersionString); return kResultOk;
    }
    tresult PLUGIN_API getClassInfoUnicode(int32 n, PClassInfoW *i) override {
        if (n) return kInvalidArgument;
        memset(i, 0, sizeof *i); memcpy(i->cid, CLASS_ID, 16); i->cardinality = PClassInfo::kManyInstances; copy(i->category, kVstAudioEffectClass); wide(i->name, NAME, 64);
        copy(i->subCategories, KIND); wide(i->vendor, VENDOR, 64); wide(i->version, PLUGIN_VERSION, 64); wide(i->sdkVersion, kVstVersionString, 64); return kResultOk;
    }
    tresult PLUGIN_API setHostContext(FUnknown *) override { return kResultOk; }
    tresult PLUGIN_API createInstance(FIDString cid, FIDString iid, void **obj) override {
        *obj = nullptr;
        if (memcmp(cid, CLASS_ID, 16)) return kInvalidArgument;
        Plugin *p = new Plugin;
        tresult r = p->queryInterface((const int8 *)iid, obj);
        p->release();
        return r;
    }
};

#ifdef _WIN32
#define EXPORT extern "C" __declspec(dllexport)
EXPORT bool InitDll() { return true; }
EXPORT bool ExitDll() { return true; }
#else
#define EXPORT extern "C" __attribute__((visibility("default")))
EXPORT bool bundleEntry(void *) { return true; }
EXPORT bool bundleExit() { return true; }
#endif
EXPORT IPluginFactory *PLUGIN_API GetPluginFactory() { static Factory f; return &f; }
