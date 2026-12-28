"""The 3D-printed case, knobs and button caps, into hardware/case. Needs CadQuery, like gen_models.py.
    python gen_case.py [--parts] [--check] [--pictures]     default: parts and checks against the joined board model

Frame: control-board mm, x right, y towards the player, z up from the control board's front face (CadQuery gets -y).
  tray     floor and walls up to the jacks' centre line, so the boards drop in from above
  lid      the flat playing surface; prints face down
  bar      raised cover over the jacks; prints face down; its front edge holds the lid's rear edge
  buttons  6 translucent strips: narrow keys and round lenses on thin springs from one rail, over the buttons and their lights.
           1 and 2 carry the white keys and steps 1 to 8, 3 and 4 steps 9 to 16; the sharps are a strip of their own, so they can be black
  knobs    15 mm shafts, the 20 mm dual pot, and the encoder;  switch cap for SAW / SQUARE
Look: early-1980s silver box with black print. The print is 0.5 mm deep, and also comes as separate solids for a second colour."""
import json, math, os, sys, tempfile
from concurrent.futures import ProcessPoolExecutor
import cadquery as cq
import control_board, join_boards
import placement_control as pc
import placement_main as pm
from paths import GEN, HW

OUT = os.path.join(HW, "case")
FONT, TITLE_FONT = "Arial", "Franklin Gothic Medium"       # a variable font such as Bahnschrift hangs the modeller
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
R_OUT = 2.5                                        # outer corners
KEY_W, KEY_L = 6.6, (-2.5, 5.9)                    # the keys above the lid, from their button's middle
LENS_D, LENS_TOP, KEY_TOP = 4.4, 10.7, 12.6
GAP_CAP = 0.3
SWAP = 10.8                                        # above this height the strips are only keys: change filament here
BACK, FRONT = (88.4, 90.9), (110.4, 112.9)         # rails: between the upper and lower keys, and between those and the steps
C, S, WHITE = pc.COL, control_board.STEPS, ("C", "D", "E", "F", "G", "A", "B", "HIGH C")
STRIPS = {"buttons_1": ([*WHITE[:4], *S[:4]], FRONT, (C[0]+pc.PITCH/2, C[2]+pc.PITCH/2)), "buttons_2": ([*WHITE[4:], *S[4:8]], FRONT, (C[4]+pc.PITCH/2, C[6]+pc.PITCH/2)),
          "buttons_3": (S[8:12], FRONT, (C[8]+pc.PITCH/2, C[10]+pc.PITCH/2)), "buttons_4": (S[12:], FRONT, (C[12]+pc.PITCH/2, C[14]+pc.PITCH/2)),
          "buttons_black": (["C#", "D#", "F#", "G#", "A#"], BACK, (C[1], C[4])),
          "buttons_right": (control_board.KEYS, BACK, (C[9]+pc.PITCH/2, C[11]+pc.PITCH/2, C[14]+pc.PITCH/2))}
SWITCH = (pc.KNOB_X[2]+12, pc.ROW2)
ENC = pc.KNOBS["TEMPO / VALUE"]
POTS = {n: p for n, p in pc.KNOBS.items() if n != "TEMPO / VALUE"}
OLED_X, OLED_Y = 184.5, pc.ROW1+3.81               # the display's pin 1
VIEW = (OLED_X+5.1, OLED_X+29.5, OLED_Y+2.19-10.68, OLED_Y+2.19-3.1)       # x, x, y, y of the glass that may show
STAGE = [(36.0, 92.0), (36.0, 24.0), (176.0, 92.0), (206.0, 78.0), (176.0, 50.0), (42.2, 126.0), (117.8, 126.0), (193.4, 126.0)]       # tray posts under the control board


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
    make = lambda d: letters(s, size, d, halign)
    if up:
        return ink(lambda d: make(d).translate((x, -y, 0)), z, depth)
    return make(depth+0.2).mirror("YZ").translate((x, -y, z-0.2))


def letters(s, size, d, halign="center", font=FONT):
    return cq.Workplane("XY").text(s, size, d, font=font, kind="bold", halign=halign, valign="center")


def ink(make, z, depth=0.5):
    """A printed area: make(d) draws it d thick from z = 0. Returns what to cut from the face at z; the same shape is kept for the second colour."""
    if not Body.letters:
        return None
    Body.words += make(depth).translate((0, 0, z-depth)).vals()
    return make(depth+0.2).translate((0, 0, z-depth))


