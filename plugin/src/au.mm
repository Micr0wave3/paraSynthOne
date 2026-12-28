// The Audio Unit, for Logic, GarageBand and other Mac hosts: version 2 of the format, written against Apple's headers only.
#import <AudioToolbox/AudioToolbox.h>
#import <AudioUnit/AUCocoaUIView.h>
#import <CoreMIDI/CoreMIDI.h>
#include "view_mac.h"
#include <algorithm>
#include <cmath>
#include <cstring>
#include <mutex>
#include <vector>

enum : OSType { TYPE = kAudioUnitType_MusicDevice, SUBTYPE = 'pSo1', MAKER = 'Mcrw' };             // also in build.py
enum : AudioUnitPropertyID { PANEL_PROPERTY = 64001 };   // private: hands the view its Unit

struct Unit final : Controls, std::enable_shared_from_this<Unit> {
    AudioUnit au = nullptr;                              // null once the host has closed the unit; a view may live longer
    double rate = 44100; UInt32 channels = 2, longest = 4096; bool ready = false;
    HostCallbackInfo host{}; AUMIDIOutputCallbackStruct midi{}; OSStatus last_error = noErr;
    AUPreset preset{-1, CFSTR("Untitled")};
    std::atomic<double> shown[PARAMS];
    std::vector<float> spare[2];                         // when the host brings no buffers of its own
    struct Listener { AudioUnitPropertyID id; AudioUnitPropertyListenerProc proc; void *user; };
    struct Notify { AURenderCallback proc; void *user; };
    std::vector<Listener> listeners; std::vector<Notify> notifies;
    struct Move { UInt32 at; int id; double v; };           // from CONTROLLER on, id is a MIDI controller
    enum { CONTROLLER = 1000 };
    std::mutex queue; std::vector<NoteEvent> notes; std::vector<Move> moves; bool held[16][128] = {};                    // for the next render
    std::vector<NoteEvent> now; std::vector<Move> turn;                                                 // in this one

    Unit() { for (int i = 0; i < PARAMS; i++) shown[i] = PARAM_DEFAULTS[i]; synth.setRate(rate); for (auto *v : {&notes, &now}) v->reserve(512); for (auto *v : {&moves, &turn}) v->reserve(512); }
    ~Unit() { CFRelease(preset.presetName); }

    // ---- Controls
    double value(int id) const override { return shown[id]; }
    void tell(int id, AudioUnitEventType t) {
        if (!au) return;
        AudioUnitEvent e; memset(&e, 0, sizeof e);
        e.mEventType = t; e.mArgument.mParameter = {au, (AudioUnitParameterID)id, kAudioUnitScope_Global, 0};
        AUEventListenerNotify(nullptr, nullptr, &e);
    }
    void begin(int id) override { tell(id, kAudioUnitEvent_BeginParameterChangeGesture); }
    void edit(int id, double v) override { set(id, v); tell(id, kAudioUnitEvent_ParameterValueChange); }
    void end(int id) override { tell(id, kAudioUnitEvent_EndParameterChangeGesture); }
    void dirty() override { changed(kAudioUnitProperty_ClassInfo, kAudioUnitScope_Global); }
    void set(int id, double v) { v = std::clamp(v, 0., 1.); shown[id] = v; synth.param[id] = v; }

    void changed(AudioUnitPropertyID id, AudioUnitScope scope) {
        if (!au) return;
        auto all = listeners;                            // a listener may remove itself
        for (auto &l : all) if (l.id == id) l.proc(l.user, au, id, scope, 0);
    }

