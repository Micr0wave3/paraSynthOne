"""Slide and oscillator checks. Figures and their sources: references.md."""
import unittest
from concurrent.futures import ThreadPoolExecutor
import numpy as np
import vco
from ngspice import run

CENT = 1/1200
POOL = ThreadPoolExecutor(6)


def slide_time(knob):
    d = run(vco.slide_netlist(knob, True), "tran 0.2m 1.2 uic")
    y = (d["pitch"]-1.0)
    return float(np.interp(0.95, y, d["time"])) - 1e-3


class Slide(unittest.TestCase):
    def test_range(self):
        lo, hi = POOL.map(slide_time, (0.0, 1.0))
        print(f"slide to 95%: {lo*1e3:.0f} ms to {hi*1e3:.0f} ms")
        self.assertAlmostEqual(lo, 0.060, delta=0.010)
        self.assertTrue(0.450 <= hi <= 0.600, hi)

    def test_no_slide_is_fast_at_any_knob_setting(self):
        for d in POOL.map(lambda k: run(vco.slide_netlist(k, False), "tran 5u 8m uic"), (0.0, 1.0)):
            err = abs(np.interp(6e-3, d["time"], d["pitch"]) - 2.0)
            self.assertLess(err/CENT, 1.0)

    def test_unfinished_slide_then_normal_note(self):
        d = run(vco.slide_netlist(1.0, True, slide_until=0.1), "tran 5u 0.11 uic")
        self.assertGreater(2.0-np.interp(0.0999, d["time"], d["pitch"]), 0.3)     # still far from the note
        self.assertLess(abs(np.interp(0.105, d["time"], d["pitch"])-2.0)/CENT, 1.0)


class Oscillator(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cvs = [0.0, 1.0, 2.0, 3.0, 4.0, 4.096]
        cls.f = dict(zip(cls.cvs, POOL.map(vco.frequency, cls.cvs)))
        print("oscillator Hz:", {k: round(v, 2) for k, v in cls.f.items()})

    def corrected_error(self, cv):
        """Cents of error at cv after a table measured at 0, 1, 2, 3, 4 V."""
        x = self.cvs[:5]
        want = np.interp(cv, x, [np.log2(self.f[c]) for c in x])
        return (np.log2(vco.frequency(cv))-want)*1200

    def test_span(self):
        self.assertLessEqual(self.f[0.0], 32.7)
        self.assertGreaterEqual(self.f[4.096], 523.3)

    def test_tuned_accuracy(self):
        e = list(POOL.map(self.corrected_error, (0.25, 0.5, 0.75, 1.5, 2.5, 3.25, 3.5, 3.75)))
        print("error between tuning points, cents:", np.round(e, 2))
        self.assertLess(max(map(abs, e)) + 0.75, 5.0)          # 0.75: half a DAC step

    def test_temperature_drift(self):
        jobs = [(c, t) for c in (0.0, 2.0, 4.0) for t in (15.0, 25.0, 35.0)]
        f = dict(zip(jobs, POOL.map(lambda j: vco.frequency(*j), jobs)))
        drift = {(c, t): 1200*np.log2(f[c, t]/f[c, 25.0]) for c, t in jobs if t != 25.0}
        print("drift from 25 C, cents:", {k: round(float(v), 1) for k, v in drift.items()})
        self.assertLess(max(map(abs, drift.values())), 25.0)

    def test_leakage(self):
        lo = vco.frequency(0.0, leak=15e-9)
        print(f"lowest note with 15 nA leakage: {lo:.2f} Hz")
        self.assertGreaterEqual(np.log2(self.f[4.096]/lo), 4.0)

    def test_square_duty(self):
        for cv, d in zip((0.0, 2.0, 4.0), POOL.map(lambda c: vco.simulate(c, periods=40), (0.0, 2.0, 4.0))):
            t, q = d["time"], d["sq"]
            m = t > t[-1]*0.8
            g = np.linspace(t[m][0], t[-1], 20001)
            y = np.interp(g, t, q)
            duty = float(np.mean(y > (y.max()+y.min())/2))
            print(f"square at {cv} V: duty {duty:.2f}, {y.min():.2f} to {y.max():.2f} V")
            self.assertTrue(0.30 <= duty <= 0.75, duty)


if __name__ == "__main__":
    unittest.main()