def joined(shapes):
    first, *rest = [w.val() for w in shapes]
    return cq.Workplane("XY").newObject([first.fuse(*rest) if rest else first])


def apart(shapes):
    """Shapes that don't touch each other, as one."""
    return cq.Workplane("XY").newObject([cq.Compound.makeCompound([v for w in shapes for v in w.vals()])])


def stroke(points, d, w=0.5):
    """Line of width w through points, square ends."""
    out = []
    for (xa, ya), (xb, yb) in zip(points, points[1:]):
        b = cq.Workplane("XY").box(math.hypot(xb-xa, yb-ya)+w, w, d, centered=(True, True, False))
        out.append(b.rotate((0, 0, 0), (0, 0, 1), -math.degrees(math.atan2(yb-ya, xb-xa))).translate(((xa+xb)/2, -(ya+yb)/2, 0)))
    return joined(out)


def dial(x, y):
    """Dark ring round a pot's knob, and marks over its 300 degrees."""
    def make(d):
        out = [cyl(x, y, 15.8, 0, d).cut(cyl(x, y, 10.9, -1, d+1))]
        for i in range(11):
            a = math.radians(-150+30*i); u, v = math.sin(a), -math.cos(a); r = 9.5 if i % 5 == 0 else 9.2
            out.append(stroke([(x+8.7*u, y+8.7*v), (x+r*u, y+r*v)], d, 0.6 if i % 5 == 0 else 0.45))
        return apart(out)
    return make


def frame(d):
    """The key field: border, bars between keyboard, octave and functions, a line above the steps, thin lines between keys, and black blocks behind the function keys."""
    x1, x2, y1, y2, mid = 4.0, W-4.0, 70.8, 137.6, 114.8
    out = [box(x1, x2, y1, y1+0.6, 0, d), box(x1, x2, y2-0.6, y2, 0, d), box(x1, x1+0.6, y1, y2, 0, d), box(x2-0.6, x2, y1, y2, 0, d), box(x1, x2, mid-0.25, mid+0.25, 0, d)]
    out += [box(x-0.25, x+0.25, y1, mid, 0, d) for x in (pc.COL[8], pc.COL[10])]
    for c in range(15):
        x = pc.COL[c]+pc.PITCH/2
        out.append(box(x-0.25, x+0.25, mid, y2, 0, d) if c in (3, 7, 11) else box(x-0.2, x+0.2, 117.0, 131.2, 0, d))
        if c < 7:                                                    # as on a piano: up to a sharp, or past where there is none
            out.append(box(x-0.2, x+0.2, 73.0 if c in (2, 6) else 93.4, 109.6, 0, d))
    keys = [pc.KEY_AT[n] for n in control_board.KEYS]
    out += [box(x-5.3, x+5.3, y1+0.3 if y == pc.UPPER_Y else y-9.9, y+7.0, 0, d) for x, y in keys]
    holes = [box(x-KEY_W/2-0.4, x+KEY_W/2+0.4, y+KEY_L[0]-0.4, y+KEY_L[1]+0.4, -1, d+1) for x, y in keys]+[cyl(x, y-pc.LED_UP, LENS_D+0.8, -1, d+1) for x, y in keys]
    solid = cq.Workplane("XY").newObject([cq.Compound.makeCompound(joined(out).val().Solids())])
    return cq.Workplane("XY").newObject([solid.val().cut(*[h.val() for h in holes])])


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
    t = shell(E0, R_OUT, Z_BOT, SPLIT).edges("<Z").chamfer(1.0).cut(shell(FIT, 3.5, FLOOR, SPLIT+1))
    t = Body(t)
    for x, y in CORNERS:
        t = t.union(cyl(x, y, 8.0, FLOOR, -pc_t()).intersect(shell(E0, R_OUT, FLOOR, 0)))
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


def span(y):
    return y+KEY_L[0], y+KEY_L[1]


def pegs(name):
    names, rail, at = STRIPS[name]
    return [(x, sum(rail)/2) for x in at]