    // ---- state
    CFDictionaryRef state() {
        auto v = synth.save();
        NSDictionary *d = @{@kAUPresetVersionKey: @0, @kAUPresetTypeKey: @(TYPE), @kAUPresetSubtypeKey: @(SUBTYPE), @kAUPresetManufacturerKey: @(MAKER),
                            @kAUPresetNameKey: (__bridge NSString *)preset.presetName, @"paraSynthOne": [NSData dataWithBytes:v.data() length:v.size()]};
        return (CFDictionaryRef)CFBridgingRetain(d);
    }
    OSStatus restore(CFPropertyListRef p) {
        NSDictionary *d = (__bridge NSDictionary *)p;
        if (![d isKindOfClass:NSDictionary.class]) return kAudioUnitErr_InvalidPropertyValue;
        auto is = [&](NSString *k, OSType v) { NSNumber *n = d[k]; return [n isKindOfClass:NSNumber.class] && (OSType)n.unsignedIntValue == v; };
        NSData *b = d[@"paraSynthOne"]; NSString *name = d[@kAUPresetNameKey];
        if (!is(@kAUPresetTypeKey, TYPE) || !is(@kAUPresetSubtypeKey, SUBTYPE) || !is(@kAUPresetManufacturerKey, MAKER) || ![b isKindOfClass:NSData.class]) return kAudioUnitErr_InvalidPropertyValue;
        if (!synth.load((const uint8_t *)b.bytes, b.length)) return kAudioUnitErr_InvalidPropertyValue;
        for (int i = 0; i < PARAMS; i++) shown[i] = synth.param[i].load();
        if ([name isKindOfClass:NSString.class]) name_preset(-1, (__bridge CFStringRef)name);
        for (int i = 0; i < PARAMS; i++) tell(i, kAudioUnitEvent_ParameterValueChange);
        return noErr;
    }
    void name_preset(SInt32 n, CFStringRef s) { CFStringRef old = preset.presetName; preset = {n, (CFStringRef)CFRetain(s ? s : CFSTR("Untitled"))}; CFRelease(old); changed(kAudioUnitProperty_PresentPreset, kAudioUnitScope_Global); }

    AudioStreamBasicDescription format() const { return {rate, kAudioFormatLinearPCM, kAudioFormatFlagsNativeFloatPacked | kAudioFormatFlagIsNonInterleaved, 4, 1, 4, channels, 32, 0}; }

    // ---- sound
    void note(UInt32 at, bool on, int channel, int n, int velocity) {
        if (notes.size() < 512) notes.push_back({(int)at, on, (uint8_t)channel, (uint8_t)n, (uint8_t)velocity});
        held[channel][n] = on;
    }
    OSStatus event(UInt32 status, UInt32 d1, UInt32 d2, UInt32 at) {
        int kind = status & 0xf0, ch = status & 15, a = d1 & 127, b = d2 & 127;
        std::lock_guard<std::mutex> g(queue);
        if (kind == 0x90 || kind == 0x80) note(at, kind == 0x90 && b, ch, a, kind == 0x90 ? b : 0);
        else if (kind == 0xb0 && (a == 120 || a == 123)) { for (int n = 0; n < 128; n++) if (held[ch][n]) note(at, false, ch, n, 0); }
        else if (kind == 0xb0) if (moves.size() < 512) moves.push_back({at, CONTROLLER+a, b/127.});
        return noErr;
    }
    void render(const AudioTimeStamp *time, UInt32 n, float *out) {
        { std::lock_guard<std::mutex> g(queue); now.swap(notes); turn.swap(moves); }
        for (auto &e : now) e.at = std::min<int>(e.at, n-1);
        std::stable_sort(now.begin(), now.end(), [](auto &a, auto &b) { return a.at < b.at; });
        Transport t;
        Boolean playing = false; double beat = 0, tempo = 0;
        if (host.transportStateProc && host.transportStateProc(host.hostUserData, &playing, nullptr, nullptr, nullptr, nullptr, nullptr) == noErr) t.playing = playing;
        if (host.beatAndTempoProc && host.beatAndTempoProc(host.hostUserData, &beat, &tempo) == noErr) { t.valid = true; t.ppq = beat; if (tempo > 1) t.tempo = tempo; }
        const bool stopping = synth.stopping(t);
        enum { CHUNK = 64 };                             // as in the VST3 plugin: automation moves in steps this long
        alignas(MIDIPacketList) Byte room[16384]; auto *list = (MIDIPacketList *)room; MIDIPacket *p = MIDIPacketListInit(list);
        size_t first = 0;
        for (UInt32 at = 0; at < n; at += CHUNK) {
            UInt32 len = std::min<UInt32>(CHUNK, n-at), last = (UInt32)first;
            for (auto &m : turn) if ((m.at >= at || !at) && (m.at < at+len || at+len == n)) {
                if (m.id < CONTROLLER) set(m.id, m.v);
                else if (int k = synth.controller(m.id-CONTROLLER, m.v, stopping); k >= 0) { shown[k] = m.v; tell(k, kAudioUnitEvent_ParameterValueChange); }                   // as Apple's own units do
            }
            while (last < now.size() && now[last].at < (int)(at+len)) now[last++].at -= (int)at;
            synth.process(out+at, (int)len, t, now.data()+first, (int)(last-first));
            first = last;
            if (t.playing) t.ppq += len*t.tempo/60/rate;
            if (midi.midiOutputCallback) for (auto &e : synth.played) if (p) {
                Byte b[3] = {(Byte)((e.on ? 0x90 : 0x80) | e.channel), e.note, e.velocity};
                p = MIDIPacketListAdd(list, sizeof room, p, at+e.at, 3, b);
            }
        }
        if (midi.midiOutputCallback && list->numPackets) midi.midiOutputCallback(midi.userData, time, 0, list);
        now.clear(); turn.clear();                       // they keep their room, so nothing is allocated here
    }
};

