"""The 3D-printed case, knobs and button caps, into hardware/case. Needs CadQuery, like gen_models.py.
    python gen_case.py [--parts] [--check] [--pictures]     default: parts and checks against the joined board model

Frame: control-board mm, x right, y towards the player, z up from the control board's front face (CadQuery gets -y).
  tray     floor and walls up to the jacks' centre line, so the boards drop in from above
  lid      the flat playing surface; prints face down
  bar      raised cover over the jacks; prints face down; its front edge holds the lid's rear edge
  buttons  4 translucent strips: caps on thin springs from one rail, over the buttons and their lights
  knobs    15 mm shafts, the 20 mm dual pot, and the encoder;  switch cap for SAW / SQUARE"""
import json, os, sys, tempfile
from concurrent.futures import ProcessPoolExecutor
import cadquery as cq
import control_board, join_boards
import placement_control as pc
import placement_main as pm
from paths import GEN, HW

OUT = os.path.join(HW, "case")
FONT = "Arial"
W, H = pc.W, pc.H
FIT, WALL = 0.5, 2.5                               # board edge to wall, wall
E0 = FIT+WALL                                      # board edge to the outside
SPLIT = 7.0                                        # tray meets lid: the jacks' axis
FLOOR, Z_BOT = -17.5, -19.5                        # the lowest part on the main board ends at -16.6
CEIL, TOP = 8.0, 10.0                              # lid underside and playing surface
BAR_CEIL, BAR_TOP = 12.6, 14.6                     # jack bodies are 12.3 high
LID_REAR, BAR_FRONT = 16.0, 22.1                   # the bar's foot lies on the lid between these
JACK_X = list(pc.JACKS.values())
USB_X, USB_Z = 14.0, 1.63
CORNERS = pc.CASE
CAP_W, KEY_Y, STEP_Y = 10.8, (72.4, 84.4), (94.9, 106.9)
GAP_CAP = 0.3
RAIL = (88.4, 90.9)
GROUPS = [range(0, 4), range(4, 8), range(8, 12), range(12, 16)]
SWITCH = (pc.KNOB_X[2]+12, pc.ROW2)
ENC = pc.KNOBS["TEMPO / VALUE"]
POTS = {n: p for n, p in pc.KNOBS.items() if n != "TEMPO / VALUE"}
OLED_X, OLED_Y = 184.5, pc.ROW1+3.81               # the display's pin 1
VIEW = (OLED_X+5.1, OLED_X+29.5, OLED_Y+2.19-10.68, OLED_Y+2.19-3.1)       # x, x, y, y of the glass that may show
STAGE = [(36.0, 92.0), (36.0, 24.0), (176.0, 92.0), (206.0, 78.0), (176.0, 50.0)]       # tray posts under the control board


def V(x, y, z=0.0):
    return cq.Vector(x, -y, z)


def box(x1, x2, y1, y2, z1, z2, r=0.0):
    b = cq.Workplane("XY").box(x2-x1, y2-y1, z2-z1, centered=False).translate((x1, -y2, z1))
    return b.edges("|Z").fillet(r) if r else b


def cyl(x, y, d, z1, z2):
    return cq.Workplane("XY").circle(d/2).extrude(z2-z1).translate((x, -y, z1))


def cone(x, y, d1, d2, z1, z2):
    return cq.Workplane("XY").add(cq.Solid.makeCone(d1/2, d2/2, z2-z1)).translate((x, -y, z1))


def cyl_y(y1, y2, x, z, d):
    return cq.Workplane("XZ").circle(d/2).extrude(y2-y1).translate((x, -y1, z))


def shell(grow, r, z1, z2, y1=None, y2=None):
    b = box(-grow, W+grow, -grow, H+grow, z1, z2, r)
    if y1 is not None:
        b = b.intersect(box(-50, W+50, y1, y2, z1-1, z2+1))
    return b


def text(s, size, x, y, z, up=True, depth=0.5, halign="center"):
    """Letters to cut `depth` into a face at z that looks up (or down, mirrored so it reads from below)."""
    if not Body.letters:
        return None
    make = lambda d: cq.Workplane("XY").text(s, size, d, font=FONT, kind="bold", halign=halign, valign="center")
    t = make(depth+0.2)
    if not up:
        t = t.mirror("YZ")
    else:
        Body.words += make(depth).translate((x, -y, z-depth)).vals()
    return t.translate((x, -y, z-depth if up else z-0.2))