def lid():
    t = shell(E0, R_OUT, CEIL, TOP, LID_REAR, 200).union(shell(E0, R_OUT, SPLIT, TOP, LID_REAR, 200).cut(shell(FIT, 3.5, 0, 50)))
    # tongue inside the tray's wall: left, front, right
    t = t.union(shell(FIT-0.15, 3.35, SPLIT-2.3, CEIL, LID_REAR+1, 200).cut(shell(-0.85, 2.2, 0, 50)))
    t = Body(t)
    for x, y in CORNERS[2:]:
        t = t.union(cyl(x, y, 8.6, 0.15, CEIL).intersect(shell(FIT-0.15, 3.35, 0, 20)))
    for row in (pc.UPPER_Y, pc.LOWER_Y, pc.STEPS_Y):                 # walls between the lights
        xs = sorted(x for x, y in pc.KEY_AT.values() if y == row)
        for a, b in zip(xs, xs[1:]):
            if b-a < 13:
                t = t.union(box((a+b)/2-0.5, (a+b)/2+0.5, row-9.0, row+3.0, 2.7, CEIL))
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
    for x, stem in pc.KEY_AT.values():
        ys, g = span(stem), GAP_CAP
        t = t.cut(box(x-KEY_W/2-g, x+KEY_W/2+g, ys[0]-g, ys[1]+g, 0, 20, 0.6)).cut(cyl(x, stem-pc.LED_UP, LENS_D+2*g, 0, 20))
    for n in STRIPS:
        for x, y in pegs(n):
            t = t.union(cyl(x, y, 2.4, 5.4, CEIL))
    for x, y in CORNERS[2:]:                                         # heat-set inserts, 4 mm long
        t = t.cut(cyl(x, y, 4.0, 0, 5.2)).cut(cyl(x, y, 3.2, 5.1, 7.2))
    for x in BAR_PEGS:
        t = t.cut(cyl(x, BAR_PEG_Y, 3.3, 0, 20))
    t = t.cut(shell(E0+1, R_OUT, SPLIT-0.1, SPLIT+0.7, LID_REAR-1, 200).cut(shell(E0-0.6, R_OUT-0.6, 0, 50)))       # shadow line round the seam
    for n, (x, y) in pc.KNOBS.items():
        t = t.cut(text({"TEMPO / VALUE": "TEMPO"}.get(n, n), 2.7, x, y-12.0, TOP))
        if n in POTS:
            t = t.cut(ink(dial(x, y), TOP))
    x, y = SWITCH
    t = t.cut(text("WAVEFORM", 2.4, x, y-6.0, TOP))
    t = t.cut(ink(lambda d: apart([stroke([(x-10.6, y+1.3), (x-6.6, y-1.3), (x-6.6, y+1.3)], d),
        stroke([(x+6.6, y+1.3), (x+6.6, y-1.3), (x+9.0, y-1.3), (x+9.0, y+1.3), (x+11.4, y+1.3)], d)]), TOP))
    x1, x2, y1, y2 = VIEW                                            # dark surround of the display
    t = t.cut(ink(lambda d: box(x1-3.4, x2+3.4, y1-3.4, y2+3.4, 0, d, 0.8).cut(box(x1-1.9, x2+1.9, y1-1.9, y2+1.9, -1, d+1)), TOP))
    t = t.cut(ink(frame, TOP)).cut(ink(lambda d: box(4.0, W-4.0, 46.3, 46.8, 0, d), TOP))
    for n in control_board.KEYS+control_board.NOTES:
        x, y = pc.KEY_AT[n]
        t = t.cut(text(n.replace("HIGH ", ""), 2.1 if n in control_board.KEYS else 2.5, x, y+(9.6 if y == pc.UPPER_Y else 9.1), TOP))
    for i, x in enumerate(pc.COL):                                   # numbers left out of black boxes
        t = t.cut(ink(lambda d: box(x-2.9, x+2.9, 132.5, 136.0, 0, d).cut(letters(str(i+1), 2.8, d+2).translate((x, -134.25, -1))), TOP))
    return t.done()


BAR_PEGS, BAR_PEG_Y = [66.0, 117.5, 165.0], 19.2


