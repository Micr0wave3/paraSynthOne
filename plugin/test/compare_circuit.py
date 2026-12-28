"""Plays the same passages through ngspice (the board's circuit) and through the plugin's sound engine, and compares them.
    kpy compare_circuit.py [--ref folder] [case ...]      needs KiCad's Python and g++; --ref keeps the simulator's results for next time
Exit code 0 = every difference is within its limit."""
import argparse, os, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from cases import BASE, CASES, HERE, WARM

if os.path.isdir("C:/msys64/ucrt64/bin"):
    os.environ["PATH"] = "C:\\msys64\\ucrt64\\bin;"+os.environ["PATH"]
STEP, RATE = 60/130/4, 48000
NODES = ("pitch", "saw", "src", "env", "veg", "acsw", "vctl", "vf", "vca", "drv", "tip")
KNOBS = ("cut", "reso", "envmod", "decay", "acc_decay", "accent", "drive", "slide", "volume", "fm")
# worst error allowed: control nodes in volts, audio nodes as level in dB and as the difference signal against the signal in dB
LIMIT = {"pitch": .012, "env": .1, "veg": .12, "acsw": .1, "vctl": .12}
LEVEL, RESIDUAL = 0.7, -18.0


def lines(notes, k):
    """The controller's outputs, timed as in hardware/sim/voice.py."""
    n = int((.02+len(notes)*STEP)*RATE); t = np.arange(n)/RATE
    dac, trig, rel, acc, slide = np.zeros(n), np.zeros(n), np.ones(n), np.zeros(n), np.zeros(n)
    first = True
    for i, x in enumerate(notes):
        if x is None:
            continue
        t0 = .02+i*STEP; at = t0 if x[2] else t0-3e-3
        m = t >= (0 if first else at); dac[m] = x[0]/14; slide[m] = x[2]; first = False
        held = i+1 < len(notes) and notes[i+1] is not None and notes[i+1][2]
        rel[(t >= t0) & (t < t0+STEP*(1 if held else .55))] = 0
        acc[t >= t0] = x[1]
        if not x[2]:
            trig[(t >= t0) & (t < t0+3e-3)] = 1
    return np.stack([dac, trig, rel, acc, slide], 1).astype("<f4")