class Body:
    """Collects what is added and cut, in order, and does each run of cuts in one go (much faster)."""
    letters, words = True, []                       # words: the same letters as solid inlays

    def __init__(self, shape):
        self.s, self.plus, self.minus = shape.val(), [], []

    def flush(self):
        if self.plus:
            self.s = self.s.fuse(*self.plus)
        if self.minus:
            self.s = self.s.cut(*self.minus)
        self.plus, self.minus = [], []

    def union(self, w):
        if self.minus:
            self.flush()
        self.plus.append(w.val()); return self

    def cut(self, w):
        if w is not None:
            self.minus += w.vals()
        return self

    def done(self):
        self.flush()
        return cq.Workplane("XY").newObject([self.s.Solids()[0] if len(self.s.Solids()) == 1 else self.s])


def tray():
    t = shell(E0, 6, Z_BOT, SPLIT).edges("<Z").chamfer(1.0).cut(shell(FIT, 3.5, FLOOR, SPLIT+1))
    t = Body(t)
    for x, y in CORNERS:
        t = t.union(cyl(x, y, 8.0, FLOOR, -pc_t()).intersect(shell(E0, 6, FLOOR, 0)))
    for x, y in STAGE:
        t = t.union(cyl(x, y, 5.0, FLOOR, -pc_t()-0.1)).union(cone(x, y, 9, 5, FLOOR, FLOOR+2))
    for x, y in pc.SPACERS:                                          # just under the spacer screws' heads
        t = t.union(cyl(x, y, 8.0, FLOOR, -16.95))
    for x, y in CORNERS:                                             # countersunk M3 x 12 from below
        t = t.cut(cyl(x, y, 6.6, Z_BOT-1, -7.6)).cut(cone(x, y, 6.6, 3.4, -7.6, -6.0)).cut(cyl(x, y, 3.4, -6.1, 1))
    for x in JACK_X:
        t = t.cut(cyl_y(-E0-1, 0.0, x, SPLIT, 6.7))
    t = t.cut(box(USB_X-6.6, USB_X+6.6, -E0-1, 0, USB_Z-3.7, USB_Z+3.7).edges("|Y").fillet(3.0))
    t = t.cut(box(USB_X-5.0, USB_X+5.0, -FIT-0.5, 0, USB_Z, SPLIT+1))                       # lets the socket pass on its way down
    place = json.load(open(os.path.join(GEN, "placement_main.json")))
    for ref, label, d in (("RV1", None, 4.0), ("RV2", None, 4.0), ("SW1", "RESET", 3.0), ("SW2", "BOOT", 3.0)):
        x, y = place[ref][0]+pc.MAIN_AT[0], place[ref][1]+pc.MAIN_AT[1]
        label = label or {"T_FB": "RESONANCE", "T_VTRIM": "VCA NULL"}.get(pm.PARTS[ref]["name"], pm.PARTS[ref]["name"])
        t = t.cut(cyl(x, y, d, Z_BOT-1, FLOOR+1)).cut(text(label, 3.0, x, y+5, Z_BOT, up=False, depth=0.4))
    for x0 in (22, 178):                                             # air for the regulators
        for i in range(6):
            t = t.cut(box(x0+6*i, x0+6*i+2.4, 34, 64, Z_BOT-1, FLOOR+1, 1.15))
    for x, y in ((22, 14), (W-22, 14), (22, H-14), (W-22, H-14)):    # rubber feet
        t = t.cut(cyl(x, y, 10.6, Z_BOT-1, Z_BOT+0.6))
    return t.cut(text("paraSynth One", 7, W/2, 100, Z_BOT, up=False, depth=0.4)).done()


def pc_t():
    return join_boards.PCB_T


def holes(col, rows=("key", "step")):
    x = pc.COL[col]; g = GAP_CAP
    out = []
    if "key" in rows and col in pc.KEY_COL.values():
        out.append((x-CAP_W/2-g, x+CAP_W/2+g, KEY_Y[0]-g, KEY_Y[1]+g))
    out.append((x-CAP_W/2-g, x+CAP_W/2+g, STEP_Y[0]-g, STEP_Y[1]+g))
    return out