def bar():
    """Profile seen from the right, y towards the player."""
    prof = [(-E0, SPLIT), (-E0, BAR_TOP-0.8), (-E0+0.8, BAR_TOP), (BAR_FRONT-(BAR_TOP-TOP), BAR_TOP), (BAR_FRONT, TOP), (-FIT, TOP), (-FIT, SPLIT)]
    t = cq.Workplane("YZ").polyline([(-y, z) for y, z in prof]).close().extrude(W+2*E0).translate((-E0, 0, 0))
    t = t.intersect(shell(E0, R_OUT, 0, 50))
    t = t.union(shell(E0, R_OUT, SPLIT, TOP+0.5, -20, LID_REAR-0.1).cut(shell(FIT, 3.5, 0, 50)))
    t = Body(t.cut(box(-FIT, W+FIT, -FIT, LID_REAR+0.1, 0, BAR_CEIL, 3.0)))
    for x, y in CORNERS[:2]:
        t = t.union(cyl(x, y, 8.6, 0.15, BAR_CEIL).intersect(shell(FIT-0.15, 3.35, 0, 20)))
        t = t.cut(cyl(x, y, 4.0, 0, 5.2)).cut(cyl(x, y, 3.2, 5.1, 7.2))
    for x in BAR_PEGS:
        t = t.union(cyl(x, BAR_PEG_Y, 3.0, CEIL+0.2, TOP+0.5))
    for x in JACK_X:
        t = t.cut(cyl_y(-E0-1, 0.0, x, SPLIT, 6.7))
    for n, x in list(pc.JACKS.items())+[("USB", USB_X)]:
        t = t.cut(text(n, 2.9, x, 6.6, BAR_TOP))
        t = t.cut(ink(lambda d: cq.Workplane("XY").polyline([(x-1.3, -3.4), (x+1.3, -3.4), (x, -1.2)]).close().extrude(d), BAR_TOP))
    y = 13.3
    t = t.cut(ink(lambda d: letters("paraSynth One", 5.0, d, "left", TITLE_FONT).translate((5.0, -y, 0)), BAR_TOP))
    t = t.cut(ink(lambda d: letters("Analog Bass Synthesizer", 3.6, d, "right", TITLE_FONT).translate((W-5.0, -y, 0)), BAR_TOP))
    return t.cut(ink(lambda d: box(52.0, W-62.0, y-0.25, y+0.25, 0, d), BAR_TOP)).done()


def strip(name):
    z0 = 6.6
    names, rail, _ = STRIPS[name]
    xs = [pc.KEY_AT[n][0] for n in names]
    t = box(min(xs)-5.4, max(xs)+5.4, *rail, z0, CEIL-0.1)
    for x, y in pegs(name):
        t = t.union(cyl(x, y, 5.6, z0, CEIL-0.1)).cut(cyl(x, y, 2.8, 0, 20))
    for n in names:
        x, stem = pc.KEY_AT[n]
        ys, side = span(stem), 1 if rail[0] > stem else -1                              # side: where the rail is, 1 = towards the player
        led, base = stem-pc.LED_UP, z0+1.1
        key = box(x-KEY_W/2, x+KEY_W/2, *ys, z0, KEY_TOP, 0.8).faces(">Z").edges().chamfer(0.4)
        lens = cyl(x, led, LENS_D, z0, LENS_TOP).faces(">Z").edges().fillet(0.9)
        foot = (ys[0]-1.0, ys[0]+4.5) if side > 0 else (led+1.0, ys[1]-2.0)             # plate under the lid that joins key, lens and springs
        cap = key.union(lens).union(box(x-5.4, x+5.4, *foot, z0, base)).union(box(x-LENS_D/2, x+LENS_D/2, led, ys[0]+1, z0, base))
        cap = cap.cut(cyl(x, stem, 4.0, 0, 8.65)).cut(cyl(x, led, 3.0, 0, 9.2))         # rests on the button's stem; light well
        for u in (-1, 1):                                                               # the springs, either side of the key or lens
            r = (foot[1]-0.3, rail[0]+0.2) if side > 0 else (rail[1]-0.2, foot[0]+0.3)
            cap = cap.union(box(x+4.7*u-0.7, x+4.7*u+0.7, *r, z0, z0+0.6))
        t = t.union(cap)
    return t


