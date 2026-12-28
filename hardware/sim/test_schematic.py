"""Simulates KiCad's export of both drawings and compares it with the voice model the values were chosen on."""
import unittest
from concurrent.futures import ThreadPoolExecutor
import numpy as np
import from_schematic, voice

POOL = ThreadPoolExecutor(2)
LINE = [(9, 0, 0), (9, 1, 0), (21, 0, 0), (9, 0, 1)]
PAIRS = {"pitch": "pitch", "env": "env", "veg": "veg", "vctl": "vctl", "vf": "vcf", "vca": "vca", "drv": "drv", "tip": "line_tip", "hp": "hp_l"}
S = voice.STEP


def on(d, node, a, b, n=4000):
    g = np.linspace(a, b, n)
    return np.interp(g, d["time"], d[node])


def freq(d, a, b):
    m = (d["time"] > a) & (d["time"] < b)
    t, y = d["time"][m], d["saw"][m]
    i = np.where((y[:-1] > 4) & (y[1:] <= 4))[0]
    x = t[i]+(t[i+1]-t[i])*(y[i]-4)/(y[i]-y[i+1])
    return (len(x)-1)/(x[-1]-x[0])


class Schematic(unittest.TestCase):
    def test_plays_like_the_model(self):
        a, b = POOL.submit(voice.play, LINE), POOL.submit(from_schematic.play, LINE)
        a, b = a.result(), b.result()
        cents = [1200*np.log2(freq(b, 0.03+i*S, 0.015+(i+1)*S)/freq(a, 0.03+i*S, 0.015+(i+1)*S)) for i in range(3)]
        print("pitch against the model, cents:", [round(float(c), 1) for c in cents])
        # a fixed offset comes from real divider values (2.495 V bias, not 2.5) and automatic tuning removes it;
        # a difference between notes would be a tuning error
        self.assertLess(max(map(abs, cents)), 25)
        self.assertLess(max(cents)-min(cents), 2)
        for m in ("pitch", "env", "veg", "vctl"):
            y, z = on(a, m, 0.02, 0.02+4*S), on(b, PAIRS[m], 0.02, 0.02+4*S)
            worst = np.abs(np.convolve(y-z, np.ones(20)/20, "valid")).max()
            print(f"{m}: largest difference {worst*1e3:.0f} mV of {np.ptp(y):.2f} V")
            self.assertLess(worst, 0.05*np.ptp(y), m)
        for m in ("vf", "vca", "drv", "tip", "hp"):
            db = [20*np.log10(on(b, PAIRS[m], 0.03+i*S, 0.02+(i+0.5)*S).std()/on(a, m, 0.03+i*S, 0.02+(i+0.5)*S).std()) for i in range(4)]
            print(f"{m} level against the model, dB:", [round(float(x), 2) for x in db])
            self.assertLess(max(map(abs, db)), 1.0, m)

    def test_square_and_mute(self):
        sq, mu = POOL.submit(from_schematic.play, LINE[:1], square=True), POOL.submit(from_schematic.play, LINE[:1], mute=True)
        sq, mu = sq.result(), mu.result()
        y = on(sq, "osc_sel", 0.03, 0.08)
        flat = np.mean((y < y.min()+0.1*np.ptp(y)) | (y > y.max()-0.25*np.ptp(y)))
        print(f"square selected: {np.ptp(y):.2f} V, {flat*100:.0f}% of the time near its two levels")
        self.assertGreater(np.ptp(y), 2.5)
        self.assertGreater(flat, 0.85)
        loud, quiet = on(sq, "line_tip", 0.03, 0.08).std(), on(mu, "line_tip", 0.03, 0.08).std()
        print(f"line output muted: {20*np.log10(quiet/loud):.0f} dB")
        self.assertLess(quiet, loud*1e-3)

    def test_cv_out_glides_with_the_oscillator(self):
        d = from_schematic.play([(9, 0, 0), (21, 0, 1)], slide=0.3)
        y, z = on(d, "pitch", 0.02, 0.02+2*S), on(d, "cv_out", 0.02, 0.02+2*S)
        half = lambda w: np.interp(w[0]+0.5*(21-9)/14, w, np.linspace(0, 2*S, len(w)))-S
        print(f"half way after {half(y)*1e3:.0f} ms on the oscillator, {half(z)*1e3:.0f} ms on CV OUT; largest difference {np.abs(y-z).max()*1e3:.1f} mV")
        self.assertLess(np.abs(y-z).max(), 0.01)
        self.assertGreater(half(y), 0.02)

    def test_everything_at_maximum(self):
        d = from_schematic.play([(9, 1, 0), (21, 1, 1)], cut=1.0, reso=1.0, envmod=1.0, decay=1.0, acc_decay=1.0, accent=1.0,
                                drive=1.0, volume=1.0, fm=1.0)
        late = d["time"] > d["time"][-1]-0.01
        self.assertGreater(np.ptp(d["drv"][late]), 0.2)                # still making sound, not latched
        self.assertGreater(np.ptp(d["saw"][late]), 2.5)


if __name__ == "__main__":
    unittest.main()
