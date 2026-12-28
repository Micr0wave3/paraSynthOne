#include "synth.h"
#include <chrono>
#include <cctype>
#include <cmath>
#include <cstddef>
#include <cstdio>
#include <cstring>
#include <functional>
#if defined(__x86_64__)
#include <xmmintrin.h>
struct NoDenormals { unsigned was = _mm_getcsr(); NoDenormals() { _mm_setcsr(was | 0x8040); } ~NoDenormals() { _mm_setcsr(was); } };
#else
struct NoDenormals {
    uint64_t was;
    NoDenormals() { asm volatile("mrs %0, fpcr" : "=r"(was)); asm volatile("msr fpcr, %0" :: "r"(was | 1 << 24)); }
    ~NoDenormals() { asm volatile("msr fpcr, %0" :: "r"(was)); }
};
#endif

struct Firmware {
    std::function<void(uint8_t, uint8_t, uint8_t)> out;
    bool unsaved = false;
    void midi_out(uint8_t st, uint8_t a, uint8_t b) { if (out) out(st, a, b); }
    void store_dirty(int) { unsaved = true; }
#include "firmware.inc"
    // Puts the sequencer where a song that has run since bar 1 would have it: `clock` is the next clock, 24 to the quarter note
    void locate(int64_t clock) {
        gate_off();
        int64_t pos = (clock >= 0 ? clock : clock-5)/6;
        int in = (int)(clock-pos*6), total = 0, n = seq.chain_n ? seq.chain_n : 1;
        auto at = [&](int i) { return seq.chain_n ? seq.chain[i] : seq.cur; };
        for (int i = 0; i < n; i++) total += seq.pat[at(i)].len;
        int s = (int)(((in ? pos : pos-1)%total+total)%total), i = 0;            // the step before the next one to play
        while (s >= seq.pat[at(i)].len) s -= seq.pat[at(i++)].len;
        if (seq.chain_n) { seq.chain_i = i; seq.cur = seq.chain[i]; }
        seq.step = clock == 0 ? -1 : s;
        if (clock == 0 && seq.chain_n) { seq.chain_i = 0; seq.cur = seq.chain[0]; }
        seq.clk = in;
        seq.held_at = seq.skip = -1;
    }
    bool on_host() const { return seq.playing && runs_on == SRC_USB; }
    void host_present() { quiet[SRC_USB] = 0; }
    void nudge(int i, int by) {                          // as holding the step and turning the dial, without the holding
        if (held >> i & 1) { turned(by); return; }
        uint16_t h = held, e = edited;
        held = 1 << i; edited = 0;
        turned(by);
        held = h; edited = e;
        char t[24], n[8]; note_name(n, seq_pat()->s[i].note); sprintf(t, "STEP%d %s", i+1, n); ui_message(t);
    }
    void skip_pages() { if (page > P_CHANNEL && page < P_VERSION) page = P_VERSION; }          // settings for jacks and hardware the plugin doesn't have
};

const char *const PARAM_NAMES[PARAMS] = {"Tune", "Cutoff", "Resonance", "Env Mod", "Decay", "Accent", "Slide Time", "Filter FM", "Acc Decay", "Drive", "Volume", "Waveform", "Pattern"};
const double PARAM_DEFAULTS[PARAMS] = {.5, .35, .7, .5, .35, .6, 0, 0, 0, .15, .5, 0, 0};
const int CC_DEFAULTS[PARAMS] = {-1, 74, 71, -1, 75, -1, 5, -1, -1, -1, 7, -1, -1};

static int64_t now_ms() { return std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::steady_clock::now().time_since_epoch()).count(); }

Synth::Synth() : fw(new Firmware()) {                     // the brackets matter: they zero everything, as C does for the chip
    for (int i = 0; i < PARAMS; i++) { param[i] = PARAM_DEFAULTS[i]; linked[i] = CC_DEFAULTS[i]; }
    fw->tune_default(&fw->tune);
    fw->settings_default();
    fw->set.send_clock = fw->set.cv_in = 0;
    fw->seq_init();
    fw->out = [this](uint8_t st, uint8_t a, uint8_t b) {
        if ((st & 0xe0) == 0x80 && played.size() < played.capacity()) played.push_back({now_at, (st & 0xf0) == 0x90 && b, (uint8_t)(st & 15), a, b});
    };
    played.reserve(1024);
    voice.setRate(rate);
}
Synth::~Synth() = default;

void Synth::setRate(double r) {
    std::lock_guard<std::mutex> g(busy);
    rate = r; phase = 0; was_playing = false;
    fw->seq_live_clear();
    if (fw->on_host()) fw->seq_stop();
    voice.setRate(r);
}

void Synth::key(int k, bool down) { if (down) keys |= 1ull << k; else keys &= ~(1ull << k); }

