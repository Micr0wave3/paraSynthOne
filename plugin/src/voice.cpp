#include "voice.h"
#include <algorithm>
#include <cmath>

namespace {
const double VT = 1.380649e-23*300.15/1.602176634e-19, PI = 3.14159265358979;
// values.py, with the parallel and series pairs worked out
const double R6 = 6.0, R5 = 5.333;
const double SAW_LO = 2.9115, SAW_HI = 6.02;                                        // comparator threshold and reset level
const double C_SL = 2.82e-6, R_SL = 7.3e3, P_SL = 50e3, R_SHORT = 147;
const double R_BASE = 10e3, R_IN = 200e3, C_IN = 100e-9, C_L1 = 18e-9, C_L = 33e-9, GAIN = 1+2*33e3/2.2e3;
const double R_FB = 4.7e3+.09*10e3, C_FB = .94e-6, P_RESO = 50e3, C_RES = 470e-9, C_RESW = 100e-9, R_RESB = 1e6, G_FB = 1.47;
const double BETA = 324, R_BL = R_BASE*R_IN/(R_BASE+R_IN), R_BR = R_BASE*R_FB/(R_BASE+R_FB);       // base currents drop a little voltage
const double R_INV = 100e3, C_INV = 100e-9, G_INV = 1.47, R_MF = 10e3, R_MI = 33e3, R_MIX = R_MF*R_MI/(R_MF+R_MI);
const double I_REF = 2.68e-6, NF = .995, R_FE = 220+.6+983/250.;
const double C_ENV = .94e-6, R_CHG = 690, V_CHG = 5.955, R_DEC = 82e3+100, R_VEG = 2e6, R_REL = 4.7e3, P_DEC = 10e3, R_DTOP = 470;
const double R_AC = 22e3, C_AC = 1.88e-6, P_ACC = 10e3, D_N = 1.84*VT, D_IS = 2.7e-9;
// the OTA's current mirrors lose about 3%
const double C_VCA = .94e-6, R_VIN = 101e3, R_VOUT = 4.7e3*.968, R_VCV = 33e3, R_VACC = 47e3;
const double P_DRIVE = 50e3, R_DRG = 1150, C_DRG = 2e-6, R_CLIP = 2.2e3, C_VOL = .94e-6, P_VOL = 50e3, G_VOL = 1+10/4.7;
const double C_FM = 100e-9, P_FM = 50e3;
const double SWING = 4.5;                                                           // TL074 on 12 V, around the 6 V reference

// tanh to within a millionth where the ladder works, and never above 1
inline double tanh_(double x) {
    if (x > 4.9) return 1;
    if (x < -4.9) return -1;
    double y = x*x;
    return x*(135135+y*(17325+y*(378+y)))/(135135+y*(62370+y*(3150+y*28)));
}

double limit(double x, double m) { return x > m ? m : x < -m ? -m : x; }

// The square shaper's transistor: share of its largest collector current at x volts from emitter to the saw. Saturates abruptly
double conducts(double x, double imax) {
    double u = 1.5e-14*std::exp(std::min(x, .9)/VT)/imax;
    return u < 1e-3 ? u : u > 30 ? 1 : u/std::pow(1+u*u*u*u, .25);
}

// Current through a diode and a resistor in series with u volts across both
double diodeR(double u, double r) {
    if (u <= 0) return 0;
    double lo = std::max(u-.75, 0.)/r, i = std::max(lo, 1e-12);
    for (int n = 0; n < 6; n++) {
        double f = D_N*std::log1p(i/D_IS)+i*r-u, g = D_N/(i+D_IS)+r;
        double next = i-f/g;
        i = next > 0 ? next : i*.1;
    }
    return i;
}
}

double Voice::hertz(double dac) { return 32.7032*std::exp2((-2031+23191*dac/4.096)/4800); }

void Voice::setRate(double r) {
    over = std::max(1, (int)std::lround(192000/r));
    if (over > 8) over = 8;
    fs = r*over; dt = 1/fs; hdt = 1/r;
    // windowed sinc: passes up to 0.42 of the host rate, 90 dB down from 0.58
    int n = over == 1 ? 1 : 48*over+1;
    fir.assign(n, 1);
    double sum = 0;
    for (int i = 0; i < n && n > 1; i++) {
        double x = i-(n-1)/2., w = 2*PI*i/(n-1);
        double win = .35875-.48829*std::cos(w)+.14128*std::cos(2*w)-.01168*std::cos(3*w);
        fir[i] = win*(x == 0 ? 1. : std::sin(PI*x*.94/over)/(PI*x*.94/over));
    }
    for (double f : fir) sum += f;
    for (double &f : fir) f /= sum;
    // drive's clipper: two diodes each way behind R_CLIP
    table.resize(1025);
    for (int i = 0; i <= 1024; i++) {
        double in = SWING*i/1024, o = std::min(in, 1.);
        for (int k = 0; k < 60; k++) {
            double e = std::exp(o/(2*D_N)), f = o+R_CLIP*D_IS*(e-1)-in, g = 1+R_CLIP*D_IS*e/(2*D_N);
            o -= limit(f/g, .1);
        }
        table[i] = o;
    }
    reset();
}

