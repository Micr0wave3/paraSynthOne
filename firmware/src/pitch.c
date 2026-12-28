#include <math.h>
#include "app.h"

Tune tune;
VoiceOut vout = {.rel = true};

// The simulated oscillator: 24.39 Hz at 0 V, 694.6 Hz at 4.096 V. C1 is 32.703 Hz.
void tune_default(Tune *t) {
    for (int i = 0; i < TUNE_N; i++) t->qc[i] = -2031+(23191*i)/16;
    t->adc_lo = 484;                                  // 0.512 V x 15/19.7, read against 3.3 V
    t->adc_hi = 3387;
}

bool tune_ok(const Tune *t) {                         // rising all the way, and reaching C1 to C5
    for (int i = 1; i < TUNE_N; i++)
        if (t->qc[i]-t->qc[i-1] < 700 || t->qc[i]-t->qc[i-1] > 2400) return false;
    return t->qc[0] <= 0 && t->qc[TUNE_N-1] >= 100*TOP_NOTE*4 && t->adc_hi-t->adc_lo > 2300 && t->adc_hi-t->adc_lo < 3500;
}

int tune_code(const Tune *t, int qc) {
    int i = 1;
    while (i < TUNE_N-1 && t->qc[i] < qc) i++;
    int a = t->qc[i-1], d = t->qc[i]-a, c = 256*(i-1)+((qc-a)*256+d/2)/d;
    return c < 0 ? 0 : c > 4095 ? 4095 : c;
}

int tune_qc(const Tune *t, int code) {
    int i = code < 0 ? 0 : code >> 8;
    if (i > TUNE_N-2) i = TUNE_N-2;
    return t->qc[i]+(t->qc[i+1]-t->qc[i])*(code-256*i)/256;
}

int tune_from_ticks(uint32_t ticks, uint32_t cycles, uint32_t hz) {
    if (!ticks) return -32000;
    return (int)lrintf(4800*log2f((float)hz*cycles/ticks/32.7032f));
}

// ---------------------------------------------------------------- one note at a time
#define PITCH_FIRST (TICK_HZ/500)                     // pitch settles for 2 ms before the envelopes start
#define TRIG_LEN (TICK_HZ*3/1000)
static uint8_t now;
static uint16_t wait, pulse;
static bool off_after, gliding;
static int smooth;

uint8_t voice_now(void) { return now; }

int cv_code(int qc) {                                 // CV OUT: 1 V per octave, 0 V = C1, 1 mV per code
    int c = (qc*(4000+set.cv_trim)+9600)/19200;
    return c < 0 ? 0 : c > 4095 ? 4095 : c;
}

void voice_note(uint8_t note, bool acc, bool slide) {
    now = note;
    vout.acc = acc;
    vout.slide = slide;
    gliding = slide;
    off_after = false;
    if (slide && (vout.gate || wait)) return;         // same envelope, new pitch
    vout.gate = vout.trig = vout.slide = gliding = false;
    pulse = 0;
    wait = PITCH_FIRST;
}

void voice_off(void) {
    if (wait || pulse) { off_after = true; return; }  // very short note: let the envelope charge first
    vout.gate = false;
    vout.rel = true;
}

// ---------------------------------------------------------------- another synth, at CV OUT and GATE OUT
#define OTHER_FIRST (TICK_HZ/250)                     // CV OUT's filter settles for 4 ms before the gate
static uint8_t other[KEYS], other_n, other_now, other_wait;
static bool other_gate;

void other_on(uint8_t note) {
    bool legato = other_n > 0;                        // overlapping keys keep the gate up. The other synth does its own sliding
    keys_add(other, &other_n, note);
    other_now = note;
    if (!legato) { other_gate = false; other_wait = OTHER_FIRST; }
}

void other_off(uint8_t note) {
    if (!keys_drop(other, &other_n, note)) return;
    if (other_n) other_now = other[other_n-1];
    else { other_gate = false; other_wait = 0; }
}

void voice_tick(int sense, int knob) {
    if (wait && !--wait) {
        vout.gate = vout.trig = true;
        vout.rel = false;
        pulse = TRIG_LEN;
    } else if (pulse && !--pulse) {
        vout.trig = false;
        if (off_after) { off_after = false; voice_off(); }
    }
    int want = now*400+knob, lo = tune.qc[0], hi = tune.qc[TUNE_N-1];
    while (want < lo) want += 4800;                   // TUNE can ask for more than the oscillator's range
    while (want > hi) want -= 4800;
    vout.dac_a = tune_code(&tune, want);
    // CV OUT follows the glide that the analog circuit makes
    smooth += ((sense << 4)-smooth)/4;
    int off = 0;
    if (gliding) {
        int code = 512+(((smooth >> 4)-tune.adc_lo)*3072)/(tune.adc_hi-tune.adc_lo);
        off = tune_qc(&tune, code)-want;
        if (off > -20 && off < 20) off = 0;           // arrived, within the converter's noise
    }
    if (other_wait && !--other_wait) other_gate = true;
    vout.dac_b = cv_code(set.keys_out ? other_now*400 : now*400+off);
    vout.gate_out = set.keys_out ? other_gate : vout.gate;
}
