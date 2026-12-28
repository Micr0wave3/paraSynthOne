// Tests the finished Mac plugins: host_mac <paraSynth One.vst3> <folder for the panel's pictures>. The Audio Unit must be installed. Its windows stay hidden.
#import <AudioToolbox/AudioToolbox.h>
#import <AudioUnit/AUCocoaUIView.h>
#import <Cocoa/Cocoa.h>
#import <CoreMIDI/CoreMIDI.h>
#include "rack.h"

static void pump(double s) { [NSRunLoop.mainRunLoop runUntilDate:[NSDate dateWithTimeIntervalSinceNow:s]]; }

struct Hands {                                           // works a panel in a hidden window as a mouse would
    NSWindow *w; NSView *v;
    explicit Hands(NSSize s) { w = [[NSWindow alloc] initWithContentRect:NSMakeRect(0, 0, s.width, s.height) styleMask:NSWindowStyleMaskBorderless backing:NSBackingStoreBuffered defer:NO]; w.releasedWhenClosed = NO; }
    NSPoint at(float x, float y) { double k = v.bounds.size.width/PANEL_W; return [v convertPoint:NSMakePoint(x*k, y*k) toView:nil]; }
    NSEvent *event(NSEventType t, float x, float y, int clicks = 1, NSEventModifierFlags m = 0) { return [NSEvent mouseEventWithType:t location:at(x, y) modifierFlags:m timestamp:0 windowNumber:w.windowNumber context:nil eventNumber:0 clickCount:clicks pressure:1]; }
    void down(float x, float y, int clicks = 1) { [v mouseDown:event(NSEventTypeLeftMouseDown, x, y, clicks)]; }
    void move(float x, float y) { [v mouseDragged:event(NSEventTypeLeftMouseDragged, x, y)]; }
    void up(float x, float y) { [v mouseUp:event(NSEventTypeLeftMouseUp, x, y)]; }
    void right(float x, float y, bool control = false) { if (control) [v mouseDown:event(NSEventTypeLeftMouseDown, x, y, 1, NSEventModifierFlagControl)]; else [v rightMouseDown:event(NSEventTypeRightMouseDown, x, y)]; }
    bool save(const std::string &path) {
        NSBitmapImageRep *b = [v bitmapImageRepForCachingDisplayInRect:v.bounds];
        [v cacheDisplayInRect:v.bounds toBitmapImageRep:b];
        return b && [[b representationUsingType:NSBitmapImageFileTypePNG properties:@{}] writeToFile:@(path.c_str()) atomically:NO];
    }
};
static Spot key_at(int k) { return {KEY_AT[k].x+3, KEY_AT[k].y+4}; }