void Voice::reset() {
    line.assign(2*fir.size(), 0);
    at = 0;
    glide = .64; saw = 5; se = 4.5; held[0] = held[1] = 4.5; owed = 0;
    env = veg = ac = wacc = iload = iabc = iabc0 = vcfm = 0; tail = 1e-6;
    sum0 = sum1 = 0; gsum = ghi = glo = 1;
    cin = 4.5; ciinv = 4.5; cres = cresw = cfb = cv = cdr = cvol = 0;
    std::fill(v, v+4, 0.); std::fill(d, d+5, 0.);
    wave = -1;
}

double Voice::clip(double x) const {
    double a = std::min(std::fabs(x)/SWING, 1.)*1024;
    int i = std::min((int)a, 1023);
    double y = table[i]+(table[i+1]-table[i])*(a-i);
    return x < 0 ? -y : y;
}

// Envelopes, accent and the sums that set cutoff and level: once per host sample
void Voice::control(const Lines &l, const Knobs &k) {
    const double a = 1-std::exp(-hdt/.004);
    double *to = &s.cut; const double *from = &k.cut;
    if (wave < 0) { s = k; wave = k.square; }
    for (int i = 0; i < 10; i++) to[i] += (from[i]-to[i])*a;
    wave += limit((k.square ? 1 : 0)-wave, hdt/.002);

    // filter envelope: the decay pot holds the resistor's far end at a fraction of the envelope
    double x = l.acc ? s.accdecay : s.decay, f = x*(P_DEC/2)/(P_DEC/2+R_DTOP), r = R_DEC+P_DEC*x*(1-x);
    double g = (1-f)/r, in = l.trig ? 1/R_CHG : 0;
    double rate = (g+in)/C_ENV, goal = V_CHG*in/(g+in);
    env = goal+(env-goal)*std::exp(-hdt*rate);
    g = 1/R_VEG+(l.rel ? 1/R_REL : 0);
    rate = (g+in)/C_ENV; goal = V_CHG*in/(g+in);
    veg = goal+(veg-goal)*std::exp(-hdt*rate);
    double e = std::max(env, .04), ve = std::max(veg, .04);

    // accent: pot, diode, R_AC and the second RESONANCE section into C_AC; it also feeds the VCA
    double hi = l.acc ? e : 0;
    wacc = std::max(0., hi*s.accent-iload*(P_ACC*s.accent*(1-s.accent)+100*s.accent));
    double i1 = diodeR(wacc-ac, R_AC+P_RESO*(1-s.reso));
    ac = (ac+hdt*i1/C_AC)/(1+hdt/(C_AC*std::max(P_RESO*s.reso, 1.)));

    // VCA control current into the OTA's bias input, two junctions above ground
    double vb = 1.3, i = std::max(iabc, 1e-12), i2 = 0;
    for (int n = 0; n < 3; n++) {
        vb = 2*VT*std::log(i/1e-15);
        i2 = diodeR(wacc-vb, R_VACC);
        double want = (ve-vb)/R_VCV+i2, slope = 2*VT/i*(1/R_VCV+(i2 > 0 ? 1/R_VACC : 0));
        double next = (want+slope*i)/(1+slope);
        i = next > 1e-13 ? next : std::max(i*.1, 1e-13);
    }
    iabc0 = iabc; iabc = i < 1e-11 ? 0 : i;
    iload = i1+i2;

    // cutoff summing amplifier, everything but FM
    double gc = 1/(100e3+10e3*s.cut*(1-s.cut)), ge = 1/(100e3+10e3*s.envmod*(1-s.envmod));
    gsum = gc+ge+1/100e3;
    ghi = 1/(P_FM*(1-s.fm)+1); glo = 1/(P_FM*s.fm+1);
    sum0 = sum1;
    sum1 = R5*s.cut*gc+(.95+(e-.95)*s.envmod)*ge+std::max(ac, .04)/100e3;
}

