"""Filter checks. Figures and their sources: references.md."""
import unittest
from concurrent.futures import ThreadPoolExecutor
import numpy as np
import vcf
from ngspice import run
from vco import RAILS

POOL = ThreadPoolExecutor(6)
db = lambda x: 20*np.log10(np.abs(x))


def freq_of(d):
    """Resonant frequency from the last part of a ringing output."""
    t, y = d["time"], d["vf"]
    m = t > 0.6*t[-1]
    t, y = t[m], y[m]-np.mean(y[m])
    i = np.where((y[:-1] < 0) & (y[1:] >= 0))[0]
    return (len(i)-1)/(t[i[-1]]-t[i[0]]) if len(i) > 2 else 0.0


class Core(unittest.TestCase):
    def test_matches_published_response(self):
        for tail in (5e-6, 40e-6, 200e-6):
            w0 = vcf.wc(tail)
            f, h = vcf.response(tail, (w0/2/np.pi/50, w0/2/np.pi*12))
            want = 1/np.polyval(vcf.POLY, 2j*np.pi*f/w0)
            got = h/h[0]
            use = db(want) > -40
            err = np.max(np.abs(db(got)-db(want))[use])
            slope = db(got[-1])-np.interp(np.log2(f[-1])-1, np.log2(f), db(got))
            print(f"tail {tail*1e6:.0f} uA: worst error {err:.2f} dB, slope {slope:.1f} dB/oct at {f[-1]:.0f} Hz")
            self.assertLess(err, 1.0)

    def test_final_slope(self):
        w0 = vcf.wc(40e-6)
        f, h = vcf.response(40e-6, (w0/2/np.pi*30, w0/2/np.pi*60))
        self.assertAlmostEqual(db(h[-1])-db(h[0]), -24.0, delta=1.5)


class Resonance(unittest.TestCase):
    def test_loop_gain_reaches_17_near_the_top(self):
        x = vcf.K_OSC/vcf.loop_gain(1.0)
        print(f"oscillation expected from {x*100:.0f}% of RESONANCE")
        self.assertTrue(0.80 <= x <= 1.0, x)

    def test_oscillates_only_at_the_top(self):
        hi, mid = POOL.map(lambda r: vcf.ring(r, 0.5, 0.4), (1.0, 0.7))
        def amp(d):                                      # without the coupling capacitors' slow settling
            m = d["time"] > 0.35
            t, y = d["time"][m]-0.35, d["vf"][m]
            return np.ptp(y-np.polyval(np.polyfit(t, y, 3), t))
        print(f"output after 0.35 s: {amp(hi):.3f} Vpp at 100%, {amp(mid):.5f} Vpp at 70%; {freq_of(hi):.0f} Hz")
        self.assertGreater(amp(hi), 0.05)
        self.assertLess(amp(mid), 0.005)
        self.assertTrue(1.0 < hi["vf"].min() and hi["vf"].max() < 11.0)


class Cutoff(unittest.TestCase):
    def test_knob_range(self):
        f = list(POOL.map(lambda c: freq_of(vcf.ring(1.0, c, 0.3)), (0.0, 0.5, 1.0)))
        print("resonant frequency at cutoff 0, 50, 100%:", np.round(f))
        self.assertLess(f[0], 300)
        self.assertGreaterEqual(f[2], 2500)


if __name__ == "__main__":
    unittest.main()