def pegs(group):
    xs = [pc.COL[c] for c in group]
    return [(xs[0]+6.75, sum(RAIL)/2), (xs[2]+6.75, sum(RAIL)/2)]


def lid():
    t = shell(E0, 6, CEIL, TOP, LID_REAR, 200).union(shell(E0, 6, SPLIT, TOP, LID_REAR, 200).cut(shell(FIT, 3.5, 0, 50)))
    # tongue inside the tray's wall: left, front, right
    t = t.union(shell(FIT-0.15, 3.35, SPLIT-2.3, CEIL, LID_REAR+1, 200).cut(shell(-0.85, 2.2, 0, 50)))
    t = Body(t)
    for x, y in CORNERS[2:]:
        t = t.union(cyl(x, y, 8.6, 0.15, CEIL).intersect(shell(FIT-0.15, 3.35, 0, 20)))
    for c in range(15):                                              # walls between the lights
        x = (pc.COL[c]+pc.COL[c+1])/2
        t = t.union(box(x-0.6, x+0.6, 95.5, 107.5, 2.7, CEIL))
        if c not in (7, 8, 9, 10, 11):
            t = t.union(box(x-0.6, x+0.6, 72.0, 84.0, 2.7, CEIL))
    v = VIEW
    t = t.union(box(v[0]-1.4, v[1]+1.4, v[2]-1.4, v[3]+1.4, 5.5, CEIL))                       # frame down to the display's glass
    t = t.cut(box(v[0], v[1], v[2], v[3], 0, 20))
    t = t.cut(box(OLED_X-1.4, OLED_X+1.4, OLED_Y-9.0, OLED_Y+1.4, 0, 9.0))                    # tips of the display's pins
    w = lambda d, z: cq.Wire.makePolygon([V(v[0]-d, v[2]-d, z), V(v[1]+d, v[2]-d, z), V(v[1]+d, v[3]+d, z), V(v[0]-d, v[3]+d, z)], close=True)
    t = t.cut(cq.Workplane("XY").add(cq.Solid.makeLoft([w(0, TOP-1.6), w(1.61, TOP+0.01)], True)))
    for x, y in POTS.values():
        t = t.cut(cyl(x, y, 11.0, 0, 20))
    t = t.cut(cyl(*ENC, 7.6, 0, 20))
    t = t.cut(box(SWITCH[0]-3.8, SWITCH[0]+3.8, SWITCH[1]-2.8, SWITCH[1]+2.8, 0, 20, 0.8))
    for c in range(16):
        for h in holes(c):
            t = t.cut(box(*h, 0, 20, 0.9))
    for g in GROUPS:
        for x, y in pegs(g):
            t = t.union(cyl(x, y, 2.4, 5.4, CEIL))
    for x, y in CORNERS[2:]:                                         # heat-set inserts, 4 mm long
        t = t.cut(cyl(x, y, 4.0, 0, 5.2)).cut(cyl(x, y, 3.2, 5.1, 7.2))
    for x in BAR_PEGS:
        t = t.cut(cyl(x, BAR_PEG_Y, 3.3, 0, 20))
    for n, (x, y) in pc.KNOBS.items():
        t = t.cut(text({"TEMPO / VALUE": "TEMPO"}.get(n, n), 2.7, x, y-10.6, TOP))
    t = t.cut(text("SAW", 2.4, SWITCH[0]-7.4, SWITCH[1], TOP)).cut(text("SQR", 2.4, SWITCH[0]+7.4, SWITCH[1], TOP))
    for n, c in pc.KEY_COL.items():
        t = t.cut(text(n, 2.1, pc.COL[c], 87.2, TOP))
    for i, x in enumerate(pc.COL):
        t = t.cut(text(str(i+1), 2.5, x, 92.3, TOP))
    return t.cut(text("paraSynth One", 5.0, (pc.COL[8]+pc.COL[11])/2, 78.6, TOP)).done()


BAR_PEGS, BAR_PEG_Y = [66.0, 117.5, 165.0], 19.2


