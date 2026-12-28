"""Compares the shared stencil with the boards. Run with KiCad's Python after make_stencil.py.
  Expected openings come from the .kicad_pcb files, not from the gerbers the stencil was made of. Every opening must match one pad
  in place and shape, every pasted pad must have its opening, and all must lie inside their own board. Arguments, both optional: a picture to draw, another stencil file to check."""
import math, os, re, sys, zipfile
import pcbnew
from PIL import Image, ImageChops, ImageDraw
from paths import HW
import placement_control as pc, placement_main as pm

GAP, S = 10.0, 200                                              # S: pixels per mm when two shapes are compared
errs = []


def circle(x, y, r, n=64):
    return [(x+r*math.cos(2*math.pi*k/n), y+r*math.sin(2*math.pi*k/n)) for k in range(n)]


def gerber(text):
    """Openings as lists of polygons that add up to the shape."""
    macros = {m[1]: m[2] for m in re.finditer(r"%AM(\w+)\*\n(.*?)%", text, re.S)}
    shapes = {}
    for n, shape, args in re.findall(r"%ADD(\d+)([A-Za-z]\w*),([^*]*)\*%", text):
        a = [float(v) for v in args.split("X")]
        if shape == "R":
            w, h = a[0]/2, a[1]/2; polys = [[(-w, -h), (w, -h), (w, h), (-w, h)]]
        elif shape in macros:
            polys = []
            for prim in macros[shape].replace("\n", "").split("*"):
                if not prim or prim.startswith("0"):
                    continue
                v = []
                for term in prim.split(","):
                    v.append(sum(a[int(t[1:])-1] if t[0] == "$" else float(t) for t in term.split("+")))
                if v[0] == 4:
                    pts, rot = v[3:-1], math.radians(v[-1])
                    polys.append([(x*math.cos(rot)-y*math.sin(rot), x*math.sin(rot)+y*math.cos(rot)) for x, y in zip(pts[::2], pts[1::2])])
                elif v[0] == 1:
                    polys.append(circle(v[3], v[4], v[2]/2))
                elif v[0] == 20:
                    w, x1, y1, x2, y2 = v[2:7]; d = math.hypot(x2-x1, y2-y1)
                    if d:
                        nx, ny = -(y2-y1)/d*w/2, (x2-x1)/d*w/2
                        polys.append([(x1+nx, y1+ny), (x2+nx, y2+ny), (x2-nx, y2-ny), (x1-nx, y1-ny)])
                else:
                    raise SystemExit(f"shape code {v[0]} not known")
        else:
            raise SystemExit(f"aperture {shape} not known")
        shapes[n] = polys
    out, cur = [], None
    for l in text.splitlines():
        if re.fullmatch(r"D\d\d+\*", l):
            cur = shapes[l[1:-1]]
        elif m := re.fullmatch(r"X(-?\d+)Y(-?\d+)D03\*", l):
            x, y = int(m[1])/1e6, int(m[2])/1e6
            out.append([[(px+x, py+y) for px, py in p] for p in cur])
    return out


def pads(board, pl, layer, to):
    """Pasted pads of a board as polygons, in stencil coordinates."""
    b, out = pcbnew.LoadBoard(os.path.join(HW, board, f"parasynth_{board}.kicad_pcb")), []
    for f in b.GetFootprints():
        for p in f.Pads():
            if not p.IsOnLayer(layer):
                continue
            s = pcbnew.SHAPE_POLY_SET(); m = p.GetSolderPasteMargin(layer)
            assert m.x == m.y, (f.GetReference(), "uneven paste margin")
            p.TransformShapeToPolygon(s, layer, m.x, pcbnew.FromMM(0.002), pcbnew.ERROR_INSIDE)
            polys = []
            for i in range(s.OutlineCount()):
                o = s.Outline(i)
                polys.append([to(pcbnew.ToMM(o.CPoint(k).x)-pl.OX, pcbnew.ToMM(o.CPoint(k).y)-pl.OY) for k in range(o.PointCount())])
            out.append((f"{board} {f.GetReference()}.{p.GetNumber()}", polys))
        if any(g.IsOnLayer(layer) for g in f.GraphicalItems()):
            errs.append(f"{board} {f.GetReference()} has a drawing on the paste layer that this check does not know")
    return out


