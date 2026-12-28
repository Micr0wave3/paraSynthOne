// The whole instrument without any plugin format around it: the synth's firmware, the voice it drives, and a clock from the host.
#pragma once
#include <atomic>
#include <cstdint>
#include <memory>
#include <mutex>
#include <vector>
#include "voice.h"

enum Param { TUNE, CUTOFF, RESONANCE, ENVMOD, DECAY, ACCENT, SLIDETIME, FILTERFM, ACCDECAY, DRIVE, VOLUME, WAVEFORM, PATTERN_NO, PARAMS };
extern const char *const PARAM_NAMES[PARAMS];
extern const double PARAM_DEFAULTS[PARAMS];
const int CONTROLLERS = 120;                               // MIDI controllers that can move a knob; the rest are commands
enum { KEY_ENCODER = 28, KEY_C = 32, KEYS = 45 };        // the firmware's numbers: steps 0 to 15, PLAY to REST 16 to 27, the keyboard from C to C 32 to 44

struct Transport { bool valid = false, playing = false; double ppq = 0, tempo = 120; };          // at the first sample of a block
struct NoteEvent { int at; bool on; uint8_t channel, note, velocity; };

struct Firmware;
class Synth {
public:
    Synth();
    ~Synth();
    void setRate(double rate);
    int latency() const { return voice.latency(); }
    // audio thread. Parameters are taken from `param`; notes must be in time order
    void process(float *out, int n, const Transport &t, const NoteEvent *notes, int count);
    std::vector<NoteEvent> played;                       // what the sequencer played in this block

    std::atomic<double> param[PARAMS];                   // 0 to 1
    // MIDI controllers. Each moves one parameter at most
    int controller(int cc, double v, bool stopping);     // audio thread: one has moved, 0 to 1. The parameter that follows, or -1
    bool stopping(const Transport &t) const { return rolled && !t.playing; }                       // the host's first block after playing. Ask before process()
    void learn(int id);                                  // links the next controller that moves to this parameter; -1: never mind
    int learning() const { return learner; }
    void forget(int id);
    int cc_of(int id) const { return linked[id]; }       // -1: none
    // panel
    void key(int k, bool down);
    void turn(int steps) { turns += steps; }
    uint64_t lights() const { return lit; }
    void display(uint8_t *bits);                         // 128 x 32, one byte per 8 rows
    void idle(double seconds);                           // keeps the panel alive while the host sends no audio
    bool sleeping() const;                               // no audio lately
    int pattern() const { return chosen; }               // the pattern the player last chose
    void show(const char *text);                         // on the display for a moment; up to 21 characters
    void nudge(int step, int by) { nudges[step] += by; } // a step's note, up or down
    uint32_t edits() const { return changes; }           // counts changes to patterns and settings
    // everything a project has to remember
    std::vector<uint8_t> save();
    bool load(const uint8_t *data, size_t size);

private:
    void tick();
    void publish();
    void sync(bool restart);
    std::unique_ptr<Firmware> fw;
    Voice voice;
    Lines lines;
    std::mutex busy;
    double rate = 48000, phase = 0;
    uint32_t ticks = 0;
    bool was_playing = false, follow = true;             // follow: the sequencer runs when the host does; PLAY sets it while the host runs, or by being lit when it starts
    bool rolled = false;                                 // the host played in the last block
    double expected = 0;                                 // song position the next block should start at
    int64_t next = 0;                                    // next clock, 24 to the quarter note
    int applied = 0;                                     // pattern control's value already acted on
    std::atomic<uint64_t> keys{0}, lit{0};
    std::atomic<int> turns{0}, chosen{0};
    std::atomic<int64_t> last_audio{0};
    std::atomic<uint32_t> changes{0};
    std::atomic<int> nudges[16] = {};
    std::atomic<uint64_t> frame[64] = {}, note[3] = {};  // the display's picture; a message on its way to it
    std::atomic<bool> noted{false};
    std::atomic<int> linked[PARAMS], learner{-1};
    int now_at = 0;
};