struct AU {                                              // the Audio Unit and a song for it
    AudioUnit u = nullptr; double rate, ppq = 0, tempo = 125; bool playing = false; int64_t pos = 0; UInt32 ch;
    std::vector<float> out; struct Out { int64_t at; Byte b[3]; }; std::vector<Out> played;
    int begins = 0, values = 0, ends = 0, dirty = 0; AudioUnitParameterID last = 99; AUEventListenerRef ear = nullptr;
    static OSStatus beat(void *me, Float64 *b, Float64 *t) { auto *a = (AU *)me; if (b) *b = a->ppq; if (t) *t = a->tempo; return noErr; }
    static OSStatus moving(void *me, Boolean *p, Boolean *c, Float64 *s, Boolean *cyc, Float64 *, Float64 *) { auto *a = (AU *)me; if (p) *p = a->playing; if (c) *c = false; if (s) *s = 0; if (cyc) *cyc = false; return noErr; }
    static OSStatus heard(void *me, const AudioTimeStamp *, UInt32, const MIDIPacketList *l) {
        auto *a = (AU *)me; const MIDIPacket *p = &l->packet[0];
        for (UInt32 i = 0; i < l->numPackets; i++, p = MIDIPacketNext(p)) {      // notes at the same moment share a packet
            CHECK(p->length && p->length%3 == 0);
            for (int k = 0; k+2 < p->length; k += 3) { CHECK(p->data[k] >= 0x80 && p->data[k] < 0xa0); a->played.push_back({a->pos+(int64_t)p->timeStamp, {p->data[k], p->data[k+1], p->data[k+2]}}); }
        }
        return noErr;
    }
    static void event(void *me, void *, const AudioUnitEvent *e, UInt64, AudioUnitParameterValue) {
        auto *a = (AU *)me;
        if (e->mEventType == kAudioUnitEvent_PropertyChange) { a->dirty++; return; }
        a->last = e->mArgument.mParameter.mParameterID;
        (e->mEventType == kAudioUnitEvent_BeginParameterChangeGesture ? a->begins : e->mEventType == kAudioUnitEvent_EndParameterChangeGesture ? a->ends : a->values)++;
    }
    AU(double r = 48000, UInt32 channels = 2) : rate(r), ch(channels) {
        AudioComponentDescription d{'aumu', 'pSo1', 'Mcrw', 0, 0}; AudioComponent c = AudioComponentFindNext(nullptr, &d); CHECK(c);
        if (!c) { puts("the Audio Unit is not installed"); exit(1); }
        CHECK(AudioComponentInstanceNew(c, &u) == noErr);
        AudioStreamBasicDescription f{r, kAudioFormatLinearPCM, kAudioFormatFlagsNativeFloatPacked | kAudioFormatFlagIsNonInterleaved, 4, 1, 4, ch, 32, 0};
        CHECK(AudioUnitSetProperty(u, kAudioUnitProperty_StreamFormat, kAudioUnitScope_Output, 0, &f, sizeof f) == noErr);
        HostCallbackInfo h{this, beat, nullptr, moving, nullptr}; CHECK(AudioUnitSetProperty(u, kAudioUnitProperty_HostCallbacks, kAudioUnitScope_Global, 0, &h, sizeof h) == noErr);
        AUMIDIOutputCallbackStruct m{heard, this}; CHECK(AudioUnitSetProperty(u, kAudioUnitProperty_MIDIOutputCallback, kAudioUnitScope_Global, 0, &m, sizeof m) == noErr);
        CHECK(AudioUnitInitialize(u) == noErr);
        CHECK(AUEventListenerCreate(event, this, CFRunLoopGetMain(), kCFRunLoopDefaultMode, .005f, .005f, &ear) == noErr);
        for (int i = 0; i < 13; i++) for (auto t : {kAudioUnitEvent_BeginParameterChangeGesture, kAudioUnitEvent_ParameterValueChange, kAudioUnitEvent_EndParameterChangeGesture}) {
            AudioUnitEvent e{}; e.mEventType = t; e.mArgument.mParameter = {u, (AudioUnitParameterID)i, kAudioUnitScope_Global, 0}; AUEventListenerAddEventType(ear, this, &e); }
        AudioUnitEvent e{}; e.mEventType = kAudioUnitEvent_PropertyChange; e.mArgument.mProperty = {u, kAudioUnitProperty_ClassInfo, kAudioUnitScope_Global, 0}; AUEventListenerAddEventType(ear, this, &e);
    }
    ~AU() { AUListenerDispose(ear); if (u) close(); }
    void close() { AudioUnitUninitialize(u); CHECK(AudioComponentInstanceDispose(u) == noErr); u = nullptr; }
    void run(double sec) {
        struct { AudioBufferList l; AudioBuffer more; } b; float x[2][512];
        for (int64_t left = (int64_t)(sec*rate); left > 0; left -= 512) {
            UInt32 n = (UInt32)min<int64_t>(left, 512); b.l.mNumberBuffers = ch;
            for (UInt32 c = 0; c < ch; c++) b.l.mBuffers[c] = {1, n*4, x[c]};
            AudioTimeStamp t{}; t.mSampleTime = (double)pos; t.mFlags = kAudioTimeStampSampleTimeValid; AudioUnitRenderActionFlags f = 0;
            CHECK(AudioUnitRender(u, &f, &t, 0, n, &b.l) == noErr);
            for (UInt32 i = 0; i < n; i++) { if (!std::isfinite(x[0][i]) || (ch > 1 && x[0][i] != x[1][i])) { CHECK(false); break; } out.push_back(x[0][i]); }
            pos += n; if (playing) ppq += n*tempo/60/rate;
        }
    }
    float peak(size_t from) const { float m = 0; for (size_t i = from; i < out.size(); i++) m = max(m, std::fabs(out[i])); return m; }
    float get(int id) { float v = -99; CHECK(AudioUnitGetParameter(u, id, kAudioUnitScope_Global, 0, &v) == noErr); return v; }
    void set(int id, float v) { CHECK(AudioUnitSetParameter(u, id, kAudioUnitScope_Global, 0, v, 0) == noErr); }
    NSDictionary *state() { CFPropertyListRef p = nullptr; UInt32 n = sizeof p; CHECK(AudioUnitGetProperty(u, kAudioUnitProperty_ClassInfo, kAudioUnitScope_Global, 0, &p, &n) == noErr); return CFBridgingRelease(p); }
    OSStatus restore(NSDictionary *d) { CFPropertyListRef p = (__bridge CFPropertyListRef)d; return AudioUnitSetProperty(u, kAudioUnitProperty_ClassInfo, kAudioUnitScope_Global, 0, &p, sizeof p); }
    NSView *view() {
        AudioUnitCocoaViewInfo i{}; UInt32 n = sizeof i; CHECK(AudioUnitGetProperty(u, kAudioUnitProperty_CocoaUI, kAudioUnitScope_Global, 0, &i, &n) == noErr);
        NSBundle *b = [NSBundle bundleWithURL:CFBridgingRelease(i.mCocoaAUViewBundleLocation)]; CHECK(b);
        Class c = [b classNamed:CFBridgingRelease(i.mCocoaAUViewClass[0])]; CHECK(c && [c conformsToProtocol:@protocol(AUCocoaUIBase)]);
        return [[[c alloc] init] uiViewForAudioUnit:u withSize:NSZeroSize];
    }
    int ons(size_t from = 0) const { int n = 0; for (size_t i = from; i < played.size(); i++) n += (played[i].b[0] & 0xf0) == 0x90; return n; }
};