def box(polys):
    xs, ys = [x for p in polys for x, _ in p], [y for p in polys for _, y in p]
    return min(xs), min(ys), max(xs), max(ys)


def pixels(polys, b):
    im = Image.new("L", (int((b[2]-b[0])*S)+5, int((b[3]-b[1])*S)+5)); d = ImageDraw.Draw(im)
    for p in polys:
        d.polygon([((x-b[0])*S+2, (y-b[1])*S+2) for x, y in p], fill=255)
    return im


z = zipfile.ZipFile(sys.argv[2] if len(sys.argv) > 2 else os.path.join(HW, "fab", "stencil_both_boards.zip"))
have = gerber(z.read("parasynth_stencil-F_Paste.gtp").decode())
right = pc.W+GAP
# board x runs right and y runs down as seen from the front; the main board is seen from its underside, so its x runs left
want = pads("control", pc, pcbnew.F_Paste, lambda x, y: (x, pc.H-y)) + \
       pads("main", pm, pcbnew.B_Paste, lambda x, y: (right+pm.W-x, (pc.H-pm.H)/2+pm.H-y))
free, worst = {i: box(o) for i, o in enumerate(have)}, 0.0
areas = {"control": (0, 0, pc.W, pc.H), "main": (right, (pc.H-pm.H)/2, right+pm.W, (pc.H+pm.H)/2)}
edge = {k: 1e9 for k in areas}
for name, polys in want:
    b = box(polys)
    i = min(free, key=lambda i: max(abs(p-q) for p, q in zip(free[i], b)), default=None)
    if i is None or max(abs(p-q) for p, q in zip(free[i], b)) > 0.006:
        errs.append(f"{name} has no opening of its size in its place"); continue
    del free[i]
    A, B = pixels(polys, b), pixels(have[i], b)
    diff = ImageChops.difference(A, B).histogram()[-1]/max(1, A.histogram()[-1])
    worst = max(worst, diff)
    if diff > 0.03:                                               # one pixel, 0.005 mm, round a 0.3 mm wide pad is 2%
        errs.append(f"{name}: the opening has another shape ({diff:.1%} of its area)")
    a = areas[name.split()[0]]
    edge[name.split()[0]] = min(edge[name.split()[0]], b[0]-a[0], b[1]-a[1], a[2]-b[2], a[3]-b[3])
errs += [f"opening at {b[0]:.2f},{b[1]:.2f} belongs to no pad" for b in free.values()]
errs += [f"{k}: an opening is over the board edge" for k, v in edge.items() if v < 0]
b = [min(box(o)[0] for o in have), min(box(o)[1] for o in have), max(box(o)[2] for o in have), max(box(o)[3] for o in have)]
if len(sys.argv) > 1:
    k = 8; W, H = right+pm.W, pc.H
    im = Image.new("RGB", (int((W+20)*k), int((H+20)*k)), "#d5d8dc"); d = ImageDraw.Draw(im)
    for x0, y0, x1, y1 in areas.values():
        d.rounded_rectangle([(x0+10)*k, (H-y1+10)*k, (x1+10)*k, (H-y0+10)*k], 3*k, outline="#2b6cb0", width=3)
    for o in have:
        for p in o:
            d.polygon([((x+10)*k, (H-y+10)*k) for x, y in p], fill="#111111")
    im.save(sys.argv[1])
print(f"{len(want)} pasted pads, {len(have)} openings, largest shape difference {worst:.2%}, all openings within {b[2]-b[0]:.1f} x {b[3]-b[1]:.1f} mm; "
      f"nearest to the board edge: control {edge['control']:.1f} mm, main {edge['main']:.1f} mm")
print("\n".join(errs[:20]) or "stencil OK")
sys.exit(bool(errs))