int Synth::controller(int cc, double v, bool stopping) {
    if (cc < 0 || cc >= CONTROLLERS) return -1;
    if (stopping && v == 0) return -1;                   // some hosts set every controller to 0 when the song stops: no hand did that
    if (learner >= 0) if (int id = learner.exchange(-1); id >= 0) {
        for (auto &l : linked) if (l == cc) l = -1;
        linked[id] = cc; changes++;
        char t[24]; snprintf(t, sizeof t, "%s = CC %d", PARAM_NAMES[id], cc); show(t);
    }
    for (int i = 0; i < PARAMS; i++) if (linked[i] == cc) { param[i] = v; return i; }
    return -1;
}
void Synth::learn(int id) { learner = id >= 0 && id < PARAMS ? id : -1; }
void Synth::forget(int id) { linked[id] = -1; changes++; }

void Synth::tick() {                                     // TICK_HZ times a second, as the chip's timer does
    int qc = (int)std::lround((param[TUNE]-.5)*9600);
    fw->app_tick();
    fw->voice_tick(fw->tune.adc_lo, qc);
    if (++ticks % 4 == 0) {
        bool ran = fw->seq.playing;
        int before = fw->seq.queued >= 0 ? fw->seq.queued : fw->seq.cur;
        fw->ui_scan(keys, turns.exchange(0), ticks/4);
        fw->skip_pages();
        if (fw->seq.playing != ran) {                    // the player pressed PLAY
            if (was_playing) follow = fw->seq.playing;   // with the song stopped it is only being tried
            if (fw->on_host() && was_playing) sync(false);
        }
        int after = fw->seq.queued >= 0 ? fw->seq.queued : fw->seq.cur;
        if (after != before && !fw->seq.chain_n) chosen = after;
        if (fw->ui_request() == Firmware::DO_TUNE) fw->ui_message("IN TUNE");
        lit = fw->ui_lights();
        for (int i = 0; i < 16; i++) if (nudges[i].load(std::memory_order_relaxed)) if (int by = nudges[i].exchange(0)) fw->nudge(i, by);
        if (noted.exchange(false)) { char t[25] = {}; for (int i = 0; i < 3; i++) { uint64_t w = note[i]; memcpy(t+8*i, &w, 8); } t[21] = 0; fw->ui_message(t); }
        if (fw->unsaved) { fw->unsaved = false; changes++; }
        if (ticks % 64 == 0) publish();
    }
}

void Synth::publish() {
    uint8_t fb[512];
    fw->ui_draw(fb);
    for (int i = 0; i < 64; i++) { uint64_t w; memcpy(&w, fb+8*i, 8); frame[i].store(w, std::memory_order_relaxed); }
}

void Synth::sync(bool restart) {
    if (restart) fw->realtime(Firmware::SRC_USB, 0xfa);
    if (fw->on_host()) fw->locate(next);
}

void Synth::process(float *out, int n, const Transport &t, const NoteEvent *notes, int count) {
    NoDenormals fast;
    std::lock_guard<std::mutex> g(busy);
    last_audio = now_ms();
    played.clear();
    Knobs k;
    k.cut = param[CUTOFF]; k.reso = param[RESONANCE]; k.envmod = param[ENVMOD]; k.decay = param[DECAY]; k.accdecay = param[ACCDECAY]; k.accent = param[ACCENT];
    k.drive = param[DRIVE]; k.slide = param[SLIDETIME]; k.volume = param[VOLUME]; k.fm = param[FILTERFM]; k.square = param[WAVEFORM] >= .5;
    int want = (int)std::lround(param[PATTERN_NO]*63);
    if (want != applied) {
        applied = want;
        if (want != (fw->seq.queued >= 0 ? fw->seq.queued : fw->seq.cur)) fw->seq_select(want);
        chosen = want;
    }
    // the host's song position is this synth's clock
    double per = t.tempo/60/rate;                        // quarter notes per sample
    now_at = 0;
    bool run = t.valid && t.playing;
    rolled = t.playing;
    if (run) {
        fw->host_present();
        bool jumped = std::fabs(t.ppq-expected) > per*n+1e-3;
        if (jumped || !was_playing) next = (int64_t)std::ceil(t.ppq*24-1e-6);
        if (!was_playing) { was_playing = true; follow |= fw->seq.playing; if (follow) sync(true); }
        else if (jumped && fw->on_host()) sync(false);
    } else if (was_playing) {
        was_playing = false;
        if (fw->on_host()) fw->realtime(Firmware::SRC_USB, 0xfc);
    }
    double ppq = t.ppq;
    int e = 0;
    for (int i = 0; i < n; i++) {
        now_at = i;
        expected = ppq;
        while (e < count && notes[e].at <= i) {
            const NoteEvent &v = notes[e++];
            if (v.on && run && fw->on_host() && !fw->seq.rec) {                  // the track has notes of its own: they play, not the pattern
                fw->realtime(Firmware::SRC_USB, 0xfc);
                follow = false;
                fw->ui_message("NOTES FROM HOST");
            }
            fw->message(Firmware::SRC_USB, (v.on ? 0x90 : 0x80) | v.channel, v.note, v.on && !v.velocity ? 1 : v.velocity);
        }
        if (run && ppq*24 >= next-1e-6) { next++; fw->realtime(Firmware::SRC_USB, 0xf8); }
        phase += TICK_HZ/rate;
        if (phase >= 1) { phase -= 1; tick(); }
        const auto &v = fw->vout;
        lines = {v.dac_a/1000., v.trig, v.rel, v.acc, v.slide};
        out[i] = (float)(voice.run(lines, k)/2.25);      // 0 dB is half the line output's largest swing
        if (run) ppq += per;
    }
    expected = ppq;
}

