"""Filter envelope, amp envelope and the accent circuit."""
import vcf
from vcf import V, run, RAILS


def pwl(name, node, edges, hi=3.3):
    """Logic signal that is high during each (start, end), with 5 us edges."""
    pts = ["0 0"]
    for a, b in edges:
        pts += [f"{a} 0", f"{a+5e-6} {hi}", f"{b} {hi}", f"{b+5e-6} 0"]
    return f"{name} {node} 0 PWL({' '.join(pts)})"


def pot(n, hi, lo, p, x):
    return f"R{n}h {hi} w{n} {max(p*(1-x), 1)}\nR{n}l w{n} {lo} {max(p*x, 1)}"


def envelopes(notes, decay=0.5, acc_decay=0.0, accent=0.5, reso=0.5):
    """notes: (start, gate length, accented, retrigger). Output nodes: env (filter envelope), veg (amp
    envelope), wacc (accent level), acsw (accent sweep, goes to the cutoff summing amplifier)."""
    v = V
    trig = [(t, t+v["T_TRIG"]) for t, g, a, r in notes if r]
    gates = []
    for t, g, a, r in notes:                               # slid notes extend the previous gate
        if gates and t <= gates[-1][1]:
            gates[-1] = (gates[-1][0], max(gates[-1][1], t+g))
        else:
            gates.append((t, t+g))
    ends = [n[0] for n in notes[1:]] + [notes[-1][0]+notes[-1][1]+10]
    acc = [(t, e-20e-6) for (t, g, a, r), e in zip(notes, ends) if a]
    # RELEASE is high whenever no gate is on
    off = [(0.0, gates[0][0]-20e-6)] if gates[0][0] > 1e-4 else []
    off += [(b, n[0]-20e-6) for (_, b), n in zip(gates, gates[1:] + [(gates[-1][1]+100, 0)])]
    return f"""{pwl('Vtrig', 'trig', trig)}
{pwl('Vacc', 'acc', acc)}
{pwl('Vrel', 'rel', off)}
* envelope supply: its own buffer, so charging can't disturb the oscillator reference
Xr6e r6 r6e vcc 0 r6e OPA_RRIO
Rr6e r6e r6f 10
Cr6e r6f 0 100u IC=6
* trigger switches: NPN from the controller, PNPs to the capacitors
Rt1 trig tb 10k
Qt1 tc tb 0 NPN
Rt2 r6f tc 10k
Rt3 tc tp1 4.7k
Rt4 tc tp2 4.7k
Qt2 q2 tp1 r6f PNP
Qt3 q3 tp2 r6f PNP
Rc1 q2 envc {v['R_CHG']}
Rc2 q3 vegc {v['R_CHG']}
Cenv envc 0 {v['C_ENV']} IC=0
Cveg vegc 0 {v['C_VEG']} IC=0
* filter envelope with stretched decay
Xe envc env vcc 0 env OPA_RRIO
Rdt env dt {v['R_DECTOP']}
{pot('dn', 'dt', '0', v['P_DEC'], decay)}
{pot('da', 'dt', '0', v['P_DEC'], acc_decay)}
Bna nacc 0 V = 1-V(acc)/3.3
Xs1 wda dsel acc SW4053
Xs2 wdn dsel nacc SW4053
Rdec envc dsel {v['R_DEC']}
* amp envelope
Rveg vegc 0 {v['R_VEG']}
Rr1 rel rb1 10k
Qrel rc1 rb1 0 NPN
Rrel vegc rc1 {v['R_REL']}
Xv vegc veg vcc 0 veg OPA_RRIO
* accent
Xs3 env at acc SW4053
Xs4 0 at nacc SW4053
{pot('acc', 'at', '0', v['P_ACC'], accent)}
Das wacc as1 D4148
Ras as1 as2 {v['R_AC']}
{pot('rb', 'as2', '0', v['P_RESO'], reso)}
Cas wrb 0 {v['C_AC']} IC=0
Xsw wrb acsw vcc 0 acsw OPA_RRIO"""


def simulate(notes, T, cut=0.4, envmod=0.5, **knobs):
    n = f"""{RAILS}
{envelopes(notes, **knobs)}
{vcf.control(cut, 'env', 'acsw', '0', envmod)}
Vtl tail 0 2"""
    return run(n, f"tran 50u {T} 0 100u uic")