def bar():
    """Profile seen from the right, y towards the player."""
    prof = [(-E0, SPLIT), (-E0, BAR_TOP-0.8), (-E0+0.8, BAR_TOP), (BAR_FRONT-(BAR_TOP-TOP), BAR_TOP), (BAR_FRONT, TOP), (-FIT, TOP), (-FIT, SPLIT)]
    t = cq.Workplane("YZ").polyline([(-y, z) for y, z in prof]).close().extrude(W+2*E0).translate((-E0, 0, 0))
    t = t.intersect(shell(E0, 6, 0, 50))
    t = t.union(shell(E0, 6, SPLIT, TOP+0.5, -20, LID_REAR-0.1).cut(shell(FIT, 3.5, 0, 50)))
    t = Body(t.cut(box(-FIT, W+FIT, -FIT, LID_REAR+0.1, 0, BAR_CEIL, 3.0)))
    for x, y in CORNERS[:2]:
        t = t.union(cyl(x, y, 8.6, 0.15, BAR_CEIL).intersect(shell(FIT-0.15, 3.35, 0, 20)))
        t = t.cut(cyl(x, y, 4.0, 0, 5.2)).cut(cyl(x, y, 3.2, 5.1, 7.2))
    for x in BAR_PEGS:
        t = t.union(cyl(x, BAR_PEG_Y, 3.0, CEIL+0.2, TOP+0.5))
    for x in JACK_X:
        t = t.cut(cyl_y(-E0-1, 0.0, x, SPLIT, 6.7))
    for n, x in list(pc.JACKS.items())+[("USB", USB_X)]:
        t = t.cut(text(n, 2.9, x, 8.5, BAR_TOP))
    return t.done()


def strip(group):
    z0 = 6.6
    xs = [pc.COL[c] for c in group]
    t = box(xs[0]-3, xs[-1]+3, *RAIL, z0, CEIL-0.1)
    for x, y in pegs(group):
        t = t.union(cyl(x, y, 5.6, z0, CEIL-0.1)).cut(cyl(x, y, 2.8, 0, 20))
    for c in group:
        x = pc.COL[c]
        rows = [(STEP_Y, pc.STEPS_Y, RAIL[1], STEP_Y[0])]
        if c in pc.KEY_COL.values():
            rows.append((KEY_Y, pc.KEYS_Y, KEY_Y[1], RAIL[0]))
        for ys, stem, a, b in rows:
            cap = box(x-CAP_W/2, x+CAP_W/2, *ys, z0, 12.0, 0.8).faces(">Z").edges().chamfer(0.5)
            led = stem-pc.LED_UP
            cap = cap.cut(cyl(x, stem, 4.0, 0, 8.65))                                   # rests on the button's stem
            cap = cap.cut(box(x-4.2, x+4.2, led-1.3, led+3.0, 0, 10.8))                 # light well, 1.2 mm of plastic above it
            t = t.union(cap).union(box(x-1.2, x+1.2, a-0.2, b+0.2, z0, z0+0.6))         # the spring
    return t


def knob(kind):
    """Centred on its shaft; pointer towards the rear at mid-turn, opposite the shaft's flat."""
    d, z1, z2, tip, flat, hub = {"pot": (14.0, 10.7, 22.0, 15.0, 6.0, 8.5), "dual": (14.0, 10.7, 22.0, 20.0, 7.0, 8.5),
                                 "encoder": (17.0, 12.3, 26.8, 24.5, 10.0, None)}[kind]
    k = cyl(0, 0, d, z1, z2).faces(">Z").edges().chamfer(0.8)
    n = 16
    for i in range(n):                                                                   # grip
        k = k.cut(cyl(d/2+0.55, 0, 2.2, z1+1.5, z2-1.6).rotate((0, 0, 0), (0, 0, 1), 360/n*(i+0.5)+90))
    if hub:
        k = k.union(cyl(0, 0, 10.2, hub, z1))
    bore = cyl(0, 0, 6.15, 0, tip+0.4).cut(box(-5, 5, 1.6, 6, tip-flat+0.3, tip+1))      # the flat faces the player
    k = k.cut(bore).cut(cyl(0, 0, 8.4, 0, 13.4) if kind == "encoder" else cone(0, 0, 7.2, 6.0, hub-0.01, hub+0.6))
    return k.cut(box(-0.7, 0.7, -d, -d/2+4.8, z2-0.8, z2+1)).cut(box(-0.7, 0.7, -d, -d/2+0.7, z1+1.5, z2+1)) if kind != "encoder" else k


