"""The passages both the circuit simulator and the plugin's sound engine play. Notes: (semitones above the oscillator's 0 V note, accent, slide into it), None = rest."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
SIM = os.path.join(HERE, "..", "..", "hardware", "sim")

BASE = dict(cut=0.35, reso=0.75, envmod=0.6, decay=0.3, acc_decay=0.0, accent=0.7, drive=0.35, slide=0.0, volume=0.6, fm=0.0, src="saw")
CASES = {
    "plain":     ([(9, 0, 0), (21, 0, 0)], dict(reso=0.0, drive=0.0, envmod=0.0, cut=0.6)),
    "resonant":  ([(9, 0, 0), (21, 0, 0)], dict(reso=0.75, drive=0.0)),
    "square":    ([(9, 0, 0), (16, 0, 0)], dict(src="sq", reso=0.4, drive=0.2)),
    "accents":   ([(9, 1, 0), (9, 1, 0), (9, 0, 0)], dict(reso=0.8, accent=1.0, drive=0.0, cut=0.2)),
    "slide":     ([(9, 0, 0), (21, 0, 1), (4, 0, 1), (4, 0, 1)], dict(slide=0.3, decay=0.8)),
    "fm":        ([(16, 0, 0), (28, 0, 0)], dict(fm=0.8, cut=0.5, envmod=0.2)),
    "driven":    ([(9, 0, 0), (9, 1, 0)], dict(drive=1.0, volume=0.8)),
    "whistle":   ([(2, 0, 0), (14, 0, 0)], dict(reso=1.0, cut=0.5, envmod=0.0)),
    "everything": ([(9, 1, 0), (21, 1, 1)], dict(cut=1.0, reso=1.0, envmod=1.0, decay=1.0, acc_decay=1.0, accent=1.0, drive=1.0, volume=1.0, fm=1.0)),
}
WARM = 4                                            # the first note this many times before: the simulator's capacitors start empty
CASES = {n: ([c[0][0]]*WARM+c[0], c[1]) for n, c in CASES.items()}
KEEP = ("time", "pitch", "saw", "sq", "env", "veg", "acsw", "wacc", "vctl", "vf", "vca", "drv", "tip")


def simulate(name):
    """Runs one passage in ngspice (KiCad's Python)."""
    sys.path.insert(0, SIM)
    import voice
    notes, change = CASES[name]
    d = voice.play(notes, **{**BASE, **change})
    return {k: d[k] for k in KEEP}


if __name__ == "__main__":                          # python cases.py <name> <folder>
    import numpy as np
    np.savez_compressed(os.path.join(sys.argv[2], sys.argv[1]+".npz"), **simulate(sys.argv[1]))