// Saw falling from SAW_HI to SAW_LO, and the square shaper it drives. Two samples late, so each reset can be spread over four:
// a softer edge than a linear filter would need, because the ladder's input pair distorts and folds leftover treble back down
static double edge(double t) {                           // a step at 0 seen through a cubic B-spline, t from -2 to 0
    if (t < -1) { t += 2; return t*t*t*t/24; }
    return .5+t*(2/3.-t*t*(1/3.+t/8));
}
double Voice::oscillator(double hz) {
    const double span = SAW_HI-SAW_LO, step = span*hz*dt;
    auto shape = [&](double sw) {                        // voltage at the shaper's tap, loaded by the filter's two inputs
        double x = se-sw, imax = std::max(se-.05, 0.)/48e3;
        double on = conducts(x, imax);
        double e = on*(se-.05)*33/48, gs = on/10.3125e3+(1-on)/33e3, g1 = wave > .5 ? 1/210e3 : 0, g2 = wave > .5 ? 1/100e3 : 0;
        return (e*gs+cin*g1+ciinv*g2)/(gs+g1+g2);
    };
    double after, before = 0, late = 0, jump = 0;
    saw -= step;
    if (saw < SAW_LO) {
        late = (SAW_LO-saw)/step;                        // how long ago the reset was, in samples
        before = saw;
        saw += span;
    }
    double sq = wave > 0 ? shape(saw) : 0;
    after = saw+(sq-saw)*wave;
    if (before) {
        double b = before+((wave > 0 ? shape(before) : 0)-before)*wave;
        jump = after-b;
    }
    // square shaper's emitter capacitor
    double x = se-saw, imax = std::max(se-.05, 0.)/48e3;
    double ib = x > .5 ? VT*std::log1p(std::exp((x-.6)/VT))/10e3 : 0;
    se += dt/1e-6*((R6-se)/22e3-imax*conducts(x, imax)-ib);

    double out = held[1], now = after+owed;
    owed = 0;
    if (jump) { out += jump*edge(late-2); held[0] += jump*edge(late-1); now -= jump*edge(-late); owed = -jump*edge(-1-late); }
    held[1] = held[0]; held[0] = now;
    return out;
}

// Four-stage diode ladder with its resonance loop, trapezoidal rule, solved by Newton's method
double Voice::filter(double src, double I) {
    const double w = 1/(2*VT*NF);
    const double il = I/2*(1+d[0])/BETA, ir = I/2*(1-d[0])/BETA;
    const double bl = (src-cin)*R_BASE/(R_IN+R_BASE)-il*R_BL, drop = ir*R_BR;
    double inv = -G_INV*(src-ciinv);
    // resonance path split into what v4 changes at once and what the capacitors hold
    const double take = R_BASE/(R_BASE+R_FB), load = P_RESO/(P_RESO+R_MIX), mf = R_MI/(R_MF+R_MI), mi = R_MF/(R_MF+R_MI);
    double k = take*G_FB*s.reso*load*mf;
    double rest = take*(G_FB*(s.reso*load*(mi*inv-cres)-cresw)-cfb)-drop;
    const double h1 = dt*I/(4*C_L1), h = dt*I/(4*C_L);   // half a step of (I/2)/C
    double old[4] = {v[0]+h1*(d[1]-d[0]), v[1]+h*(d[2]-d[1]), v[2]+h*(d[3]-d[2]), v[3]+h*(d[4]-d[3])};
    double t[5], q[5], vf = 0;
    for (int n = 0; n < 4; n++) {
        vf = -GAIN*v[3];
        double open = std::fabs(vf) < SWING ? 1 : 0;
        vf = limit(vf, SWING);
        double in = bl-(k*vf+rest);
        double u[5] = {in, v[1]-v[0], v[2]-v[1], v[3]-v[2], -v[3]};
        for (int i = 0; i < 5; i++) { t[i] = tanh_(u[i]*w); q[i] = (1-t[i]*t[i])*w; }
        // residuals, and a tridiagonal Jacobian plus one corner from the resonance loop
        double hh[4] = {h1, h, h, h}, r[4], lo[4], di[4], up[4], c[4] = {0, 0, 0, 0};
        for (int i = 0; i < 4; i++) {
            r[i] = -(v[i]-hh[i]*(t[i+1]-t[i])-old[i]);
            lo[i] = i ? -hh[i]*q[i] : 0;
            di[i] = 1+hh[i]*(q[i+1]+(i ? q[i] : 0));
            up[i] = -hh[i]*q[i+1];
        }
        c[0] = h1*q[0]*k*GAIN*open;                      // d(residual 1)/d(v4)
        for (int i = 1; i < 4; i++) {
            double m = lo[i]/di[i-1];
            di[i] -= m*up[i-1]; r[i] -= m*r[i-1];
            if (i == 1) c[1] = -m*c[0];
            if (i == 2) up[2] -= m*c[1];                 // from here on the corner is part of the last column
        }
        double e3 = r[3]/di[3], e2 = (r[2]-up[2]*e3)/di[2], e1 = (r[1]-up[1]*e2-c[1]*e3)/di[1], e0 = (r[0]-up[0]*e1-c[0]*e3)/di[0];
        v[0] += e0; v[1] += e1; v[2] += e2; v[3] += e3;
        if (std::fabs(e0)+std::fabs(e1)+std::fabs(e2)+std::fabs(e3) < 1e-6) break;                // a microvolt; the signal here is about 50 mV
    }
    vf = limit(-GAIN*v[3], SWING);
    double wt = load*(mf*vf+mi*inv-cres), wp = s.reso*wt-cresw, fb = limit(G_FB*wp, SWING)-cfb;
    const double br = take*fb-drop;
    d[0] = tanh_((bl-br)*w);
    d[1] = tanh_((v[1]-v[0])*w); d[2] = tanh_((v[2]-v[1])*w); d[3] = tanh_((v[3]-v[2])*w); d[4] = tanh_(-v[3]*w);
    cin += dt*(src-cin-bl)/(R_IN*C_IN);
    ciinv += dt*(src-ciinv)/(R_INV*C_INV);
    cres += dt*wt/(P_RESO*C_RES);
    cresw += dt*wp/(R_RESB*C_RESW);
    cfb += dt*(fb-br)/(R_FB*C_FB);
    return vf;
}

