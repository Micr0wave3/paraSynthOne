// Plays control lines from a file through the sound engine, for compare_circuit.py:  play_voice <rate> <lines> <taps> <audio> [saw and filter input to use instead of its own]
// lines: per host sample 5 floats (DAC volts, trigger, release, accent, slide), after 11 floats of knobs
#include "../src/voice.h"
#include <cstdio>
#include <cstdlib>
int main(int n, char **a) {
    if (n < 5) return 2;
    std::vector<float> in(11);
    FILE *f = fopen(a[2], "rb");
    if (!f || fread(in.data(), 4, 11, f) != 11) return 2;
    Knobs k; double *p = &k.cut;
    for (int i = 0; i < 10; i++) p[i] = in[i];
    k.square = in[10] > .5f;
    Voice v; v.setRate(atof(a[1]));
    std::vector<Taps> t; v.tap = &t;
    std::vector<double> out, feed;
    if (n > 5) {
        FILE *g = fopen(a[5], "rb"); double x;
        while (g && fread(&x, 8, 1, g) == 1) feed.push_back(x);
        if (g) fclose(g);
        v.feed = feed.data();
        v.startLikeSimulation();
    }
    float s[5];
    while (fread(s, 4, 5, f) == 5) out.push_back(v.run({s[0], s[1] > .5f, s[2] > .5f, s[3] > .5f, s[4] > .5f}, k));
    fclose(f);
    f = fopen(a[3], "wb"); fwrite(t.data(), sizeof(Taps), t.size(), f); fclose(f);
    f = fopen(a[4], "wb"); fwrite(out.data(), 8, out.size(), f); fclose(f);
    printf("%d %d\n", v.oversampling(), v.latency());
}