def switch_cap(side=-1):
    x, y = SWITCH[0]+side, SWITCH[1]
    t = box(x-5.6, x+5.6, y-3.9, y+3.9, 6.5, 7.8, 0.6).union(box(x-2.4, x+2.4, y-2.4, y+2.4, 7.7, 12.2, 0.6).faces(">Z").edges().chamfer(0.5))
    return t.cut(box(x-1.08, x+1.08, y-1.08, y+1.08, 0, 9.0))


MAKE = {"tray": (tray,), "lid": (lid,), "bar": (bar,), "switch_cap": (switch_cap,), **{f"buttons_{i+1}": (strip, g) for i, g in enumerate(GROUPS)},
        **{"knob_"+n: (knob, n) for n in ("pot", "dual", "encoder")}}


def make(name):
    """Builds one part, writes its STL and STEP, and returns what went wrong."""
    f, *a = MAKE[name]
    Body.words = []
    s = f(*a); q = print_pose(name, s); b = q.val().BoundingBox(); bodies = len(q.solids().vals()); errs = []
    if bodies != 1 or not q.val().isValid():
        errs.append(f"{name}: {bodies} bodies, valid {q.val().isValid()}")
    if max(b.xlen, b.ylen) > 250:
        errs.append(f"{name} doesn't fit the bed: {b.xlen:.0f} x {b.ylen:.0f}")
    cq.exporters.export(q, os.path.join(OUT, name+".stl"), tolerance=0.03, angularTolerance=0.2)
    cq.exporters.export(s, os.path.join(OUT, name+".step"))
    if Body.words:                                                   # same place as in the part, so a slicer lines them up
        w = cq.Workplane("XY").newObject([cq.Compound.makeCompound(Body.words)])
        cq.exporters.export(w, os.path.join(OUT, name+"_labels.step"))
        c = s.rotate((0, 0, 0), (1, 0, 0), 180).val().BoundingBox()
        w = w.rotate((0, 0, 0), (1, 0, 0), 180).translate((-c.center.x, -c.center.y, -c.zmin))
        cq.exporters.export(w, os.path.join(OUT, name+"_labels.stl"), tolerance=0.03, angularTolerance=0.2)
    return f"{name}: {b.xlen:.1f} x {b.ylen:.1f} x {b.zlen:.1f} mm, {q.val().Volume()/1000*1.25:.0f} g solid", errs


def plain(name):
    """The same part without engraving, for the checks."""
    Body.letters = False
    f, *a = MAKE[name]
    return f(*a)


def placed(p):
    """Every printed piece where it goes: {name: (shape, kind)}."""
    out = {n: (s.val(), n) for n, s in p.items() if not n.startswith("knob")}
    for n, (x, y) in pc.KNOBS.items():
        k = "encoder" if n == "TEMPO / VALUE" else "dual" if n == "RESONANCE" else "pot"
        out["knob "+n] = (p["knob_"+k].val().moved(cq.Location((x, -y, 0))), "knob_"+k)
    return out


# ---------------------------------------------------------------- checks
CHUNKS = 3


def overlap(job):
    """Volume shared by two shapes stored as BREP files, the second one moved; looks at every CHUNKS-th body of the second."""
    a, b, name, move, part = job
    A, B = cq.Shape.importBrep(a), cq.Shape.importBrep(b).moved(cq.Location(move))
    ab, hits = A.BoundingBox(), []
    near = [(s, q) for s, q in ((s, s.BoundingBox()) for s in (B.Solids()[part::CHUNKS] if len(B.Solids()) > 50 else B.Solids()))
            if q.xmin < ab.xmax and ab.xmin < q.xmax and q.ymin < ab.ymax and ab.ymin < q.ymax and q.zmin < ab.zmax and ab.zmin < q.zmax]
    if not near:
        return hits
    v = sum(x.Volume() for x in A.intersect(cq.Compound.makeCompound([s for s, _ in near])).Solids()) if len(near) > 1 else 1.0
    if v < 0.02:                                                     # all of them at once first; one by one only if something touches
        return hits
    for s, q in near:
        c = A.intersect(s); v = sum(x.Volume() for x in c.Solids())
        if v > 0.02:
            k = c.BoundingBox()
            hits.append(f"{name}: {v:.2f} mm3 at x {k.xmin:.1f}..{k.xmax:.1f} y {-k.ymax:.1f}..{-k.ymin:.1f} z {k.zmin:.1f}..{k.zmax:.1f}")
    return hits


