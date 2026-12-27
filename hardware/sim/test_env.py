"""Envelope and accent checks. Decay time is measured to 10% of the peak. Sources: references.md."""
import unittest
from concurrent.futures import ThreadPoolExecutor
import numpy as np
import env

POOL = ThreadPoolExecutor(6)
STEP = 60/130/4                                                # a 16th note at 130 BPM


def fall(d, name, t0, frac=0.1):
    """Time from t0 until the signal falls to frac of its peak."""
    t, y = d["time"], d[name]
    i = np.argmax(y)
    j = i + np.argmax(y[i:] < frac*y[i])
    return float(t[j]-t0) if y[j] < frac*y[i] else float("inf")


def decay(knob, accented=False):
    d = env.simulate([(0.01, 9, accented, True)], 3.0, decay=0.5 if accented else knob, acc_decay=knob if accented else 0.5)
    return fall(d, "env", 0.01)


class Envelopes(unittest.TestCase):
    def test_attack(self):
        d = env.simulate([(0.01, 0.1, False, True)], 0.03)
        t = np.interp(0.9*6, d["env"][d["time"] < 0.013], d["time"][d["time"] < 0.013]) - 0.01
        print(f"attack to 90%: {t*1e3:.1f} ms, peak {d['env'].max():.2f} V")
        self.assertLess(t, 3e-3)

    def test_decay_range(self):
        lo, hi, alo, ahi = POOL.map(decay, (0.0, 1.0, 0.0, 1.0), (False, False, True, True))
        print(f"DECAY {lo*1e3:.0f} ms to {hi:.2f} s; ACC DECAY on accents {alo*1e3:.0f} ms to {ahi:.2f} s")
        for a, b in ((lo, hi), (alo, ahi)):
            self.assertLessEqual(a, 0.200)
            self.assertGreaterEqual(b, 2.0)

    def test_amp_envelope(self):
        a, b = POOL.map(lambda g: env.simulate([(0.01, g, False, True)], 4.0 if g > 1 else 0.3), (0.1, 9))
        i = np.argmin(abs(a["time"]-0.11))
        rel = a["time"][i+np.argmax(a["veg"][i:] < 0.1*a["veg"][i])]-0.11
        hold = fall(b, "veg", 0.01)
        print(f"release {rel*1e3:.1f} ms, hold {'over 4' if np.isinf(hold) else round(hold, 2)} s")
        self.assertTrue(0.008 <= rel <= 0.016, rel)
        self.assertGreater(hold, 3.0)


class Accent(unittest.TestCase):
    def peaks(self, n, **k):
        notes = [(0.01+i*STEP, STEP*0.55, True, True) for i in range(n)]
        d = env.simulate(notes, 0.01+n*STEP, accent=1.0, reso=0.8, **k)
        t = d["time"]
        return d, np.array([d["vctl"][(t >= a) & (t < a+STEP)].max() for a, *_ in notes])

    def test_build_up(self):
        d, p = self.peaks(4)
        rise = np.diff(p)
        print("cutoff control at successive accents, V:", np.round(p, 3))
        self.assertTrue((rise > 0).all() and (np.diff(rise) < 0).all(), rise)
        self.assertGreater(rise[0], 0.05)

    def test_settles(self):
        d, p = self.peaks(32)
        self.assertLess(abs(p[-1]-p[-8]), 0.01)
        self.assertLess(d["vctl"].max(), 11.9)

    def test_unaccented_note_has_no_sweep(self):
        d = env.simulate([(0.01, 0.1, False, True)], 0.2, accent=1.0, reso=1.0)
        self.assertLess(d["acsw"].max(), 0.06)


if __name__ == "__main__":
    unittest.main()
