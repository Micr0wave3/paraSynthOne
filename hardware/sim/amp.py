"""VCA, drive, line output and headphone output. All signals sit on the 6 V reference."""
from vcf import V, run, RAILS
from env import pot


def vca(src="vf", veg="veg", acc="wacc", offset=0.0):
    """offset: input offset left over after trimming."""
    v = V
    return f"""Cvi {src} vi1 {v['C_VCA']} IC=0
Rvi vi1 vp0 {v['R_VIN']}
Rvs vp0 r6 {v['R_VSH']}
Vof vp vp0 {offset}
Rvn vn r6 {v['R_VSH']}
Rvt vn r6 {v['R_VTRIM']}
Rvc {veg} iabc {v['R_VCV']}
Dva {acc} va1 D4148
Rva va1 iabc {v['R_VACC']}
Xota vp vn iabc vcc 0 vo OTA
Xvo r6 vo vcc 0 vca OPA_FET
Rvo vca vo {v['R_VOUT']}
Cvo vca vo 100p"""


def drive(knob, src="vca"):
    """The OTA stage inverts nothing audible; the stage sits at gain 1 for DC."""
    v = V
    return f"""Xdr {src} dfb vcc 0 dro OPA_FET
Rdp dro dfb {max(knob*v['P_DRIVE'], 1)}
Rdg dfb dg1 {v['R_DRG']}
Cdg dg1 r6 {v['C_DRG']} IC=0
Rcl dro drv {v['R_CLIP']}
Dc1 drv dc1 D4148
Dc2 dc1 r6 D4148
Dc3 r6 dc2 D4148
Dc4 dc2 drv D4148"""


def outputs(volume, src="drv", ground_noise=False, mismatch=0.0, hp_load=32):
    """rx: the far end's ground. tip/ring/hp are the jack contacts."""
    v = V
    return f"""Xob {src} vb0 vcc 0 vb0 OPA_FET
Cvl vb0 vh {v['C_VOL']} IC=0
Rvol0 vh r6 1e7
{pot('vol', 'vh', 'r6', v['P_VOL'], volume)}
Xbv wvol vbg vcc 0 vb1 OPA_FET
Rvbf vb1 vbg {v['R_VBF']}
Rvbg vbg r6 {v['R_VBG']}
* line driver: adds the far end's ground, sensed on the ring, to the signal
Rl1 vb1 lp {v['R_LN']}
Rl2 ls lp {v['R_LN']*(1+mismatch)}
Cls ring ls 100u IC=-6
Rls ls r6 100k
Xln lp ln vcc 0 lo OPA_FET
Rl3 lo ln {v['R_LN']}
Rl4 ln r6 {v['R_LN']}
Rlo lo l1 {v['R_LOUT']}
Clo l1 tip {v['C_LOUT']} IC=6
Rlr ring 0 {v['R_LSENSE']}
Vg rx 0 DC 0 AC {1 if ground_noise else 0}
Rrx ring rx 1
Rld tip rx 10k
* headphones, one channel
Xhp vb1 hn vcc 0 ho OPA_HP
Rh1 ho hn {v['R_HPF']}
Rh2 hn r6 {v['R_HPG']}
Rho ho h1 {v['R_HPO']}
Cho h1 hp {v['C_HPO']} IC=6
Rhl hp 0 {hp_load}"""
