// Tests of the instrument without a plugin format around it. test_synth [folder for sound examples]
#include "../src/synth.h"
#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>

static int checks, failed;
static void explain() { puts(""); }
template <class... A> static void explain(const char *f, A... a) { printf(f, a...); puts(""); }
#define CHECK(c, ...) do { checks++; if (!(c)) { failed++; printf("FAILED line %d: %s  ", __LINE__, #c); explain(__VA_ARGS__); } } while (0)

struct Host {                                            // plays a synth the way a host does, block by block
    Synth s; double rate, ppq = 0, tempo = 120; bool playing = false; int block; int64_t pos = 0;
    std::vector<float> out; std::vector<NoteEvent> heard, send;             // times in samples from the start
    Host(double r = 48000, int b = 480) : rate(r), block(b) { s.setRate(r); }
    void run(double seconds) {
        for (int64_t left = (int64_t)(seconds*rate); left > 0; left -= block) {
            int n = (int)std::min<int64_t>(left, block);
            std::vector<NoteEvent> e;
            for (auto &x : send) if (x.at >= pos && x.at < pos+n) { e.push_back(x); e.back().at -= (int)pos; }
            size_t o = out.size(); out.resize(o+n);
            s.process(&out[o], n, {true, playing, ppq, tempo}, e.data(), (int)e.size());
            for (auto x : s.played) { x.at += (int)pos; heard.push_back(x); }
            pos += n;
            if (playing) ppq += n*tempo/60/rate;
        }
    }
    void press(int k) { s.key(k, true); run(.02); s.key(k, false); run(.02); }
    float peak(size_t from) const { float m = 0; for (size_t i = from; i < out.size(); i++) m = std::max(m, std::fabs(out[i])); return m; }
};
enum { K_PLAY = 16, K_REC, K_PATTERN, K_COPY, K_LENGTH, K_SHIFT };

// notes the first pattern plays: step and MIDI note (the demo in firmware/src/seq.c)
static const int DEMO[][2] = {{0, 36}, {1, 36}, {2, 48}, {3, 36}, {5, 39}, {6, 36}, {7, 36}, {8, 34}, {9, 46}, {11, 36}, {12, 43}, {14, 36}, {15, 37}};

static void on_grid(const std::vector<NoteEvent> &h, double start_ppq, double rate, double tempo, int64_t t0, int least, const char *what) {
    int n = 0; double per = tempo/60/rate;
    for (auto &x : h) if (x.on && x.at >= t0) {
        double q = start_ppq+(x.at-t0)*per, step = std::floor(q*4+1e-3), late = (q-step/4)/per/rate*1000;
        int s = (int)step%16; bool ok = false;
        for (auto &d : DEMO) ok |= d[0] == s && d[1] == x.note;
        CHECK(ok, "%s: note %d on step %d", what, x.note, s+1);
        CHECK(late > -.05 && late < .6, "%s: step %d is %.2f ms late", what, s+1, late);
        n++;
    }
    CHECK(n >= least, "%s: only %d notes", what, n);
}

static double pitch(const std::vector<float> &x, size_t from, double rate) {                  // counts the saw's resets, its steepest moments
    float most = 0; double first = 0, last = 0; int n = 0; size_t skip = 0;
    for (size_t i = from; i+1 < x.size(); i++) most = std::max(most, x[i+1]-x[i]);
    for (size_t i = from+1; i+2 < x.size(); i++) {
        float d = x[i+1]-x[i], a = x[i]-x[i-1], b = x[i+2]-x[i+1];
        if (i < skip || d < most*.5f || d < a || d < b) continue;
        double t = i+.5*(a-b)/(a-2*d+b); if (!n) first = t; last = t; n++; skip = i+(size_t)(rate/2000);
    }
    return n < 3 ? 0 : rate*(n-1)/(last-first);
}

static void write(const std::string &path, const Host &h) {
    std::vector<int16_t> d; for (float v : h.out) d.push_back((int16_t)std::lround(std::clamp(v, -1.f, 1.f)*32767));
    uint32_t n = (uint32_t)d.size()*2, r = (uint32_t)h.rate; uint32_t head[11] = {0x46464952, 36+n, 0x45564157, 0x20746d66, 16, 0x00010001, r, r*2, 0x00100002, 0x61746164, n};
    FILE *f = fopen(path.c_str(), "wb"); if (!f) return;
    fwrite(head, 4, 11, f); fwrite(d.data(), 2, d.size(), f); fclose(f);
}