static void au_checks(const std::string &folder) {
    {   // the pattern runs with the song, on the beat, and goes out as MIDI
        AU a; a.playing = true; a.run(4); printf("Audio Unit: %d notes, peak %.2f\n", a.ons(), a.peak(0));
        CHECK(a.ons() > 24); CHECK(a.peak(0) > .1);
        for (auto &e : a.played) if ((e.b[0] & 0xf0) == 0x90) { double q = e.at/48000.*125/60*4; CHECK(q-std::floor(q+.01) < .01); }
        a.playing = false; a.run(1); size_t o = a.out.size(); a.run(.5); CHECK(a.peak(o) < 1e-5);
    }
    {   // notes, a controller, the saved project
        AU a(44100, 1); a.run(.1); CHECK(MusicDeviceMIDIEvent(a.u, 0x93, 45, 100, 100) == noErr); a.run(.4); CHECK(a.peak(0) > .05);
        CHECK(MusicDeviceMIDIEvent(a.u, 0xb3, 123, 0, 0) == noErr); a.run(.5); size_t o = a.out.size(); a.run(.2); CHECK(a.peak(o) < 1e-4);
        MusicDeviceMIDIEvent(a.u, 0xb0, 74, 127, 0); a.run(.1); CHECK(a.get(1) == 100);
        a.set(1, 62.5f); a.set(0, -3.25f); a.set(11, 1); a.set(12, 17); a.run(.1); NSDictionary *d = a.state();
        AU b; CHECK(b.restore(d) == noErr); printf("restored: cutoff %.7f, tune %.7f, waveform %g, pattern %g\n", b.get(1), b.get(0), b.get(11), b.get(12));
        CHECK(std::fabs(b.get(1)-62.5) < 1e-5 && std::fabs(b.get(0)+3.25) < 1e-5 && b.get(11) == 1 && b.get(12) == 17); CHECK([b.state() isEqual:d]);
        NSMutableDictionary *bad = [d mutableCopy]; bad[@"paraSynthOne"] = [NSData data]; CHECK(b.restore(bad) != noErr); CHECK(b.restore((NSDictionary *)@"no") != noErr);
    }
    __weak NSView *gone;
    @autoreleasepool {
    AU a; NSView *v = a.view(); CHECK(v); if (!v) return;
    gone = v;
    Hands h(v.frame.size); h.v = v; h.w.contentView = [[NSView alloc] initWithFrame:v.frame]; [h.w.contentView addSubview:v];
    auto live = [&](double s) { for (int k = 0; k < 4; k++) { a.run(s/4); pump(.012); } pump(.05); };
    auto press = [&](int k) { Spot p = key_at(k); h.down(p.x, p.y); live(.04); h.up(p.x, p.y); live(.04); };
    live(.1); CHECK(h.save(folder+"/au_panel.png"));
    // cutoff: drag up, then double-click back
    h.down(KNOB_AT[1].x, KNOB_AT[1].y); h.move(KNOB_AT[1].x, KNOB_AT[1].y-10); h.up(KNOB_AT[1].x, KNOB_AT[1].y-10); live(.05);
    CHECK(a.get(1) > 50 && a.get(1) < 70); CHECK(a.begins == 1 && a.ends == 1 && a.values >= 1 && a.last == 1); printf("gestures: %d %d %d\n", a.begins, a.values, a.ends);
    h.down(KNOB_AT[1].x, KNOB_AT[1].y, 2); h.up(KNOB_AT[1].x, KNOB_AT[1].y); CHECK(std::fabs(a.get(1)-35) < 1e-3);
    // a step changes the project; the switch; the host's own automation shows on the panel
    NSDictionary *was = a.state(); int dirty = a.dirty; press(4); CHECK(![a.state() isEqual:was]); CHECK(a.dirty > dirty); press(4); CHECK([a.state() isEqual:was]);
    h.down(SWITCH_AT.x, SWITCH_AT.y); h.up(SWITCH_AT.x, SWITCH_AT.y); CHECK(a.get(11) == 1); a.set(2, 100); live(.1);
    // PATTERN held with either right click, then a step: the Pattern parameter follows
    for (bool control : {false, true}) { Spot p = key_at(18); h.right(p.x, p.y, control); live(.05); press(control ? 0 : 5); h.right(p.x, p.y, control); live(.1); CHECK(a.get(12) == (control ? 0 : 5)); }
    { size_t o = a.out.size(), e = a.played.size(); Spot p = key_at(33); h.down(p.x, p.y); live(.3); CHECK(h.save(folder+"/au_key.png")); h.up(p.x, p.y); live(.1); CHECK(a.peak(o) > .05); CHECK(a.played.size() == e+2 && a.played[e].b[1] == 37); }
    // PLAY before the song only tries the pattern
    press(16); live(.6); press(16); size_t e = a.played.size(); a.playing = true; live(1.7); CHECK(a.ons(e) > 8); CHECK(h.save(folder+"/au_play.png")); a.playing = false; live(.6);
    // no audio at all: the panel still answers
    { was = a.state(); pump(.4); Spot p = key_at(9); h.down(p.x, p.y); pump(.12); h.up(p.x, p.y); pump(.12); CHECK(![a.state() isEqual:was]); }
    // MIDI learn: right-click RESONANCE, move controller 21; the host hears of it
    { was = a.state(); h.right(KNOB_AT[2].x, KNOB_AT[2].y); live(.1); CHECK(h.save(folder+"/au_learn.png")); int n = a.values; MusicDeviceMIDIEvent(a.u, 0xb4, 21, 127, 30); live(.1); CHECK(a.get(2) == 100 && a.values > n && a.last == 2); CHECK(![a.state() isEqual:was]); MusicDeviceMIDIEvent(a.u, 0xb4, 71, 0, 0); live(.1); CHECK(a.get(2) == 100); }
    // the host closes the unit first, then the panel
    a.close(); h.down(KNOB_AT[2].x, KNOB_AT[2].y); h.move(KNOB_AT[2].x, KNOB_AT[2].y-5); pump(.1);
    [v removeFromSuperview];
    }
    @autoreleasepool { pump(.05); }
    CHECK(!gone);                                        // nothing keeps the panel, and with it the unit, once both are closed
}

