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

    def test_cv_out_follows_the_glide(self):
        """The oscillator's glide is analog. The controller samples PITCH_SNS at 1 kHz and moves DAC B by the same fraction
        of the interval; that part is modelled here, the rest comes from the drawing."""
        v0, v1 = 9/14, 21/14
        d = from_schematic.play([(9, 0, 0), (21, 0, 1)], slide=0.3)
        t = np.arange(0.02, 0.02+2*S, 1e-5)
        pitch, sns = (np.interp(t, d["time"], d[n]) for n in ("pitch", "pitch_sns"))
        adc = np.round(sns[::100]/3.3*4095)
        a, b = (v*15/19.7/3.3*4095 for v in (v0, v1))
        dac = np.round((v0+(v1-v0)*np.clip((adc-a)/(b-a), 0, 1))*1000)/1000
        dac = np.repeat(np.concatenate([[v0], dac]), 100)[:len(t)]                       # out one sample later
        out, y = np.empty(len(t)), v0
        for i, x in enumerate(dac):
            y += (x-y)*1e-5/1e-3                                                         # R and C at the CV OUT amplifier
            out[i] = y
        half = lambda w: np.interp((v0+v1)/2, w[len(w)//2:], t[len(t)//2:])-t[len(t)//2]
        late = half(out)-half(pitch)
        shape = np.abs(out-np.interp(t-late, t, pitch))[t > 0.03].max()*1200              # with the delay taken out
        print(f"half way after {half(pitch)*1e3:.0f} ms on the oscillator; CV OUT is {late*1e3:.1f} ms behind, then within {shape:.1f} cents")
        self.assertGreater(half(pitch), 0.02)
        self.assertLess(late, 4e-3)
        self.assertLess(shape, 10)

    def test_cv_out_level(self):
        d = from_schematic.play(LINE[:1])
        err = (d["cv_out"][-1]-9/14)*1200
        print(f"CV OUT error {err:.2f} cents with nothing plugged in; pitch sense {d['pitch_sns'][-1]:.3f} V for {d['pitch'][-1]:.3f} V")
        self.assertLess(abs(err), 2)
        self.assertLess(4.096*d["pitch_sns"][-1]/d["pitch"][-1], 3.25)                   # stays inside the controller's range

    def test_everything_at_maximum(self):
        d = from_schematic.play([(9, 1, 0), (21, 1, 1)], cut=1.0, reso=1.0, envmod=1.0, decay=1.0, acc_decay=1.0, accent=1.0,
                                drive=1.0, volume=1.0, fm=1.0)
        late = d["time"] > d["time"][-1]-0.01
        self.assertGreater(np.ptp(d["drv"][late]), 0.2)                # still making sound, not latched
        self.assertGreater(np.ptp(d["saw"][late]), 2.5)


if __name__ == "__main__":
    unittest.main()