bool Synth::sleeping() const { return now_ms()-last_audio > 250; }

void Synth::idle(double seconds) {
    std::lock_guard<std::mutex> g(busy);
    if (was_playing) { was_playing = false; if (fw->on_host()) fw->realtime(Firmware::SRC_USB, 0xfc); }
    for (int i = 0; i < seconds*TICK_HZ && i < TICK_HZ; i++) tick();
}

void Synth::display(uint8_t *bits) { for (int i = 0; i < 64; i++) { uint64_t w = frame[i]; memcpy(bits+8*i, &w, 8); } }

void Synth::show(const char *s) {
    char t[24] = {};
    for (int i = 0; i < 21 && s[i]; i++) t[i] = (char)toupper(s[i]);
    for (int i = 0; i < 3; i++) { uint64_t w; memcpy(&w, t+8*i, 8); note[i] = w; }
    noted = true;
}

// ---- saved state: "PSO1", parameters as float, settings the plugin uses, all patterns
struct Saved {
    char magic[4]; float param[PARAMS];
    uint16_t tempo; uint8_t clock, channel, cur, follow, spare[2];
    uint8_t pat[64][36];
    uint8_t cc[PARAMS];                                  // since 1.2: the linked controllers, 255 for none
};
enum { BEFORE_CC = offsetof(Saved, cc) };
static_assert(sizeof(Firmware::Pattern) == 36);

std::vector<uint8_t> Synth::save() {
    std::vector<uint8_t> v(sizeof(Saved));
    Saved s; memset(&s, 0, sizeof s);
    std::lock_guard<std::mutex> g(busy);
    memcpy(s.magic, "PSO1", 4);
    for (int i = 0; i < PARAMS; i++) s.param[i] = (float)param[i];
    s.tempo = fw->set.tempo; s.clock = fw->set.clock; s.channel = fw->set.channel; s.follow = follow || fw->seq.playing;
    s.cur = fw->seq.queued >= 0 ? fw->seq.queued : fw->seq.cur;
    memcpy(s.pat, fw->seq.pat, sizeof s.pat);
    for (int i = 0; i < PARAMS; i++) s.cc[i] = (uint8_t)linked[i].load();
    memcpy(v.data(), &s, sizeof s);
    return v;
}

bool Synth::load(const uint8_t *d, size_t n) {
    Saved s;
    if (n < BEFORE_CC) return false;
    for (int i = 0; i < PARAMS; i++) s.cc[i] = (uint8_t)CC_DEFAULTS[i];
    memcpy(&s, d, n < sizeof s ? (size_t)BEFORE_CC : sizeof s);
    if (memcmp(s.magic, "PSO1", 4)) return false;
    for (float p : s.param) if (!(p >= 0 && p <= 1)) return false;
    for (auto &p : s.pat) {                              // a damaged project must not reach outside a pattern
        Firmware::Pattern q; memcpy(&q, p, sizeof q);
        if (q.len < 1 || q.len > 16) q.len = 16;
        for (auto &x : q.s) { if (x.note > 48) x.note = 48; x.flags &= 15; }
        memcpy(p, &q, sizeof q);
    }
    std::lock_guard<std::mutex> g(busy);
    if (fw->seq.playing) fw->seq_stop();
    fw->seq_live_clear();
    for (int i = 0; i < PARAMS; i++) param[i] = s.param[i];
    memcpy(fw->seq.pat, s.pat, sizeof s.pat);
    fw->seq.chain_n = 0; fw->seq.queued = -1;
    fw->seq.cur = s.cur & 63;
    fw->set.tempo = s.tempo < 200 ? 200 : s.tempo > 3000 ? 3000 : s.tempo;
    fw->set.clock = s.clock & 3; fw->set.channel = s.channel > 16 ? 0 : s.channel;
    follow = s.follow; was_playing = false;
    applied = (int)std::lround(param[PATTERN_NO]*63);
    chosen = fw->seq.cur;
    learner = -1;
    bool taken[CONTROLLERS] = {};
    for (int i = 0; i < PARAMS; i++) { int cc = s.cc[i]; bool ok = cc < CONTROLLERS && !taken[cc]; linked[i] = ok ? cc : -1; if (ok) taken[cc] = true; }
    return true;
}