def engine(exe, name, tmp, ref=None, rate=RATE):
    """With ref: the simulator's own oscillator goes into the engine's filter, so the waveforms can be compared directly."""
    notes, change = CASES[name]; k = {**BASE, **change}
    a, b, c, d = (os.path.join(tmp, name+x) for x in (".lin", ".tap", ".out", ".src"))
    t = lines(notes, k)
    with open(a, "wb") as f:
        f.write(np.array([k[x] for x in KNOBS]+[k["src"] == "sq"], "<f4").tobytes()+t.tobytes())
    args = [exe, str(rate), a, b, c]
    if ref is not None:
        g = (np.arange(len(t)*192000//rate)+1)/192000
        np.stack([np.interp(g, ref["time"], ref["saw"]), np.interp(g, ref["time"], ref["sq" if k["src"] == "sq" else "saw"])], 1).tofile(d)
        args.append(d)
    r = subprocess.run(args, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    over = int(r.stdout.split()[0])
    d = dict(zip(NODES, np.fromfile(b, "<f8").reshape(-1, len(NODES)).T))
    d["time"] = (np.arange(len(d["vf"]))+1)/(rate*over)
    return d


def compare(name, ref, eng):
    notes, change = CASES[name]; k = {**BASE, **change}
    bad, out = [], []
    g = np.arange(.021, min(ref["time"][-1], eng["time"][-1])-1e-3, 1e-4)
    for n, lim in LIMIT.items():
        e = np.abs(np.interp(g, eng["time"], eng[n])-np.interp(g, ref["time"], ref[n]))
        e = np.sort(e)[int(.985*len(e))]             # leaves out the few samples on an edge
        out.append(f"{n} {e*1000:.0f} mV")
        if e > lim: bad.append(n)
    for i, x in enumerate(notes):
        if i < WARM:
            continue
        t = np.arange(.02+i*STEP+.001, .02+(i+(1 if i+1 < len(notes) and notes[i+1] and notes[i+1][2] else .55))*STEP, 1/96000)
        for node in ("vf", "vca", "drv", "tip"):
            p, q = (np.interp(t, d["time"], d[node]) for d in (ref, eng))
            p, q = p-p.mean(), q-q.mean()
            level, res = 20*np.log10(q.std()/p.std()), 20*np.log10((q-p).std()/p.std())
            if node in ("vf", "tip"): out.append(f"note {i+1-WARM} {node} {level:+.1f} dB, difference {res:.0f} dB")
            if name == "whistle":                    # the filter oscillates by itself, at a phase of its own: compare its pitch instead
                w = np.hanning(len(t)); pk = [np.fft.rfft(z*w, 1 << 18) for z in (p, q)]; f = np.arange((1 << 17)+1)*96000/(1 << 18); m = f > 500
                res = RESIDUAL if abs(f[m][np.abs(pk[1][m]).argmax()]/f[m][np.abs(pk[0][m]).argmax()]-1) < .02 else 0
            if abs(level) > LEVEL or res > RESIDUAL: bad.append(f"note {i+1-WARM} {node} ({level:+.1f}, {res:.0f} dB)")
    return bad, out


def cycles(t, y, saw, a, b):
    """Average frequency between a and b, and the last whole cycle on 400 points from reset to reset."""
    g = np.arange(a, b, 1/768000); s = np.interp(g, t, saw); y = np.interp(g, t, y)
    up = np.where((s[:-1] < 4.5) & (s[1:] >= 4.5))[0]
    return (len(up)-1)/(g[up[-1]]-g[up[0]]), np.interp(np.linspace(.02, .98, 400), np.linspace(0, 1, up[-1]-up[-2]), y[up[-2]:up[-1]])


def oscillator(name, ref, eng):
    sq = CASES[name][1].get("src") == "sq"; i = len(CASES[name][0])-1
    a, b = .02+i*STEP, .02+(i+.95)*STEP
    (f, x), (h, y) = cycles(ref["time"], ref["sq" if sq else "saw"], ref["saw"], a, b), cycles(eng["time"], eng["src"], eng["saw"], a, b)
    cents, worst = 1200*np.log2(h/f), np.sort(np.abs(x-y))[int(.97*len(x))]
    return [] if abs(cents) < 6 and worst < (.15 if sq else .03) else ["oscillator"], [f"oscillator {cents:+.1f} cents, shape within {worst*1000:.0f} mV"]


def main():
    p = argparse.ArgumentParser(); p.add_argument("--ref"); p.add_argument("case", nargs="*"); o = p.parse_args()
    names = o.case or list(CASES)
    with tempfile.TemporaryDirectory(prefix="pso-") as tmp:
        ref = o.ref or tmp; os.makedirs(ref, exist_ok=True)
        need = [n for n in names if not os.path.exists(os.path.join(ref, n+".npz"))]
        with ThreadPoolExecutor(9) as ex:
            for r in ex.map(lambda n: subprocess.run([sys.executable, os.path.join(HERE, "cases.py"), n, ref], capture_output=True, text=True), need):
                assert r.returncode == 0, r.stderr
        exe = os.path.join(tmp, "play.exe")
        subprocess.run(["g++", "-O3", "-ffast-math", "-fno-finite-math-only", "-std=c++20", "-Wall", "-Wextra", "-static", os.path.join(HERE, "play_voice.cpp"), os.path.join(HERE, "..", "src", "voice.cpp"), "-o", exe],
                       check=True)
        fails = 0
        for n in names:
            r = dict(np.load(os.path.join(ref, n+".npz")))
            bad, out = compare(n, r, engine(exe, n, tmp, r))
            if n in ("plain", "square"):
                more = oscillator(n, r, engine(exe, n, tmp)); bad += more[0]; out += more[1]
            fails += len(bad)
            print(f"{'ok  ' if not bad else 'BAD '}{n}: "+"; ".join(out)+("\n     too far: "+", ".join(bad) if bad else ""))
    print("engine matches the circuit" if not fails else f"{fails} differences too large"); sys.exit(bool(fails))


if __name__ == "__main__":
    main()
