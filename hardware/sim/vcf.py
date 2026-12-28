"""Diode ladder filter, its resonance loop and its cutoff control."""
import os, sys
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "gen"))
from values import V
from ngspice import run
from vco import RAILS

POLY = [1, 2**2.75, 10*2**0.5, 2**3.25, 1]          # Stinchcombe's TB-303 ladder, see references.md
VT = 1.380649e-23*300.15/1.602176634e-19
K_OSC = 17.0


def core(tail):
    """Ladder between the input bases bl/br and the differential output n4l/n4r. tail: tail node name."""
    v = V
    rungs = "\n".join(f"Q{s}{i} n{i+1}{s} n{i+1}{s} n{i}{s} NPN" for s in "lr" for i in (1, 2, 3))
    caps = "\n".join(f"C{i} n{i}l n{i}r {v['C_L1'] if i == 1 else v['C_L']}" for i in (1, 2, 3, 4))
    return f"""Vbl vb 0 {v['VB_LAD']}
Qdl n1l bl {tail} NPN
Qdr n1r br {tail} NPN
{rungs}
Qtl vcc r6 n4l NPN
Qtr vcc r6 n4r NPN
{caps}"""


def wc(i_tail):
    """Normalising frequency of POLY in rad/s: 2^(1/4)/(r C) with r = 4 VT/I across each rung."""
    return 2**0.25*i_tail/(4*VT*V["C_L"])


def response(i_tail, f):
    d = run(f"{RAILS}\n{core('tail')}\nI1 tail 0 {i_tail}\nVi bl vb DC 0 AC 1\nVj br vb 0",
            f"ac dec 40 {f[0]} {f[1]}")
    return d["frequency"].real, d["n4l"]-d["n4r"]


def control(cut, env="vbem", acc="0", fm="0", envmod=0.0):
    """Cutoff summing amplifier and exponential converter. cut, envmod: knobs 0..1; env, acc, fm: node names."""
    v = V
    pot = lambda n, hi, lo, p, x: (f"R{n}h {hi} w{n} {max(p*(1-x), 1)}\nR{n}l w{n} {lo} {max(p*x, 1)}")
    return f"""Vbem vbem 0 {v['V_EMBASE']}
{pot('cut', 'r5', '0', v['P_CUT'], cut)}
{pot('em', env, 'vbem', v['P_ENVMOD'], envmod)}
Rm1 wcut sm {v['R_SUM']}
Rm2 wem sm {v['R_SUM']}
Rm3 {acc} sm {v['R_SUM']}
Rm4 {fm} sm {v['R_SUMFM']}
Xsum sm sg vcc 0 vctl OPA_RRIO
Rsf vctl sg {v['R_SF']}
Rsg sg 0 {v['R_SG']}
Rfr r6 vbr {v['R_FREF']}
Qfa vbr vbr 0 NPN
Xfb vbr vbb vcc 0 vbb OPA_RRIO
Rfc vctl fb {v['R_FCV']}
Rft fb vbb {v['R_FTC']}
Qfb tail fb fe NPN
Rfe fe 0 {v['R_FE']}"""


def audio(reso, src="saw", trim=None):
    """Input coupling, ladder, output amplifier (node vf, centred on 6 V) and resonance loop."""
    v = V
    trim = v["T_FB_SET"] if trim is None else trim
    p = v["P_RESO"]
    return f"""Rin {src} in1 {v['R_IN']}
Cin in1 bl {v['C_IN']} IC=0.5
Rbl bl vb {v['R_BASE']}
Rbr br vb {v['R_BASE']}
{core('tail')}
Xa1 n4r ia1 vcc 0 oa1 OPA_FET
Xa2 n4l ia2 vcc 0 oa2 OPA_FET
Ra1 oa1 ia1 {v['R_IA']}
Ra2 oa2 ia2 {v['R_IA']}
Rag ia1 ia2 {v['R_IG']}
Rd1 oa2 dm {v['R_ID']}
Rd2 dm vf {v['R_ID']}
Rd3 oa1 dp {v['R_ID']}
Rd4 dp r6 {v['R_ID']}
Xa3 dp dm vcc 0 vf OPA_FET
Civ {src} iv1 {v['C_INV']} IC=-1.5
Riv iv1 iv2 {v['R_INV']}
Rivf iv2 inv {v['R_INVF']}
Xa5 r6 iv2 vcc 0 inv OPA_FET
Rmf vf mx {v['R_MF']}
Rmi inv mx {v['R_MI']}
Crs mx wt {v['C_RES']} IC=6
Rrh wt wr {max(p*(1-reso), 1)}
Rrl wr 0 {max(p*reso, 1)}
Crw wr wp {v['C_RESW']} IC=-6
Rrb wp r6 {v['R_RESB']}
Xa4 wp fbg vcc 0 fbk OPA_FET
Rfa fbk fbg {v['R_FBA']}
Rfg fbg r6 {v['R_FBG']}
Cfb fbk f1 {v['C_FB']} IC=3.5
Rfb f1 br {v['R_FB'] + trim*v['T_FB']}"""


def loop_gain(reso, trim=None):
    v = V
    trim = v["T_FB_SET"] if trim is None else trim
    source = v["R_MF"]*v["R_MI"]/(v["R_MF"]+v["R_MI"])
    mix = v["R_MI"]/(v["R_MF"]+v["R_MI"])*v["P_RESO"]/(v["P_RESO"]+source)*(1+v["R_FBA"]/v["R_FBG"])
    return reso*mix*(1+2*v["R_IA"]/v["R_IG"])*v["R_BASE"]/(v["R_BASE"]+v["R_FB"]+trim*v["T_FB"])


def ring(reso, cut=0.5, T=0.25):
    """Free response of the closed loop after a small kick; returns time and output."""
    n = f"{RAILS}\nVs saw 0 PULSE(0 0.3 5m 1u 1u 1 2)\n{control(cut)}\n{audio(reso)}"
    d = run(n, f"tran 5u {T} 0 5u")
    return d