int main(int argc, char **argv) {
    { Host h; h.playing = true; h.run(5); on_grid(h.heard, 0, h.rate, h.tempo, 0, 28, "from the start"); CHECK(h.peak(0) > .1); }
    for (double at : {5.25, 3.1, 129.0, 0.24}) for (int b : {64, 1024}) {        // starting anywhere in the song lands on the right step
        Host h(44100, b); h.tempo = 137; h.ppq = at; h.playing = true; h.run(4); on_grid(h.heard, at, h.rate, h.tempo, 0, 20, "from the middle"); }
    {   // looping two beats: always steps 1 to 8
        Host h; h.playing = true; double per = h.tempo/60/h.rate; int n = 0;
        for (int i = 0; i < 400; i++) { h.run(.01); if (h.ppq >= 2-1e-9) h.ppq -= 2; }
        for (auto &x : h.heard) if (x.on) { double q = std::fmod(x.at*per, 2.); int s = (int)std::floor(q*4+1e-3); bool ok = false; for (auto &d : DEMO) ok |= d[0] == s && d[1] == x.note; CHECK(ok, "loop: note %d on step %d", x.note, s+1); n++; }
        CHECK(n >= 24, "loop: %d notes", n);
    }
    {   // stopping the host stops the pattern and leaves silence
        Host h; h.playing = true; h.run(1); h.playing = false; h.run(1); size_t a = h.out.size(); h.run(.5); CHECK(h.peak(a) < 1e-5, "%g", h.peak(a)); }
    {   // notes on the track win over the pattern, and stay that way in the saved project
        Host h; h.send = {{24000, true, 0, 60, 90}, {36000, false, 0, 60, 0}}; h.playing = true; h.run(3);
        CHECK(std::none_of(h.heard.begin(), h.heard.end(), [](auto &x) { return x.on && x.at > 24100; }));
        auto v = h.s.save(); Host g; CHECK(g.s.load(v.data(), v.size())); g.playing = true; g.run(2); CHECK(g.heard.empty()); CHECK(g.peak(0) < 1e-5);
        g.press(K_PLAY); double q = g.ppq; int64_t t = g.pos; g.heard.clear(); g.run(3); on_grid(g.heard, q, g.rate, g.tempo, t, 14, "after PLAY");
    }
    {   // with REC lit, notes go into the running pattern and it keeps playing: step 5, empty in the demo, on the second time round
        Host h; h.press(K_REC); h.playing = true; h.ppq = 0; int at = (int)h.pos+(int)(48000*2.5); h.send = {{at, true, 0, 41, 80}, {at+3000, false, 0, 41, 0}}; h.run(6.4); int n = 0;
        for (auto &x : h.heard) if (x.on && x.note == 41) n++;
        CHECK(n >= 1, "%d", n); CHECK(h.heard.back().at > h.pos-48000); }
    {   // PLAY with the host stopped uses the synth's own tempo
        Host h; h.press(K_PLAY); h.run(4); int n = 0; for (auto &x : h.heard) n += x.on; CHECK(n >= 24, "%d notes, peak %g", n, h.peak(0)); CHECK(h.s.lights() >> 16 & 1); h.press(K_PLAY); h.run(.1); CHECK(!(h.s.lights() >> 16 & 1)); }
    for (bool awake : {true, false}) {                   // trying a pattern before the song starts, with or without audio running, changes nothing for the song
        Host h; auto press = [&] { if (awake) { h.press(K_PLAY); return; } h.s.key(K_PLAY, true); h.s.idle(.02); h.s.key(K_PLAY, false); h.s.idle(.02); };
        press(); CHECK(h.s.lights() >> 16 & 1); if (awake) h.run(1); press(); h.run(.1); CHECK(!(h.s.lights() >> 16 & 1));
        int64_t t = h.pos; h.playing = true; h.run(5); on_grid(h.heard, 0, h.rate, h.tempo, t, 28, "after trying the pattern"); }
    {   // left running, it goes over to the song
        Host h; h.press(K_PLAY); h.run(1.3); int64_t t = h.pos; h.playing = true; h.run(5); on_grid(h.heard, 0, h.rate, h.tempo, t, 28, "PLAY left lit"); }
    {   // PLAY while the song runs switches the pattern off for the song, and trying it in between doesn't switch it back on
        Host h; h.playing = true; h.run(1); h.press(K_PLAY); h.playing = false; h.run(.1);
        for (int i = 0; i < 2; i++) { int64_t t = h.pos; h.playing = true; h.run(2); CHECK(std::none_of(h.heard.begin(), h.heard.end(), [&](auto &x) { return x.on && x.at >= t; }), "song %d", i+1); h.playing = false; h.run(1); if (!i) { h.press(K_PLAY); h.run(1); h.press(K_PLAY); h.run(.1); } }
        // but leaving it lit does, also in a project saved at that moment
        h.press(K_PLAY); h.run(.5); auto v = h.s.save(); int64_t t = h.pos; h.ppq = 0; h.playing = true; h.run(5); on_grid(h.heard, 0, h.rate, h.tempo, t, 28, "lit again");
        Host g; CHECK(g.s.load(v.data(), v.size())); g.playing = true; g.run(5); on_grid(g.heard, 0, g.rate, g.tempo, 0, 28, "saved while lit"); }
    {   // in tune at every note and rate
        double worst = 0;
        for (double r : {44100., 48000., 96000., 192000.}) for (int note = 24; note <= 72; note += r == 48000 ? 1 : 12) {
            Host h(r); h.s.param[CUTOFF] = 1; h.s.param[RESONANCE] = 0; h.s.param[DRIVE] = 0; h.s.param[ENVMOD] = 0;
            h.send = {{0, true, 0, (uint8_t)note, 80}}; h.run(.9);
            double c = 1200*std::log2(pitch(h.out, (size_t)(r*.15), r)/(440*std::exp2((note-69)/12.))); worst = std::max(worst, std::fabs(c));
            CHECK(std::fabs(c) < 1.5, "note %d at %.0f: %.2f cents", note, r, c);
        }
        printf("worst note %.2f cents off\n", worst);
    }
    for (double r : {44100., 48000., 96000.}) {          // no false tones: whatever isn't a harmonic of a high, bright note
        Host h(r); h.s.param[CUTOFF] = 1; h.s.param[RESONANCE] = .3; h.s.param[ENVMOD] = 0; h.s.param[DRIVE] = .5; h.send = {{0, true, 0, 70, 80}}; h.run(.7);
        const int N = 12000; const float *x = &h.out[(size_t)(r*.2)]; double f0 = 440*std::exp2(1/12.), top = 0, bad = 0, at = 0;
        std::vector<double> w(N); for (int i = 0; i < N; i++) { double p = 2*3.14159265358979*i/N; w[i] = x[i]*(.35875-.48829*std::cos(p)+.14128*std::cos(2*p)-.01168*std::cos(3*p)); }
        for (int k = 20; k*r/N < 16000; k += 1) {
            double c = 2*std::cos(2*3.14159265358979*k/N), a = 0, b = 0; for (double v : w) { double t = v+c*a-b; b = a; a = t; }
            double m = std::sqrt(std::max(0., a*a+b*b-c*a*b)), f = k*r/N, off = std::fabs(f-f0*std::max(1., std::round(f/f0)));
            top = std::max(top, m); if (off > 14*r/N && m > bad) { bad = m; at = f; }
        }
        double d = 20*std::log10(bad/top); printf("false tones at %.0f Hz: %.0f dB at %.0f Hz\n", r, d, at); CHECK(d < -60, "%.1f dB at %.0f Hz", d, at);
    }
    {   // tapping a step, copies don't share anything, projects come back whole
        Host a, b; a.press(4); a.s.param[CUTOFF] = .9; a.s.param[PATTERN_NO] = 0;
        auto va = a.s.save(), vb = b.s.save(); CHECK(va != vb);
        Host c; CHECK(c.s.load(va.data(), va.size())); CHECK(c.s.save() == va); CHECK(std::fabs(c.s.param[CUTOFF]-.9) < 1e-6);
        c.run(.05); CHECK(c.s.lights() >> 4 & 1);
        CHECK(!c.s.load(va.data(), va.size()/2)); va[0] = 'x'; CHECK(!c.s.load(va.data(), va.size()));
        a.s.param[PATTERN_NO] = 17/63.; a.run(.05); CHECK(a.s.pattern() == 17); CHECK(!(a.s.lights() & 0xffff));
        a.s.key(K_PATTERN, true); a.run(.02); a.press(2); a.s.key(K_PATTERN, false); a.run(.02); CHECK(a.s.pattern() == 18, "%d", a.s.pattern());
    }
    {   // controllers: five are linked from the start, others learn, and a controller moves one knob only
        Host h; Synth &s = h.s; CHECK(s.controller(74, 1, false) == CUTOFF && s.param[CUTOFF] == 1); CHECK(s.controller(21, .5, false) == -1);
        uint32_t e = s.edits(); s.learn(RESONANCE); CHECK(s.learning() == RESONANCE); CHECK(s.controller(123, 0, false) == -1); CHECK(s.learning() == RESONANCE && s.edits() == e);           // 120 and up are no knobs
        CHECK(s.controller(21, .25, false) == RESONANCE && s.param[RESONANCE] == .25 && s.learning() == -1 && s.cc_of(RESONANCE) == 21 && s.edits() != e); CHECK(s.controller(71, 1, false) == -1);
        s.learn(DRIVE); CHECK(s.controller(74, .5, false) == DRIVE); CHECK(s.cc_of(CUTOFF) == -1 && s.param[CUTOFF] == 1);
        s.learn(TUNE); s.learn(-1); CHECK(s.controller(30, 0, false) == -1);
        s.forget(DRIVE); CHECK(s.cc_of(DRIVE) == -1 && s.controller(74, 0, false) == -1 && s.param[DRIVE] == .5);
        h.run(.1); auto v = s.save(); Host g; CHECK(g.s.load(v.data(), v.size())); CHECK(g.s.save() == v); CHECK(g.s.cc_of(RESONANCE) == 21 && g.s.cc_of(CUTOFF) == -1 && g.s.cc_of(VOLUME) == 7);
        CHECK(g.s.load(v.data(), 2368)); CHECK(g.s.cc_of(CUTOFF) == 74 && g.s.cc_of(RESONANCE) == 71 && g.s.cc_of(TUNE) == -1);                       // a project from before links could be changed
        v[2368+CUTOFF] = 200; v[2368+DRIVE] = 21; CHECK(g.s.load(v.data(), v.size())); CHECK(g.s.cc_of(CUTOFF) == -1 && g.s.cc_of(RESONANCE) == 21 && g.s.cc_of(DRIVE) == -1);        // damaged
    }
    {   // the panel works while the host sends no audio
        Synth s; s.key(3, true); s.idle(.02); s.key(3, false); s.idle(.02); uint8_t fb[512]; s.display(fb); int n = 0; for (uint8_t x : fb) n += x != 0; CHECK(n > 40); CHECK(!(s.lights() >> 3 & 1)); }
    {   // anything goes: random knobs, keys, notes, jumps, rates, block sizes, damaged projects
        srand(1); float top = 0;
        for (int round = 0; round < 24; round++) {
            static const double rates[] = {22050, 44100, 48000, 88200, 96000, 192000};
            Host h(rates[round%6], 1+rand()%900); h.playing = rand()%4;
            for (int i = 0; i < 60; i++) {
                h.s.param[rand()%PARAMS] = rand()%3 ? rand()/(double)RAND_MAX : rand()%2;
                if (rand()%4 == 0) h.s.learn(rand()%(PARAMS+1)-1); if (rand()%3 == 0) h.s.controller(rand()%128, rand()%128/127., false);
                h.s.key(rand()%KEYS, rand()%2); if (rand()%3 == 0) h.s.turn(rand()%9-4);
                if (rand()%6 == 0) h.ppq = rand()%4000/16.; if (rand()%8 == 0) h.playing = !h.playing; if (rand()%5 == 0) h.tempo = 20+rand()%400;
                if (rand()%4 == 0) h.send.push_back({(int)h.pos+rand()%500, rand()%3 != 0, (uint8_t)(rand()%16), (uint8_t)(rand()%128), (uint8_t)(rand()%128)});
                if (rand()%20 == 0) { auto v = h.s.save(); for (int k = 0; k < 40; k++) v[60+rand()%(v.size()-60)] = (uint8_t)rand(); h.s.load(v.data(), v.size()); }
                h.run(.04);
                uint8_t fb[512]; h.s.display(fb);
            }
            bool fine = true; for (float v : h.out) fine &= std::isfinite(v); CHECK(fine, "round %d", round);
            top = std::max(top, h.peak(0));
        }
        printf("random use: loudest sample %.2f\n", top); CHECK(top < 2.2);
    }
    {   Host h; h.playing = true; auto t = std::chrono::steady_clock::now(); h.run(20);
        double s = std::chrono::duration<double>(std::chrono::steady_clock::now()-t).count(); printf("processor use at 48 kHz: %.1f%% of one core\n", s/20*100); CHECK(s < 4); }
    if (argc > 1) {
        std::string d = argv[1];
        struct { const char *name; double cut, reso, env, dec, acc, drive, wave; } P[] = {{"clean_saw", .3, .72, .55, .3, .6, 0, 0}, {"screaming", .35, .86, .7, .45, .9, .7, 0}, {"square", .25, .6, .5, .5, .5, .15, 1}};
        for (auto &p : P) { Host h(44100); h.tempo = 130; h.playing = true; h.s.param[CUTOFF] = p.cut; h.s.param[RESONANCE] = p.reso; h.s.param[ENVMOD] = p.env; h.s.param[DECAY] = p.dec; h.s.param[ACCENT] = p.acc; h.s.param[DRIVE] = p.drive; h.s.param[WAVEFORM] = p.wave;
            for (int i = 0; i < 74; i++) { h.run(.1); h.s.param[CUTOFF] = p.cut+.3*std::sin(i/74.*3.14159); }
            write(d+"/"+p.name+".wav", h); printf("%s: peak %.2f\n", p.name, h.peak(0)); }
    }
    printf("%d checks, %d failed\n", checks, failed);
    return failed != 0;
}