def knob(kind):
    """Centred on its shaft; pointer towards the rear at mid-turn, opposite the shaft's flat."""
    d, z1, z2, tip, flat, hub = {"pot": (14.0, 10.7, 22.0, 15.0, 6.0, 8.5), "dual": (14.0, 10.7, 22.0, 20.0, 7.0, 8.5),
                                 "encoder": (17.0, 12.3, 26.8, 24.5, 10.0, None)}[kind]
    k = cyl(0, 0, d, z1, z2-2.4).union(cone(0, 0, d, d-1.6, z2-2.41, z2-1.6)).union(cyl(0, 0, d-1.6, z2-1.61, z2).faces(">Z").edges().chamfer(0.4))
    n = 36 if kind == "encoder" else 30
    flute = cq.Workplane("XY").newObject([cq.Compound.makeCompound([
        cyl(d/2+0.15, 0, 0.9, z1-1, z2-1.9).rotate((0, 0, 0), (0, 0, 1), 360/n*(i+0.5)+90).val() for i in range(n)])])
    k = k.cut(flute)
    if hub:
        k = k.union(cyl(0, 0, 10.2, hub, z1+0.1))
    bore = cyl(0, 0, 6.15, 0, tip+0.4).cut(box(-5, 5, 1.6, 6, tip-flat+0.3, tip+1))      # the flat faces the player
    k = k.cut(bore).cut(cyl(0, 0, 8.4, 0, 13.4) if kind == "encoder" else cone(0, 0, 7.2, 6.0, hub-0.01, hub+0.6))
    if kind == "encoder":                                                                # turns for ever, so no pointer: a ring
        return Body(k).cut(ink(lambda d: cyl(0, 0, 11.0, 0, d).cut(cyl(0, 0, 9.8, -1, d+1)), z2)).done()
    return Body(k).cut(ink(lambda d: box(-0.6, 0.6, -5.6, -1.6, 0, d), z2)).done()


def switch_cap(side=-1):
    x, y = SWITCH[0]+side, SWITCH[1]
    t = box(x-5.6, x+5.6, y-3.9, y+3.9, 6.5, 7.8, 0.6).union(box(x-2.4, x+2.4, y-2.4, y+2.4, 7.7, 12.2, 0.6).faces(">Z").edges().chamfer(0.5))
    return t.cut(box(x-1.08, x+1.08, y-1.08, y+1.08, 0, 9.0))


MAKE = {"tray": (tray,), "lid": (lid,), "bar": (bar,), "switch_cap": (switch_cap,), **{n: (strip, n) for n in STRIPS},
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
CASE_C, INK_C, CAP_C, KEY_C, SHARP_C, KNOB_C = (.57, .59, .62), (.06, .06, .07), (.45, .70, 1.0), (.66, .65, .60), (.07, .07, .08), (.60, .61, .62)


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
    col = lambda k: CAP_C if k.startswith("buttons") else KNOB_C if k.startswith("knob") or k == "switch_cap" else CASE_C
    f = lambda n: os.path.join(HW, "..", "docs", "images", f"case_{n}.png")
    mid = (W/2, -H/2, 0)
    def both(shape, k):                                              # strips: opaque keys above the filament change, clear below
        if not k.startswith("buttons"):
            return [(shape, col(k))]
        q = shape.BoundingBox(); cut = lambda a, b: shape.intersect(cq.Workplane("XY").box(400, 400, b-a, centered=(True, True, False)).translate((q.center.x, q.center.y, a)).val())
        return [(cut(q.zmin-1, q.zmax-KEY_TOP+SWAP), CAP_C), (cut(q.zmax-KEY_TOP+SWAP, q.zmax+1), SHARP_C if k == "buttons_black" else KEY_C)]
    inks = {n: cq.importers.importStep(os.path.join(OUT, n+"_labels.step")).combine().val().moved(cq.Location((0, 0, 0.02))) for n in MAKE if n in ("lid", "bar") or n.startswith("knob")}
    up = lambda n, k: 0 if which != "exploded" else -45 if n == "tray" else 95 if k.startswith("knob") else 62 if n == "bar" else 45 if n == "lid" else 26
    items = []
    for n, (s, k) in put.items():
        at = cq.Location((0, 0, up(n, k)))
        items += both(s.moved(at), k)
        if k in inks:
            x, y = pc.KNOBS[n[5:]] if k.startswith("knob") else (0, 0)
            items.append((inks[k].moved(cq.Location((x, -y, 0))).moved(at), INK_C))
    if which == "exploded":
        return render(items+board_items("control")+board_items("main", -18), f(which), (W/2-140, -520, 330), mid, (1800, 1500))
    if which == "underside":
        return render(items, f(which), (W/2-100, -300, -420), mid)
    items += board_items("control")
    return render(items, f(which), *{"case": ((W/2-150, -430, 330), mid), "top": ((W/2, -H/2, 600), mid), "rear": ((W/2+140, 380, 230), mid)}[which], zoom=1.5 if which == "top" else 1.25)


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