struct Instance { AudioComponentPlugInInterface calls; std::shared_ptr<Unit> unit; };                 // the host sees the first part
static Unit &of(void *self) { return *((Instance *)self)->unit; }

static OSStatus au_open(void *self, AudioComponentInstance au) { auto *i = (Instance *)self; i->unit = std::make_shared<Unit>(); i->unit->au = au; return noErr; }
static OSStatus au_close(void *self) { auto *i = (Instance *)self; if (i->unit) { i->unit->au = nullptr; i->unit->host = {}; } delete i; return noErr; }

static OSStatus au_initialize(void *self) {
    Unit &u = of(self);
    for (auto &s : u.spare) s.assign(u.longest, 0);
    u.synth.setRate(u.rate); u.ready = true;
    return noErr;
}
static OSStatus au_uninitialize(void *self) { of(self).ready = false; return noErr; }
static OSStatus au_reset(void *self, AudioUnitScope, AudioUnitElement) {
    Unit &u = of(self);
    { std::lock_guard<std::mutex> g(u.queue); u.notes.clear(); u.moves.clear(); memset(u.held, 0, sizeof u.held); }
    u.synth.setRate(u.rate);
    return noErr;
}

// ---- properties
static OSStatus au_info(void *self, AudioUnitPropertyID id, AudioUnitScope scope, AudioUnitElement element, UInt32 *size, Boolean *writable) {
    Unit &u = of(self);
    bool global = scope == kAudioUnitScope_Global, output = scope == kAudioUnitScope_Output;
    UInt32 n = 0; Boolean w = false;
    auto parameter = [&] { return element < PARAMS; };
    switch (id) {
    case kAudioUnitProperty_StreamFormat:
        if (!global && !output) return kAudioUnitErr_InvalidScope;
        if (element) return kAudioUnitErr_InvalidElement;
        n = sizeof(AudioStreamBasicDescription); w = true; break;
    case kAudioUnitProperty_SampleRate:
        if (!global && !output) return kAudioUnitErr_InvalidScope;
        if (element) return kAudioUnitErr_InvalidElement;
        n = sizeof(Float64); w = true; break;
    case kAudioUnitProperty_ElementCount: n = sizeof(UInt32); break;
    case kAudioUnitProperty_ParameterList: n = global ? PARAMS*sizeof(AudioUnitParameterID) : 0; break;
    case kAudioUnitProperty_ParameterInfo:
        if (!global) return kAudioUnitErr_InvalidScope;
        if (!parameter()) return kAudioUnitErr_InvalidParameter;
        n = sizeof(AudioUnitParameterInfo); break;
    case kAudioUnitProperty_ParameterValueStrings:
        if (!global) return kAudioUnitErr_InvalidScope;
        if (element != WAVEFORM && element != PATTERN_NO) return kAudioUnitErr_InvalidProperty;
        n = sizeof(CFArrayRef); break;
    default:
        if (!global) return kAudioUnitErr_InvalidScope;
        switch (id) {
        case kAudioUnitProperty_ClassInfo: n = sizeof(CFPropertyListRef); w = true; break;
        case kAudioUnitProperty_PresentPreset: n = sizeof(AUPreset); w = true; break;
        case kAudioUnitProperty_Latency: case kAudioUnitProperty_TailTime: n = sizeof(Float64); break;
        case kAudioUnitProperty_SupportedNumChannels: n = 2*sizeof(AUChannelInfo); break;
        case kAudioUnitProperty_MaximumFramesPerSlice: n = sizeof(UInt32); w = true; break;
        case kAudioUnitProperty_LastRenderError: n = sizeof(OSStatus); break;
        case kAudioUnitProperty_HostCallbacks: n = sizeof(HostCallbackInfo); w = true; break;
        case kAudioUnitProperty_CocoaUI: n = sizeof(AudioUnitCocoaViewInfo); break;
        case kAudioUnitProperty_MIDIOutputCallbackInfo: n = sizeof(CFArrayRef); break;
        case kAudioUnitProperty_MIDIOutputCallback: n = sizeof(AUMIDIOutputCallbackStruct); w = true; break;
        case kMusicDeviceProperty_InstrumentCount: n = sizeof(UInt32); break;
        case PANEL_PROPERTY: n = sizeof(void *); break;
        default: return kAudioUnitErr_InvalidProperty;
        }
    }
    (void)u;
    if (size) *size = n;
    if (writable) *writable = w;
    return noErr;
}

