"""The whole voice, playing short patterns."""
import unittest
from concurrent.futures import ThreadPoolExecutor
import numpy as np
import voice

POOL = ThreadPoolExecutor(5)
NOTE = [(9, 0, 0)]


def rms(d, name="vf", a=0.05, b=0.08):
    m = (d["time"] > a) & (d["time"] < b)
    g = np.linspace(a, b, 4000)
    y = np.interp(g, d["time"], d[name])
    return float(np.std(y))


class Voice(unittest.TestCase):
    def test_level_across_resonance_and_waveform(self):
        jobs = [(0.0, "saw"), (0.4, "saw"), (0.75, "saw"), (0.0, "sq")]
        r = dict(zip(jobs, POOL.map(lambda j: rms(voice.play(NOTE, reso=j[0], src=j[1])), jobs)))
        db = {k: 20*np.log10(v/r[0.0, "saw"]) for k, v in r.items()}
        print("filter output level against resonance 0, dB:", {k: round(float(v), 1) for k, v in db.items()})
        self.assertGreater(db[0.75, "saw"], -9.0)
        self.assertLess(abs(db[0.0, "sq"]), 6.0)

    def test_everything_at_maximum(self):
        d = voice.play([(9, 1, 0), (21, 1, 1)], cut=1.0, reso=1.0, envmod=1.0, decay=1.0, acc_decay=1.0, accent=1.0,
                       drive=1.0, volume=1.0, fm=1.0)
        m = d["time"] > 0.02
        for n in ("vf", "vca", "dro", "drv", "lo", "ho", "vctl", "pitch", "saw", "env"):
            lo, hi = d[n][m].min(), d[n][m].max()
            self.assertTrue(-0.05 <= lo and hi <= 12.05, (n, lo, hi))
        late = d["time"] > d["time"][-1]-0.01
        self.assertGreater(np.ptp(d["drv"][late]), 0.2)                # still making sound, not latched
        self.assertGreater(np.ptp(d["saw"][late]), 2.5)

    def test_accent_is_louder_and_slide_glides(self):
        d = voice.play([(9, 0, 0), (9, 1, 0), (21, 0, 0), (9, 0, 1)])
        s = voice.STEP
        lv = [rms(d, "vca", 0.02+i*s+0.01, 0.02+i*s+0.05) for i in range(2)]
        at = lambda t: np.interp(t, d["time"], d["pitch"])*14
        t3 = 0.02+3*s
        print(f"accent {20*np.log10(lv[1]/lv[0]):+.1f} dB; slide: {at(t3-1e-3):.1f} to {at(t3+0.02):.1f} to {at(t3+0.1):.1f} semitones")
        self.assertGreater(lv[1], lv[0]*1.2)
        self.assertAlmostEqual(at(t3-1e-3), 21, delta=0.1)
        self.assertTrue(10 < at(t3+0.02) < 20)
        self.assertAlmostEqual(at(t3+0.1), 9, delta=0.3)


if __name__ == "__main__":
    unittest.main()