def check(p, tmp):
    boards = cq.Compound.makeCompound([join_boards.load(n) for n in ("control", "main")]+[join_boards.spacer(*s) for s in join_boards.SPACERS])
    put, jobs, still = placed(p), [], (0, 0, 0)
    def save(s, n):
        f = os.path.join(tmp, n.replace("/", "_").replace(" ", "_")+".brep"); s.exportBrep(f); return f
    fb = save(boards, "boards")
    files = {n: save(s, n) for n, (s, _) in put.items()}
    names = list(put)
    jobs = [(files[n], fb, n+" and the boards", still) for n in names]
    jobs += [(files[a], files[b], f"{a} and {b}", still) for i, a in enumerate(names) for b in names[:i]]
    jobs += [(files["tray"], fb, f"tray and the boards on their way down, {dz} mm up", (0, 0, dz)) for dz in (3, 8, 14)]
    jobs += [(files[n], fb, f"{n} and the boards going into the lid, {dz} mm to go", (0, 0, -dz)) for n in ("lid", "bar") for dz in (2, 5, 9, 14)]
    jobs += [(files[q], files[n], f"pressed {n} and {q}", (0, 0, -0.35)) for n in names if n.startswith("buttons") for q in ("lid", "tray")]
    jobs += [(files["lid"], files["switch_cap"], "switch cap at the right and the lid", (2, 0, 0)),
             (files["lid"], files["knob TEMPO / VALUE"], "pressed encoder knob and the lid", (0, 0, -1.5))]
    split = [(*j, k) for j in jobs for k in range(CHUNKS if j[1] == fb else 1)]
    with ProcessPoolExecutor(10) as ex:
        hits = [h for r in ex.map(overlap, split) for h in r]
    return hits, len(jobs)


FLIP = {"lid", "bar"}


def print_pose(name, s):
    if name in FLIP or name.startswith("knob"):
        s = s.rotate((0, 0, 0), (1, 0, 0), 180)
    b = s.val().BoundingBox()
    return s.translate((-b.center.x, -b.center.y, -b.zmin))


# ---------------------------------------------------------------- pictures
CASE_C, BAR_C, CAP_C, KNOB_C = (.13, .14, .16), (.13, .14, .16), (.62, .80, .98), (.86, .87, .88)


def render(items, path, eye, focus, size=(1800, 1100), zoom=1.0):
    """items: (shape, colour). Drawn at twice the size and scaled down."""
    import numpy as np
    import vtk
    from vtk.util.numpy_support import numpy_to_vtk, numpy_to_vtkIdTypeArray
    ren = vtk.vtkRenderer(); ren.SetBackground(.93, .94, .95)
    for shp, rgb in items:
        verts, tris = shp.tessellate(0.05, 0.25)
        if not tris:
            continue
        pts = vtk.vtkPoints(); pts.SetData(numpy_to_vtk(np.array([(v.x, v.y, v.z) for v in verts]), deep=True))
        t = np.array(tris, dtype=np.int64); ca = vtk.vtkCellArray()
        ca.SetData(numpy_to_vtkIdTypeArray(np.arange(0, 3*len(t)+1, 3, dtype=np.int64), deep=True), numpy_to_vtkIdTypeArray(t.ravel(), deep=True))
        pd = vtk.vtkPolyData(); pd.SetPoints(pts); pd.SetPolys(ca)
        nm = vtk.vtkPolyDataNormals(); nm.SetInputData(pd); nm.SetFeatureAngle(35); nm.SplittingOn()
        mp = vtk.vtkPolyDataMapper(); mp.SetInputConnection(nm.GetOutputPort())
        ac = vtk.vtkActor(); ac.SetMapper(mp); q = ac.GetProperty()
        q.SetColor(*rgb); q.SetAmbient(.25); q.SetDiffuse(.75); q.SetSpecular(.2); q.SetSpecularPower(25); ren.AddActor(ac)
    kit = vtk.vtkLightKit(); kit.SetKeyLightIntensity(1.1); kit.AddLightsToRenderer(ren)
    cam = ren.GetActiveCamera(); cam.SetPosition(*eye); cam.SetFocalPoint(*focus); cam.SetViewUp(0, 0, 1) if abs(eye[0]-focus[0])+abs(eye[1]-focus[1]) > 1 else cam.SetViewUp(0, 1, 0)
    cam.SetViewAngle(24); ren.ResetCamera(); cam.Zoom(zoom); ren.ResetCameraClippingRange()
    win = vtk.vtkRenderWindow(); win.SetOffScreenRendering(1); win.AddRenderer(ren); win.SetSize(size[0]*2, size[1]*2); win.Render()
    grab = vtk.vtkWindowToImageFilter(); grab.SetInput(win); grab.ReadFrontBufferOff(); grab.Update()
    small = vtk.vtkImageResize(); small.SetInputConnection(grab.GetOutputPort()); small.SetOutputDimensions(*size, 1); small.InterpolateOn()
    wr = vtk.vtkPNGWriter(); wr.SetFileName(path); wr.SetInputConnection(small.GetOutputPort()); wr.Write()


