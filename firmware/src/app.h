// paraSynth One firmware: everything that doesn't touch the hardware. hw.c and usb.c do.
#pragma once
#include <stdbool.h>
#include <stdint.h>
#include <string.h>

#define TICK_HZ 4000                 // the sound engine runs this often
#define VERSION "1.2"

// ---- patterns
enum { ON = 1, ACC = 2, SLIDE = 4, TIE = 8 };       // step flags. SLIDE: this note runs into the next one, as on the original
typedef struct { uint8_t note, flags; } Step;        // note: semitones above C1, 0 to 48
typedef struct { uint8_t len, spare; Step s[16]; uint8_t pad[2]; } Pattern;           // 36 bytes
#define PATTERNS 64
#define TOP_NOTE 48
#define KEYS 8                       // held keys remembered, to go back to

typedef struct {
    Pattern pat[PATTERNS];
    uint8_t cur, chain[16], chain_n, chain_i;
    int16_t queued;                  // pattern to switch to at the end of this one, -1 for none
    volatile bool playing, rec;
    int8_t step, oct;                // step now sounding, -1 before the first
    uint8_t clk;                     // 0 to 5 within the step
    uint8_t rec_pos;                 // where the next note goes when recording while stopped
    int8_t skip;                     // step not to play again, because the player has just played it
    int8_t held_at;                  // step that a held key was recorded on
    bool gate;                       // the sequencer holds a note
    uint8_t live[KEYS], live_n;      // keys held down, newest last
    uint8_t last_rec;
} Seq;
extern Seq seq;
void seq_init(void);
void seq_start(void);
void seq_continue(void);
void seq_stop(void);
void seq_clock(void);                // 24 per quarter note
void seq_live_on(uint8_t note, bool acc);
void seq_live_off(uint8_t note);
void seq_live_clear(void);
void seq_select(uint8_t pattern);
void seq_chain(const uint8_t *p, uint8_t n);
void seq_step_entry(uint8_t flags);  // TIE or a rest, while recording stopped
void keys_add(uint8_t *k, uint8_t *n, uint8_t note);
int keys_drop(uint8_t *k, uint8_t *n, uint8_t note);            // 0: wasn't there, 1: an older one, 2: the newest
static inline Pattern *seq_pat(void) { return &seq.pat[seq.cur]; }
uint8_t fold(int note, int lo, int hi);

// ---- pitch. qc = quarter cents above C1; a semitone is 400
#define TUNE_N 17                    // measured every 256 DAC codes
typedef struct { int16_t qc[TUNE_N]; int16_t adc_lo, adc_hi; } Tune;     // adc: pitch sense at codes 512 and 3584
extern Tune tune;
void tune_default(Tune *t);
bool tune_ok(const Tune *t);
int tune_code(const Tune *t, int qc);
int tune_qc(const Tune *t, int code);
int tune_from_ticks(uint32_t ticks, uint32_t cycles, uint32_t hz);

// ---- voice
typedef struct { uint16_t dac_a, dac_b; bool gate, trig, rel, acc, slide, gate_out; } VoiceOut;           // gate_out: the GATE OUT jack
extern VoiceOut vout;
void voice_note(uint8_t note, bool acc, bool slide);
void voice_off(void);
void other_on(uint8_t note);         // the synth at the outputs, when the keys play that
void other_off(uint8_t note);
void voice_tick(int sense, int tune_knob_qc);
int cv_code(int qc);
uint8_t voice_now(void);

// ---- settings
enum { CLK_AUTO, CLK_INT, CLK_USB, CLK_DIN };
typedef struct {
    uint8_t clock, channel, send_clock, cv_in, flip, cur;       // channel 0 = all
    uint16_t tempo;                  // tenths of a beat per minute
    int16_t cv_trim;                 // CV OUT error at 4 V, in mV
    int16_t cvin_zero, cvin_full;    // CV IN readings at 0 V and 4 V
    uint8_t knob_rev;
    uint8_t keys_out;                // the synth's own keys play another synth, through every output, and the pattern stays in here
    uint8_t spare[18];
} Settings;                          // 34 bytes
extern Settings set;
void settings_default(void);

// ---- MIDI, clock, CV and gate
enum { SRC_USB, SRC_DIN, SRC_INT };
void midi_byte(int src, uint8_t b);
void app_tick(void);                 // clocks, CV and gate; call at TICK_HZ
void app_play(void);
void app_stop(void);
int app_clock_source(void);
void app_cv(int reading, bool gate);
int cv_to_qc(int reading);
void midi_out(uint8_t status, uint8_t a, uint8_t b);            // hw.c: to both outputs. One-byte messages have a = b = 0

// ---- storage
#define ID_SETTINGS 64
#define ID_TUNE 65
#define IDS 66
#define BANK 16384                   // two banks in the last 32 KB of flash
#define PAGE 2048
void store_load(void);
void store_dirty(int id);
void store_poll(uint32_t ms, bool idle);
bool store_pending(void);
extern const uint8_t *flash_mem;     // start of the first bank
void flash_erase(uint32_t offset);   // one page
void flash_half(uint32_t offset, uint16_t v);

// ---- buttons, lights, display
enum { B_PLAY = 16, B_REC, B_PATTERN, B_COPY, B_LENGTH, B_SHIFT, B_OCTDN, B_OCTUP, B_ACC, B_SLIDE, B_TIE, B_REST, B_ENC,
       B_C = 32, B_HIGH_C = 44, BUTTONS };                      // the keyboard, C to C. 0 to 15 are the steps
enum { DO_NOTHING, DO_TUNE, DO_CVCAL, DO_UPDATE };
void ui_scan(uint64_t raw, int turn, uint32_t ms);              // raw: one bit per button, 1 = pressed
uint64_t ui_lights(void);            // one bit per light, in the buttons' order
bool ui_key_held(uint8_t note);      // on the synth's own keyboard
void ui_draw(uint8_t *fb);           // 128 x 32, one byte per 8 rows
void ui_message(const char *s);
int ui_request(void);                // something for the main loop to do
bool ui_cv_test(void);               // CV OUT sits at 4 V while its setting is on screen
void draw_text(uint8_t *fb, int x, int row, const char *s, bool big);

// ---- hw.c locks out the engine; the tests don't need to
void lock(void);
void unlock(void);