static void describe(int id, AudioUnitParameterInfo &p) {
    memset(&p, 0, sizeof p);
    snprintf(p.name, sizeof p.name, "%s", PARAM_NAMES[id]);
    p.cfNameString = CFStringCreateWithCString(nullptr, PARAM_NAMES[id], kCFStringEncodingUTF8);
    p.flags = kAudioUnitParameterFlag_IsReadable | kAudioUnitParameterFlag_IsWritable | kAudioUnitParameterFlag_HasCFNameString | kAudioUnitParameterFlag_CFNameRelease;
    p.unit = id == TUNE ? kAudioUnitParameterUnit_RelativeSemiTones : id == WAVEFORM || id == PATTERN_NO ? kAudioUnitParameterUnit_Indexed : kAudioUnitParameterUnit_Percent;
    if (id != WAVEFORM && id != PATTERN_NO) p.flags |= kAudioUnitParameterFlag_IsHighResolution;
    p.minValue = (float)param_plain(id, 0); p.maxValue = (float)param_plain(id, 1); p.defaultValue = (float)param_plain(id, PARAM_DEFAULTS[id]);
}

static OSStatus au_get(void *self, AudioUnitPropertyID id, AudioUnitScope scope, AudioUnitElement element, void *out, UInt32 *size) {
    Unit &u = of(self);
    UInt32 n; Boolean w;
    if (OSStatus e = au_info(self, id, scope, element, &n, &w)) return e;
    if (!size) return kAudio_ParamError;
    if (!out) { *size = n; return noErr; }
    if (*size < n) return kAudioUnitErr_InvalidPropertyValue;
    *size = n;
    switch (id) {
    case kAudioUnitProperty_StreamFormat: *(AudioStreamBasicDescription *)out = u.format(); break;
    case kAudioUnitProperty_SampleRate: *(Float64 *)out = u.rate; break;
    case kAudioUnitProperty_ElementCount: *(UInt32 *)out = scope == kAudioUnitScope_Global || scope == kAudioUnitScope_Output; break;
    case kAudioUnitProperty_ParameterList: for (UInt32 i = 0; i < n/sizeof(AudioUnitParameterID); i++) ((AudioUnitParameterID *)out)[i] = i; break;
    case kAudioUnitProperty_ParameterInfo: describe((int)element, *(AudioUnitParameterInfo *)out); break;
    case kAudioUnitProperty_ParameterValueStrings: {
        NSMutableArray *a = [NSMutableArray array];
        for (int i = 0, k = element == WAVEFORM ? 2 : 64; i < k; i++) { char t[32]; param_text((int)element, param_normal((int)element, i), t, sizeof t); [a addObject:@(t)]; }
        *(CFArrayRef *)out = (CFArrayRef)CFBridgingRetain(a); break; }
    case kAudioUnitProperty_ClassInfo: *(CFPropertyListRef *)out = u.state(); break;
    case kAudioUnitProperty_PresentPreset: *(AUPreset *)out = u.preset; CFRetain(u.preset.presetName); break;
    case kAudioUnitProperty_Latency: *(Float64 *)out = u.synth.latency()/u.rate; break;
    case kAudioUnitProperty_TailTime: *(Float64 *)out = .5; break;
    case kAudioUnitProperty_SupportedNumChannels: ((AUChannelInfo *)out)[0] = {0, 1}; ((AUChannelInfo *)out)[1] = {0, 2}; break;
    case kAudioUnitProperty_MaximumFramesPerSlice: *(UInt32 *)out = u.longest; break;
    case kAudioUnitProperty_LastRenderError: *(OSStatus *)out = u.last_error; u.last_error = noErr; break;
    case kAudioUnitProperty_HostCallbacks: *(HostCallbackInfo *)out = u.host; break;
    case kAudioUnitProperty_CocoaUI: {
        auto *v = (AudioUnitCocoaViewInfo *)out;
        v->mCocoaAUViewBundleLocation = (CFURLRef)CFBridgingRetain([NSBundle bundleForClass:NSClassFromString(@AU_VIEW_NAME)].bundleURL);
        v->mCocoaAUViewClass[0] = (CFStringRef)CFRetain(CFSTR(AU_VIEW_NAME)); break; }
    case kAudioUnitProperty_MIDIOutputCallbackInfo: *(CFArrayRef *)out = (CFArrayRef)CFBridgingRetain(@[@"MIDI Out"]); break;
    case kAudioUnitProperty_MIDIOutputCallback: *(AUMIDIOutputCallbackStruct *)out = u.midi; break;
    case kMusicDeviceProperty_InstrumentCount: *(UInt32 *)out = 0; break;
    case PANEL_PROPERTY: *(void **)out = &u; break;
    }
    return noErr;
}

