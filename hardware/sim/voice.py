"""The whole voice: DAC and logic signals in, line output out. Writes voice.wav."""
import os, wave
import numpy as np
import amp, env, vcf, vco
from vcf import V, run, RAILS

STEP = 60/130/4
# (semitones above the 0 V note, accent, slide into this note); None is a rest
PATTERN = [(9, 0, 0), (9, 1, 0), (21, 0, 0), (9, 0, 1), None, (12, 1, 0), (9, 1, 0), (16, 0, 1)]


def named(text, tag):
    """Gives every device in a section its own name; node names stay shared."""
    keep = [x for x in text.split("\n") if x not in RAILS.split("\n") and not x.startswith((".temp", "*"))]
    return "\n".join(x[0]+tag+x[1:] if x else x for x in keep)


def netlist(pattern, cut=0.35, reso=0.75, envmod=0.6, decay=0.3, acc_decay=0.0, accent=0.7, drive=0.35,
            slide=0.0, volume=0.6, fm=0.0, src="saw"):
    notes, cv, ctl = [], [], []
    for i, n in enumerate(pattern):
        if n is None:
            continue
        t = 0.02+i*STEP
        held = i+1 < len(pattern) and pattern[i+1] is not None and pattern[i+1][2]
        notes.append((t, STEP*(1.0 if held else 0.55), bool(n[1]), not n[2]))
        cv.append((t-3e-3 if not n[2] else t, n[0]/14.0))       # normal notes: pitch is set 3 ms early
        ctl.append((t-3e-3 if not n[2] else t, 0 if n[2] else 1))
    def steps(p):
        out = [f"0 {p[0][1]}"]
        for (t, a), (_, b) in zip(p[1:], p):
            out += [f"{t} {b}", f"{t+1e-6} {a}"]
        return "PWL("+" ".join(out)+")"
    sl = "\n".join(x for x in vco.slide_netlist(slide, True, v0=cv[0][1]).split("\n") if not x.startswith(("Vd ", "Vs ")))
    osc = "\n".join(x for x in vco.vco_netlist(0).split("\n") if not x.startswith("Vcv ")).replace("Rcv cv ", "Rcv pitch ")
    f = V
    return "\n".join([RAILS, f"Vdac dac 0 {steps(cv)}", f"Vctl ctl 0 {steps(ctl)}", named(sl, "s_"), named(osc, "o_"),
                      f"Cfm saw fm0 {f['C_FM']} IC=5\n{env.pot('fm', 'fm0', '0', f['P_FM'], fm)}",
                      named(vcf.control(cut, "env", "acsw", "wfm", envmod), "c_"),
                      named(vcf.audio(reso, src), "f_"),
                      named(env.envelopes(notes, decay, acc_decay, accent, reso), "e_"),
                      named(amp.vca(), "v_"), named(amp.drive(drive), "d_"), named(amp.outputs(volume), "p_")]), 0.02+len(pattern)*STEP


def play(pattern, **knobs):
    n, T = netlist(pattern, **knobs)
    return run(n, f"tran 20u {T} 0 12u uic", timeout=115, reltol=1e-3)   # looser than the section tests: long runs


def write_wav(d, path, name="tip", repeat=4):
    t, y = d["time"], d[name]
    g = np.arange(0.02, t[-1], 1/44100)
    x = np.interp(g, t, y)
    x = np.tile(x-x.mean(), repeat)
    with wave.open(path, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(44100)
        w.writeframes((x/np.abs(x).max()*0.8*32767).astype("<i2").tobytes())


if __name__ == "__main__":
    write_wav(play(PATTERN), os.path.join(os.path.dirname(os.path.abspath(__file__)), "voice.wav"))