double Voice::run(const Lines &l, const Knobs &k) {
    control(l, k);
    const double a = 1-std::exp(-dt/((l.slide ? R_SL+P_SL*s.slide : R_SHORT)*C_SL));
    double out = 0;
    for (int n = 0; n < over; n++) {
        glide += (l.dac-glide)*a;
        double src = oscillator(hertz(glide)), m = (n+1.)/over;
        if (feed) { saw = *feed++; src = *feed++; }
        // cutoff: FM comes from the saw at the full rate
        const double gf = 1/200e3, all = gsum+gf;
        double j = sum0+(sum1-sum0)*m, top = saw-vcfm, wip = (top*ghi+gf*j/all)/(ghi+glo+gf-gf*gf/all);
        vcfm += dt*(top-wip)*ghi/C_FM;
        double vctl = 3.2*(j+wip*gf)/all;
        vctl = vctl < .05 ? .05 : vctl > 11.95 ? 11.95 : vctl;
        double x = (vctl-.487)/58/(NF*VT), i = std::log(std::max(tail, 1e-9)/I_REF);
        for (int q = 0; q < 2; q++) { double e = I_REF*std::exp(i), c = R_FE*e/(NF*VT); i -= (i+c-x)/(1+c); }
        tail = I_REF*std::exp(i);
        double vf = filter(src, tail);
        // VCA
        double p = (vf-cv)/R_VIN;
        cv += dt*p/C_VCA;
        double vca = -(iabc0+(iabc-iabc0)*m)*R_VOUT*std::tanh(p*1e3/(2*VT));
        // drive
        double c = (vca-cdr)/R_DRG, amp = vca+c*P_DRIVE*s.drive;
        if (std::fabs(amp) > SWING) { amp = limit(amp, SWING); c = (amp-cdr)/(R_DRG+P_DRIVE*s.drive); }      // out of swing: the feedback lets go
        cdr += dt*c/C_DRG;
        double drv = clip(amp);
        // volume and line driver
        double y = drv-cvol;
        cvol += dt*y/(P_VOL*C_VOL);
        double tip = limit(limit(y*s.volume*G_VOL, SWING), SWING)*.99;
        if (tap) tap->push_back({glide, saw, src, std::max(env, .04), std::max(veg, .04), std::max(ac, .04), vctl, vf+6, vca+6, drv+6, tip});
        const int size = (int)fir.size();
        line[at] = line[at+size] = tip;                  // kept twice, so the newest `size` values always lie in a row
        at = at+1 == size ? 0 : at+1;
    }
    const double *x = &line[at];
    for (size_t i = 0; i < fir.size(); i++) out += fir[i]*x[i];
    return out;
}
