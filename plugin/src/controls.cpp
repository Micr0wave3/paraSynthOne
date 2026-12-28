#include "controls.h"
#include <cmath>
#include <cstdio>

void param_text(int id, double v, char *s, size_t n) {
    switch (id) {
    case TUNE: snprintf(s, n, "%+.2f", (v-.5)*24+0.); break;
    case WAVEFORM: snprintf(s, n, "%s", v >= .5 ? "Square" : "Saw"); break;
    case PATTERN_NO: { int p = (int)std::lround(v*63); snprintf(s, n, "%c%d", 'A'+p/16, p%16+1); break; }
    default: snprintf(s, n, "%.1f", v*100);
    }
}

double param_plain(int id, double v) { return id == TUNE ? (v-.5)*24 : id == WAVEFORM ? v >= .5 : id == PATTERN_NO ? std::round(v*63) : v*100; }
double param_normal(int id, double p) { return id == TUNE ? p/24+.5 : id == WAVEFORM ? p : id == PATTERN_NO ? p/63 : p/100; }

int param_of_cc(int cc) {
    static const struct { int cc, id; } MAP[] = {{74, CUTOFF}, {71, RESONANCE}, {75, DECAY}, {7, VOLUME}, {5, SLIDETIME}};
    for (auto &m : MAP) if (m.cc == cc) return m.id;
    return -1;
}