static OSStatus au_put(void *self, AudioUnitPropertyID id, AudioUnitScope scope, AudioUnitElement element, const void *in, UInt32 size) {
    Unit &u = of(self);
    UInt32 n; Boolean w;
    if (OSStatus e = au_info(self, id, scope, element, &n, &w)) return e;
    if (!w) return kAudioUnitErr_PropertyNotWritable;
    if (id == kAudioUnitProperty_HostCallbacks || id == kAudioUnitProperty_MIDIOutputCallback) {      // null or short: the rest is empty
        void *to = id == kAudioUnitProperty_HostCallbacks ? (void *)&u.host : &u.midi;
        memset(to, 0, n); if (in) memcpy(to, in, std::min(n, size));
        return noErr;
    }
    if (!in || size < n) return kAudioUnitErr_InvalidPropertyValue;
    switch (id) {
    case kAudioUnitProperty_StreamFormat: case kAudioUnitProperty_SampleRate: {
        double rate; UInt32 channels = u.channels;
        if (id == kAudioUnitProperty_SampleRate) rate = *(const Float64 *)in;
        else {
            auto &f = *(const AudioStreamBasicDescription *)in;
            if (f.mFormatID != kAudioFormatLinearPCM || f.mBitsPerChannel != 32 || f.mFramesPerPacket != 1 || f.mBytesPerFrame != 4 || !(f.mFormatFlags & kAudioFormatFlagIsFloat) ||
                !(f.mFormatFlags & kAudioFormatFlagIsNonInterleaved) || (f.mFormatFlags & kAudioFormatFlagIsBigEndian) || f.mChannelsPerFrame < 1 || f.mChannelsPerFrame > 2) return kAudioUnitErr_FormatNotSupported;
            rate = f.mSampleRate; channels = f.mChannelsPerFrame;
        }
        if (!(rate >= 8000 && rate <= 1536000)) return kAudioUnitErr_FormatNotSupported;
        if (rate == u.rate && channels == u.channels) return noErr;
        if (u.ready) return kAudioUnitErr_Initialized;
        bool faster = rate != u.rate;
        u.rate = rate; u.channels = channels;
        if (faster) u.synth.setRate(rate);
        u.changed(kAudioUnitProperty_StreamFormat, scope);
        if (faster) { u.changed(kAudioUnitProperty_SampleRate, scope); u.changed(kAudioUnitProperty_Latency, kAudioUnitScope_Global); }
        return noErr; }
    case kAudioUnitProperty_MaximumFramesPerSlice:
        if (*(const UInt32 *)in == u.longest) return noErr;
        if (u.ready) return kAudioUnitErr_Initialized;
        if (!*(const UInt32 *)in || *(const UInt32 *)in > 1 << 20) return kAudioUnitErr_InvalidPropertyValue;
        u.longest = *(const UInt32 *)in; u.changed(id, scope);
        return noErr;
    case kAudioUnitProperty_ClassInfo: return u.restore(*(const CFPropertyListRef *)in);
    case kAudioUnitProperty_PresentPreset: {
        auto &p = *(const AUPreset *)in;
        if (p.presetNumber >= 0) return kAudioUnitErr_InvalidPropertyValue;                         // there are no built-in presets
        u.name_preset(p.presetNumber, p.presetName);
        return noErr; }
    }
    return kAudioUnitErr_InvalidProperty;
}

