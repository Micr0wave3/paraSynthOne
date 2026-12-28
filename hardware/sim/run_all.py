"""Runs every simulation check, each test in its own process, and writes RESULTS.md and voice.wav.
Exit code 0 = everything passed.    kpy run_all.py"""
import os, subprocess, sys, time, unittest
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
SECTIONS = [("harness", "Simulator and models"), ("vco", "Slide and oscillator"), ("vcf", "Filter"),
            ("env", "Envelopes and accent"), ("amp", "VCA, drive and outputs"), ("power", "Power"), ("voice", "Whole voice"), ("schematic", "The drawn schematics")]


def tests(mod):
    return [t.id().split(".", 1)[1] for c in unittest.defaultTestLoader.loadTestsFromName("test_"+mod) for t in c]


def go(job):
    mod, name = job
    p = subprocess.run([sys.executable, f"test_{mod}.py", name], cwd=HERE, capture_output=True, text=True)
    return p.returncode == 0, p.stdout.strip(), p.stderr


def main():
    sys.path.insert(0, HERE)
    t0 = time.time()
    jobs = [(m, n) for m, _ in reversed(SECTIONS) for n in tests(m)]          # longest first
    with ThreadPoolExecutor(max(2, (os.cpu_count() or 4)//3)) as ex:
        wav = ex.submit(subprocess.run, [sys.executable, "voice.py"], cwd=HERE, capture_output=True, text=True)
        res = dict(zip(jobs, ex.map(go, jobs)))
        wav = wav.result()
    out = ["# Simulation results", "", "Written by `run_all.py`. Targets and sources: [references.md](references.md).", "",
           "These are simulations with typical device values. Op-amps, the comparator and analog switches are",
           "simplified models: noise, input range limits and part-to-part spread are not covered. The power",
           "figures use typical datasheet currents. Nothing here has been measured on a real board.", ""]
    for mod, title in SECTIONS:
        out += [f"## {title}", "", "| Check | Result | Measured |", "|---|---|---|"]
        for (m, n), (ok, text, err) in res.items():
            if m == mod:
                lines = [x for x in text.split("\n") if x and (mod != "vco" or not x.startswith("oscillator Hz") or n.endswith("span"))]
                out.append(f"| {n.split('.')[1][5:].replace('_', ' ')} | {'pass' if ok else '**FAIL**'} | {'<br>'.join(lines)} |")
        out.append("")
    with open(os.path.join(HERE, "RESULTS.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(out))
    bad = [(j, r[2][-600:]) for j, r in res.items() if not r[0]]
    for j, e in bad:
        print("FAIL", *j, e)
    if wav.returncode:
        print("FAIL voice.wav", wav.stderr[-600:])
    print(f"{len(res)-len(bad)} of {len(res)} checks passed in {time.time()-t0:.0f} s")
    sys.exit(bool(bad or wav.returncode))


if __name__ == "__main__":
    main()
