"""Places a board: several annealing runs side by side, the best one is kept in placement_<board>.json.
  place.py [main|control] [seconds] [--refine]     --refine starts from the saved placement
Run with KiCad's Python (Java does the annealing)."""
import json, os, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
import dump_geom
from pick import NAME, pl
from paths import GEN

OUT = os.path.join(GEN, f"placement_{NAME}.json")
GROW = {"U": 0.35, "C": 0.2, "R": 0.2, "J": 0.3, "H": 0.3}           # room for tracks and vias around parts, mm
IRON = 0.8                                      # kept free around through-hole joints on the underside, so an iron fits, mm
RUNS = 6


def write_input(path, start):
    g = dump_geom.dump(pl.B)
    nets = sorted(pl.B.netmap())
    idx = {n: i for i, n in enumerate(nets)}
    refs = [p["ref"] for p in pl.B.parts]
    near = pl.near()
    lines = [f"{pl.W} {pl.H} {len(refs)} {len(nets)} {len(near)}"]+[f"{pl.net_weight(n)}" for n in nets]
    padno = {}
    for p in pl.B.parts:
        r = p["ref"]
        (x1, y1, x2, y2), pads = g[r]
        x1, y1, x2, y2 = pl.REACH.get(r, (x1, y1, x2, y2))
        m = GROW.get(r.rstrip("0123456789"), 0.15)
        fixed = r in pl.FIXED
        sides = 0 if p["kind"] in pl.TOP_ONLY else 1 if p["kind"] in pl.BOTTOM_ONLY else 2
        if fixed:
            x, y, rot, s = pl.FIXED[r]; rot, s = rot//90, "TB".index(s)
        elif start:
            x, y, rot, s = start[r]
        else:
            x, y, rot, s = pl.W/2, pl.H/2, 0, sides % 2
        reg = pl.REGION.get(pl.BLOCK[r], pl.ELSEWHERE)
        w = 0 if fixed else 1.0 if p["kind"] == "TP" else 6.0
        for i, q in enumerate(pads):
            padno.setdefault((r, q[0]), i)
        th = [q for q in pads if q[5]]
        rects = [(q[1]-q[3]/2-IRON, q[2]-q[4]/2-IRON, q[1]+q[3]/2+IRON, q[2]+q[4]/2+IRON) for q in th]
        if len(rects) > 4:
            rects = [(min(a[0] for a in rects), min(a[1] for a in rects), max(a[2] for a in rects), max(a[3] for a in rects))]
        if p["kind"] == "HOLE":
            rects = [(x1-m, y1-m, x2+m, y2+m)]
        f = [r, int(fixed), sides, x, y, rot, s, x1-m, y1-m, x2+m, y2+m, w, *reg, len(pads)]
        for q in pads:
            f += [q[1], q[2], int(q[5]), idx.get(p["nets"].get(q[0]), -1)]
        f.append(len(rects))
        for a in rects:
            f += a
        lines.append(" ".join(str(round(v, 4)) if isinstance(v, float) else str(v) for v in f))
    pos = {r: i for i, r in enumerate(refs)}
    for a, pa, b, pb, w in near:
        lines.append(f"{pos[a]} {padno[a, pa]} {pos[b]} {padno[b, pb]} {w}")
    open(path, "w").write("\n".join(lines)+"\n")


def main():
    secs = next((float(a) for a in sys.argv[1:] if a[0].isdigit()), 45)
    refine = "--refine" in sys.argv
    tmp = tempfile.mkdtemp(prefix="pso-place-")
    inp = os.path.join(tmp, "in.txt")
    write_input(inp, json.load(open(OUT)) if refine else None)
    subprocess.run(["javac", "-d", tmp, os.path.join(GEN, "Place.java")], check=True)

    def go(seed):
        o = os.path.join(tmp, f"out{seed}.txt")
        subprocess.run(["java", "-cp", tmp, "Place", inp, o, str(secs), str(seed)]+(["warm"] if refine else []), check=True)
        return open(o).read().splitlines()
    with ThreadPoolExecutor(RUNS) as ex:
        res = sorted(ex.map(go, range(1, RUNS+1)), key=lambda r: float(r[0].split()[2]))
    for r in res:
        print(r[0][:230])
    best = {ln.split()[0]: [float(ln.split()[1]), float(ln.split()[2]), int(ln.split()[3]), int(ln.split()[4])] for ln in res[0][1:]}
    with open(OUT, "w", newline="\n") as f:
        f.write("{\n"+",\n".join(f'"{k}": {json.dumps(v)}' for k, v in best.items())+"\n}\n")


if __name__ == "__main__":
    main()
