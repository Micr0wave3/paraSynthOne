// What the panel needs from the plugin around it, and what every plugin format says about the parameters.
#pragma once
#include <cstddef>
#include "synth.h"

#define PLUGIN_VERSION "1.1.1"                           // also in plugin.rc

class Controls {
public:
    Synth synth;
    virtual double value(int id) const = 0;              // 0 to 1, as the host sees it
    virtual void begin(int id) = 0;                      // around every edit made on the panel, so the host can record it
    virtual void edit(int id, double v) = 0;
    virtual void end(int id) = 0;
    virtual void dirty() = 0;                            // the project has something new to save
protected:
    ~Controls() = default;
};

void param_text(int id, double v, char *s, size_t n);
double param_plain(int id, double v);                    // semitones, percent, 0 or 1, pattern number from 0
double param_normal(int id, double plain);
int param_of_cc(int cc);                                 // the parameter a MIDI controller moves, or -1