static void vst_checks(const char *path, const std::string &folder) {
    CFURLRef url = CFURLCreateFromFileSystemRepresentation(nullptr, (const UInt8 *)path, strlen(path), true); CFBundleRef b = CFBundleCreate(nullptr, url); CFRelease(url);
    CHECK(b && CFBundleLoadExecutable(b)); if (!b) return;
    auto enter = (bool (*)(CFBundleRef))CFBundleGetFunctionPointerForName(b, CFSTR("bundleEntry")); auto leave = (bool (*)())CFBundleGetFunctionPointerForName(b, CFSTR("bundleExit"));
    auto get = (IPluginFactory * (*)())CFBundleGetFunctionPointerForName(b, CFSTR("GetPluginFactory")); CHECK(enter && leave && get); if (!get) return;
    CHECK(enter(b)); IPluginFactory *f = get();
    IPluginFactory2 *f2 = nullptr; CHECK(f->queryInterface(IPluginFactory2_iid, (void **)&f2) == kResultOk); PClassInfo2 i; CHECK(f2->getClassInfo2(0, &i) == kResultOk); printf("%s %s, %s, %s\n", i.name, i.version, i.subCategories, i.sdkVersion);
    sound_checks(f);
    {
        Rack r(f); @autoreleasepool { IPlugView *v = r.e->createView("editor"); CHECK(v && v->isPlatformTypeSupported("NSView") == kResultTrue);
        ViewRect z; v->getSize(&z); Hands h(NSMakeSize(z.getWidth(), z.getHeight()));
        CHECK(v->attached((__bridge void *)h.w.contentView, "NSView") == kResultOk); h.v = h.w.contentView.subviews.firstObject; CHECK(h.v);
        auto live = [&](double s) { for (int k = 0; k < 4; k++) { r.run(s/4); pump(.012); } pump(.05); };
        auto state = [&]() { Stream s; r.c->getState(&s); return s.d; };
        live(.1);
        h.down(KNOB_AT[1].x, KNOB_AT[1].y); h.move(KNOB_AT[1].x, KNOB_AT[1].y-10); CHECK(r.h.open == 1); h.up(KNOB_AT[1].x, KNOB_AT[1].y-10); CHECK(r.h.open == 0 && r.h.last == 1 && r.h.value > .5 && r.h.value < .7);
        auto was = state(); int dirty = r.h.dirty; Spot p = key_at(4); h.down(p.x, p.y); live(.04); h.up(p.x, p.y); live(.04); CHECK(state() != was); CHECK(r.h.dirty > dirty);
        h.right(KNOB_AT[2].x, KNOB_AT[2].y); live(.1); r.cc(21, 1); CHECK(r.e->getParamNormalized(2) == 1);
        r.playing = true; live(1.7); CHECK(h.save(folder+"/vst_play.png")); CHECK(r.peak(0) > .1);
        ViewRect n(0, 0, 723, 900); CHECK(v->checkSizeConstraint(&n) == kResultTrue); CHECK(std::abs(n.getWidth()*148-n.getHeight()*241) < 241);
        n = ViewRect(0, 0, 723, 444); CHECK(v->onSize(&n) == kResultOk); pump(.05); CHECK(h.save(folder+"/vst_small.png"));
        h.v = nil;                                       // closed with a knob in hand, opened again, many times
        for (int k = 0; k < 20; k++) @autoreleasepool { NSView *w = h.w.contentView.subviews.firstObject; h.v = w; h.down(KNOB_AT[2].x, KNOB_AT[2].y); h.v = nil; w = nil; v->removed(); CHECK(r.h.open == 0); CHECK(!h.w.contentView.subviews.count); CHECK(v->attached((__bridge void *)h.w.contentView, "NSView") == kResultOk); pump(.005); }
        v->removed(); CHECK(v->release() == 0); }                                                   // the pool lets go of the last view, and that of the plugin
        @autoreleasepool { pump(.05); }
    }
    f2->release(); CHECK(leave());
}

int main(int argc, char **argv) {
    if (argc < 3) return 2;
    @autoreleasepool {
        [NSApplication sharedApplication];
        vst_checks(argv[1], argv[2]);
        au_checks(argv[2]);
    }
    printf("host_mac: %d checks, %d failed\n", checks, failed);
    return failed != 0;
}
