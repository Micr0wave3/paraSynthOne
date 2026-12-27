"""VCA, drive and output checks, with 1 kHz sines unless noted."""
import unittest
from concurrent.futures import ThreadPoolExecutor
import numpy as np
import amp
from amp import RAILS, run

POOL = ThreadPoolExecutor(6)
db = lambda x: 20*np.log10(max(abs(x), 1e-12))
IN_PEAK = 2.2                                                 # largest filter output, V


def spectrum(d, name, f=1000.0, cycles=10, n=8192):
    t = d["time"]
    g = np.linspace(t[-1]-cycles/f, t[-1], n, endpoint=False)
    s = np.abs(np.fft.rfft(np.interp(g, t, d[name])))*2/n
    h = s[cycles::cycles][:20]
    return h[0], np.sqrt((h[1:]**2).sum())/h[0]               # fundamental (peak), distortion


def sine(body, peak=IN_PEAK, extra="", node="vf", T=0.03):
    return run(f"{RAILS}\nVs {node} 0 SIN(6 {peak} 1000)\n{extra}\n{body}", f"tran 2u {T} 0 2u uic")


def vca_run(veg, acc, peak=IN_PEAK):
    return sine(amp.vca(), peak, f"Ve veg 0 {veg}\nVa wacc 0 {acc}")


class Vca(unittest.TestCase):
    def test_level_distortion_and_accent(self):
        n, a, off = POOL.map(vca_run, (6, 6, 0), (0, 6, 0))
        (vn, dn), (va, da), (vo, _) = (spectrum(x, "vca") for x in (n, a, off))
        print(f"VCA {vn:.3f} V peak at {dn*100:.1f}% distortion; accent {va:.3f} V ({db(va/vn):+.1f} dB) at {da*100:.1f}%; closed {db(vo/vn):.0f} dB")
        self.assertLess(da, 0.05)
        y = a["vca"][a["time"] > 0.01]                               # after the simulated power-on
        self.assertTrue(2.0 < y.min() and y.max() < 10.0)
        self.assertTrue(3.0 <= db(va/vn) <= 9.0)
        self.assertLess(db(vo/vn), -70)

    def test_control_feedthrough(self):
        """Envelope step with no audio. The trimmer is turned to the quietest point, then left one step off:
        a 25-turn trimmer sets 25 mV of range to about 0.2%, 50 uV."""
        def step(offset):
            d = run(f"{RAILS}\nVs vf 0 6\nVe veg 0 PULSE(0 6 60m 2m 2m 20m 1)\nVa wacc 0 0\n{amp.vca(offset=offset)}",
                    "tran 20u 0.1 0 20u")
            on, before = (np.interp(t, d["time"], d["vca"]) for t in (0.075, 0.055))
            return on-before
        a, b = POOL.map(step, (-1e-3, 1e-3))
        null = -1e-3 + 2e-3*a/(a-b)
        left = max(map(abs, POOL.map(step, (null-5e-5, null+5e-5))))
        v, _ = spectrum(vca_run(6, 0), "vca")
        print(f"control feedthrough {db(left/(2*v)):.0f} dB, trimmed at {null*1e3:.2f} mV")
        self.assertLess(db(left/(2*v)), -40)


class Drive(unittest.TestCase):
    def test_clean_to_dirty(self):
        level = 0.3
        lo, hi = POOL.map(lambda k: spectrum(sine(amp.drive(k), level, node="vca"), "drv"), (0.0, 1.0))
        print(f"drive 0: {lo[0]:.2f} V, {lo[1]*100:.2f}%; drive 100%: {hi[0]:.2f} V, {hi[1]*100:.0f}%")
        self.assertLess(lo[1], 0.005)
        self.assertGreater(hi[1], 0.20)


class Outputs(unittest.TestCase):
    def test_ground_noise_rejection(self):
        d = run(f"{RAILS}\nVs drv 0 6\n{amp.outputs(0.5, ground_noise=True, mismatch=0.02)}", "ac lin 1 100 100")
        heard = abs(d["tip"][0]-d["rx"][0])
        print(f"ground noise at 100 Hz: {db(heard):.0f} dB")
        self.assertLess(db(heard), -30)

    def test_line_level(self):
        v, thd = spectrum(sine(amp.outputs(1.0), 0.26, node="drv"), "tip")
        print(f"line output, clean signal, full volume: {v:.2f} V peak at {thd*100:.2f}%")
        self.assertGreater(v, 0.6)
        self.assertLess(thd, 0.01)

    def test_headphones(self):
        d = sine(amp.outputs(1.0), 0.32, node="drv")
        v, thd = spectrum(d, "hp")
        print(f"headphones, clean signal, full volume: {v/2**0.5:.2f} V rms into 32 ohm at {thd*100:.2f}%")
        self.assertGreaterEqual(v/2**0.5, 1.0)
        self.assertLess(thd, 0.01)


if __name__ == "__main__":
    unittest.main()
