// The analog half of paraSynth One, modelled circuit by circuit from the board's component values (hardware/gen/values.py).
// Voltages, currents and time constants are the real ones; test/compare_circuit.py checks them against ngspice.
#pragma once
#include <vector>

struct Knobs {                           // 0 to 1, as the pots turn. Every pot is taken as linear
    double cut = .35, reso = .5, envmod = .5, decay = .3, accdecay = 0, accent = .5, drive = 0, slide = 0, volume = .7, fm = 0;
    bool square = false;
};

struct Lines { double dac = .64; bool trig = false, rel = true, acc = false, slide = false; };         // what the controller drives

struct Taps { double pitch, saw, src, env, veg, acsw, vctl, vf, vca, drv, tip; };         // the same nodes the simulations record

class Voice {
public:
    void setRate(double hostRate);
    void reset();
    double run(const Lines &l, const Knobs &k);          // one host sample; volts at the line output
    int latency() const { return (int)fir.size()/2/over; }
    int oversampling() const { return over; }
    std::vector<Taps> *tap = nullptr;                    // tests: every oversampled step
    const double *feed = nullptr;                        // tests: saw and filter input from outside, a pair per oversampled step
    void startLikeSimulation() { cin = 3; }              // tests: the charge hardware/sim gives the input capacitor
    static double hertz(double dac);                     // the tuned oscillator

private:
    void control(const Lines &l, const Knobs &k);
    double oscillator(double hz);
    double filter(double src, double tail);
    double clip(double v) const;
    int over = 4;
    double fs = 192000, dt = 1/192000., hdt = 1/48000.;
    Knobs s;                                             // smoothed
    double glide, saw, se, held[2], owed;                // slide capacitor, oscillator, square shaper's emitter, two-sample delay and what the next one is due
    double env, veg, ac, wacc, iload, iabc, iabc0, sum0, sum1, gsum, ghi, glo, vcfm, tail;
    double cin, ciinv, cres, cresw, cfb, v[4], d[5];     // filter: coupling capacitors, ladder, currents through its rungs
    double cv, cdr, cvol;
    double wave;                                         // 0 saw, 1 square: a short fade instead of a click
    std::vector<double> fir, line, table;
    int at = 0;
};