static OSStatus au_listen(void *self, AudioUnitPropertyID id, AudioUnitPropertyListenerProc proc, void *user) { of(self).listeners.push_back({id, proc, user}); return noErr; }
static OSStatus au_unlisten_all(void *self, AudioUnitPropertyID id, AudioUnitPropertyListenerProc proc) { std::erase_if(of(self).listeners, [&](auto &l) { return l.id == id && l.proc == proc; }); return noErr; }
static OSStatus au_unlisten(void *self, AudioUnitPropertyID id, AudioUnitPropertyListenerProc proc, void *user) { std::erase_if(of(self).listeners, [&](auto &l) { return l.id == id && l.proc == proc && l.user == user; }); return noErr; }
static OSStatus au_notify(void *self, AURenderCallback proc, void *user) { of(self).notifies.push_back({proc, user}); return noErr; }
static OSStatus au_unnotify(void *self, AURenderCallback proc, void *user) { std::erase_if(of(self).notifies, [&](auto &l) { return l.proc == proc && l.user == user; }); return noErr; }

// ---- parameters: semitones, percent and numbers outside, 0 to 1 inside
static OSStatus wrong(AudioUnitParameterID id, AudioUnitScope scope, AudioUnitElement element) {
    return scope != kAudioUnitScope_Global ? kAudioUnitErr_InvalidScope : element ? kAudioUnitErr_InvalidElement : id >= PARAMS ? kAudioUnitErr_InvalidParameter : noErr;
}
static OSStatus au_get_parameter(void *self, AudioUnitParameterID id, AudioUnitScope scope, AudioUnitElement element, AudioUnitParameterValue *v) {
    if (OSStatus e = wrong(id, scope, element)) return e;
    if (!v) return kAudio_ParamError;
    *v = (float)param_plain((int)id, of(self).shown[id]);
    return noErr;
}
static OSStatus au_set_parameter(void *self, AudioUnitParameterID id, AudioUnitScope scope, AudioUnitElement element, AudioUnitParameterValue v, UInt32) {
    if (OSStatus e = wrong(id, scope, element)) return e;
    if (!std::isfinite(v)) return kAudioUnitErr_InvalidParameterValue;
    of(self).set((int)id, param_normal((int)id, v));
    return noErr;
}
static OSStatus au_schedule(void *self, const AudioUnitParameterEvent *e, UInt32 n) {
    Unit &u = of(self);
    std::lock_guard<std::mutex> g(u.queue);
    for (UInt32 i = 0; i < n; i++) {
        if (OSStatus x = wrong(e[i].parameter, e[i].scope, e[i].element)) return x;
        bool now = e[i].eventType == kParameterEvent_Immediate;
        if (u.moves.size() < 512) u.moves.push_back({now ? e[i].eventValues.immediate.bufferOffset : (UInt32)std::max<SInt32>(0, e[i].eventValues.ramp.startBufferOffset), (int)e[i].parameter,
                                                    param_normal((int)e[i].parameter, now ? e[i].eventValues.immediate.value : e[i].eventValues.ramp.endValue)});
    }
    return noErr;
}

