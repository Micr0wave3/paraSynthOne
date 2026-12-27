"""Slide circuit and oscillator."""
import os, sys
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "gen"))
from values import V
from ngspice import run

RAILS = f"Vcc vcc 0 {V['VA']}\nVr6 r6 0 {V['VREF6']}\nVr5 r5 0 {V['VREF5']}"


def slide_netlist(knob, slide_on, v0=1.0, v1=2.0, t0=1e-3, slide_until=None):
    """knob 0..1. The step from v0 to v1 starts at t0; slide_until ends the slide early. Output node: pitch."""
    v = V
    return f"""{RAILS}
Vd dac 0 PULSE({v0} {v1} {t0} 1u 1u 10 20)
Vs ctl 0 {0 if slide_on else 1}{f' PWL(0 0 {slide_until} 0 {slide_until+1e-6} 1)' if slide_until else ''}
X1 dac d1 vcc 0 d1 OPA_RRIO
Rs1 d1 s1 {v['R_SL_MIN'] + knob*v['P_SLIDE']}
Rsh d1 s2 {v['R_SL_SHORT']}
Xsw s2 s1 ctl SW4053
Cs s1 0 {v['C_SL']} IC={v0}
X2 s1 pitch vcc 0 pitch OPA_RRIO"""


def vco_netlist(cv, temp=27.0, leak=0.0):
    """Nodes: saw (buffered ramp), sq (square). leak: extra current into the timing capacitor's sink."""
    v = V
    rtc = v['R_TC']*(1 + v['TC_TC']*(temp-25))
    return f""".temp {temp}
{RAILS}
Vb bias 0 {v['VO_BIAS']}
Vcv cv 0 {cv}
* scaled control voltage: about 18 mV per octave at the base of Q2, around the bias
Rcv cv b2 {v['R_CV']}
Rtc b2 m1 {rtc}
Rts m1 bias {v['R_TS']}
* Q1 carries the reference current set by R_IREF; the op-amp drives the common emitters
Rir vcc c1 {v['R_IREF']}
Q1 c1 bias e NPN
Q2 cap b2 e NPN
X1 r5 c1 vcc 0 oa OPA_RRIO
Cc oa c1 100p
Re oa e {v['R_EXPE']}
Cosc cap 0 {v['C_OSC']} IC=5
Il cap 0 {leak}
X2 cap saw vcc 0 saw OPA_RRIO
* comparator with hysteresis: low when the ramp reaches the threshold, back when it is reset
Rhi saw cp {v['R_HI']}
Rhf co cp {v['R_HF']}
Rta r6 th {v['R_THA']}
Rtb th 0 {v['R_THB']}
X3 cp th vcc 0 co CMP_OC
Rpu r6 co {v['R_CPU']}
Rrb co rb {v['R_RB']}
Rrbe rb r6 {v['R_RBE']}
Q4 cap rb re PNP
Rre r6 re {v['R_RE']}
* square shaper
Rsb saw sb {v['R_SQB']}
Rse r6 se {v['R_SQE']}
Csq se 0 {v['C_SQ']} IC=4.5
Q5 sqc sb se PNP
Rsc1 sqc sq {v['R_SQC1']}
Rsc2 sq 0 {v['R_SQC2']}"""


def simulate(cv, temp=27.0, leak=0.0, periods=6):
    f0 = 30.0*2**cv                                    # rough guess, only sets the run length
    T = periods/f0
    return run(vco_netlist(cv, temp, leak), f"tran {T/4000} {T} 0 {T/3000} uic")


def frequency(cv, temp=27.0, leak=0.0):
    d = simulate(cv, temp, leak)
    t, s = d["time"], d["saw"]
    th = (s.max()+s.min())/2
    i = np.where((s[:-1] > th) & (s[1:] <= th))[0]     # downward ramp crossings, interpolated
    x = t[i] + (t[i+1]-t[i])*(s[i]-th)/(s[i]-s[i+1])
    if len(x) < 3:
        raise ValueError(f"not oscillating at cv={cv}: saw {s.min():.2f}..{s.max():.2f} V")
    return float((len(x)-2)/(x[-1]-x[1]))