def board_items(name, dz=0.0):
    b = join_boards.load(name).moved(cq.Location((0, 0, dz)))
    out = []
    for s in b.Solids():
        q = s.BoundingBox()
        out.append((s, (.10, .38, .22) if q.xlen*q.ylen > 5000 else (.05, .05, .07) if q.zlen > 6 else (.35, .36, .38)))
    return out


def picture(which):
    p = {n: cq.importers.importStep(os.path.join(OUT, n+".step")) for n in MAKE}
    put = placed(p)
    col = lambda k: CAP_C if k.startswith("buttons") else KNOB_C if k.startswith("knob") or k == "switch_cap" else BAR_C if k == "bar" else CASE_C
    f = lambda n: os.path.join(HW, "..", "docs", "images", f"case_{n}.png")
    mid = (W/2, -H/2, 0)
    if which == "exploded":
        up = lambda n, k: -45 if n == "tray" else 95 if k.startswith("knob") else 62 if n == "bar" else 45 if n == "lid" else 26
        items = [(s.moved(cq.Location((0, 0, up(n, k)))), col(k)) for n, (s, k) in put.items()]+board_items("control")+board_items("main", -18)
        return render(items, f(which), (W/2-140, -520, 330), mid, (1800, 1500))
    items = [(s, col(k)) for n, (s, k) in put.items()]
    items += [(cq.importers.importStep(os.path.join(OUT, n+"_labels.step")).combine().val().moved(cq.Location((0, 0, 0.02))), (1, 1, 1)) for n in ("lid", "bar")]
    if which == "underside":
        return render(items, f(which), (W/2-100, -300, -420), mid)
    items += board_items("control")
    return render(items, f(which), *{"case": ((W/2-150, -430, 330), mid), "top": ((W/2, -H/2, 600), mid), "rear": ((W/2+140, 380, 230), mid)}[which], zoom=1.25)


def main():
    os.makedirs(OUT, exist_ok=True)
    errs, what = [], [a for a in sys.argv[1:] if a in ("--parts", "--check", "--pictures")] or ["--parts", "--check"]
    n = 0
    with ProcessPoolExecutor(8) as ex:
        made = [ex.submit(make, n) for n in MAKE] if "--parts" in what else []
        bare = {n: ex.submit(plain, n) for n in MAKE} if "--check" in what else {}
        for m in made:
            line, e = m.result(); print(line, flush=True); errs += e
        p = {n: b.result() for n, b in bare.items()}
        if "--pictures" in what:
            list(ex.map(picture, ("case", "top", "rear", "exploded", "underside"))); print("pictures drawn")
    if p:
        with tempfile.TemporaryDirectory() as t:
            hits, n = check(p, t)
        errs += hits
    if errs:
        print("\n".join(errs[:60])); sys.exit(f"case FAILED: {len(errs)} problems")
    if p:
        print(f"case OK: {n} pairs of parts checked, none touch")


if __name__ == "__main__":
    main()