// ---- sound and MIDI
static OSStatus au_render(void *self, AudioUnitRenderActionFlags *flags, const AudioTimeStamp *time, UInt32 bus, UInt32 n, AudioBufferList *io) {
    Unit &u = of(self);
    auto fail = [&](OSStatus e) { u.last_error = e; return e; };
    if (!u.ready) return fail(kAudioUnitErr_Uninitialized);
    if (bus) return fail(kAudioUnitErr_InvalidElement);
    if (!io || !time) return kAudio_ParamError;
    if (n > u.longest) return fail(kAudioUnitErr_TooManyFramesToProcess);
    if (io->mNumberBuffers != u.channels) return fail(kAudioUnitErr_FormatNotSupported);
    AudioUnitRenderActionFlags f = flags ? *flags : 0;
    auto call = [&](AudioUnitRenderActionFlags when) { for (auto &c : u.notifies) { AudioUnitRenderActionFlags g = f | when; c.proc(c.user, &g, time, bus, n, io); } };
    call(kAudioUnitRenderAction_PreRender);
    for (UInt32 c = 0; c < u.channels; c++) { auto &b = io->mBuffers[c]; if (!b.mData) b.mData = u.spare[c].data(); b.mNumberChannels = 1; b.mDataByteSize = n*4; }
    if (n) {
        u.render(time, n, (float *)io->mBuffers[0].mData);
        if (u.channels > 1) memcpy(io->mBuffers[1].mData, io->mBuffers[0].mData, n*4);
    }
    if (flags) *flags &= ~kAudioUnitRenderAction_OutputIsSilence;
    call(kAudioUnitRenderAction_PostRender);
    return noErr;
}
static OSStatus au_midi_event(void *self, UInt32 status, UInt32 d1, UInt32 d2, UInt32 at) { return of(self).event(status, d1, d2, at); }
static OSStatus au_sysex(void *, const UInt8 *, UInt32) { return noErr; }
static OSStatus au_start_note(void *self, MusicDeviceInstrumentID, MusicDeviceGroupID group, NoteInstanceID *id, UInt32 at, const MusicDeviceNoteParams *p) {
    if (!p) return kAudio_ParamError;
    int note = std::clamp((int)std::lround(p->mPitch), 0, 127);
    if (id) *id = note;
    return of(self).event(0x90 | (group & 15), note, std::clamp((int)std::lround(p->mVelocity), 0, 127), at);
}
static OSStatus au_stop_note(void *self, MusicDeviceGroupID group, NoteInstanceID id, UInt32 at) { return of(self).event(0x80 | (group & 15), id & 127, 0, at); }

static AudioComponentMethod au_lookup(SInt16 what) {
#define CALL(n, f) case n: return (AudioComponentMethod)f
    switch (what) {
    CALL(kAudioUnitInitializeSelect, au_initialize); CALL(kAudioUnitUninitializeSelect, au_uninitialize); CALL(kAudioUnitResetSelect, au_reset);
    CALL(kAudioUnitGetPropertyInfoSelect, au_info); CALL(kAudioUnitGetPropertySelect, au_get); CALL(kAudioUnitSetPropertySelect, au_put);
    CALL(kAudioUnitAddPropertyListenerSelect, au_listen); CALL(kAudioUnitRemovePropertyListenerSelect, au_unlisten_all); CALL(kAudioUnitRemovePropertyListenerWithUserDataSelect, au_unlisten);
    CALL(kAudioUnitAddRenderNotifySelect, au_notify); CALL(kAudioUnitRemoveRenderNotifySelect, au_unnotify);
    CALL(kAudioUnitGetParameterSelect, au_get_parameter); CALL(kAudioUnitSetParameterSelect, au_set_parameter); CALL(kAudioUnitScheduleParametersSelect, au_schedule);
    CALL(kAudioUnitRenderSelect, au_render); CALL(kMusicDeviceMIDIEventSelect, au_midi_event); CALL(kMusicDeviceSysExSelect, au_sysex);
    CALL(kMusicDeviceStartNoteSelect, au_start_note); CALL(kMusicDeviceStopNoteSelect, au_stop_note);
    }
    return nullptr;
}

extern "C" __attribute__((visibility("default"))) void *paraSynthOneFactory(const AudioComponentDescription *) { return new Instance{{au_open, au_close, au_lookup, nullptr}, nullptr}; }

// ---- the panel: the host asks this class for it
@interface AU_VIEW : NSObject <AUCocoaUIBase>
@end
@implementation AU_VIEW
- (unsigned)interfaceVersion { return 0; }
- (NSString *)description { return @"paraSynth One"; }
- (NSView *)uiViewForAudioUnit:(AudioUnit)au withSize:(NSSize)size {
    Unit *u = nullptr; UInt32 n = sizeof u;
    if (AudioUnitGetProperty(au, PANEL_PROPERTY, kAudioUnitScope_Global, 0, &u, &n) != noErr || !u) return nil;
    return make_panel_view(u->shared_from_this(), panel_opening_size());
}
@end
