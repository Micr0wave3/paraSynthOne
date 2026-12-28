"""Checks that the two boards join: every connector pin meets its partner with the same net, spacer holes line up, panel parts
don't collide, and nothing on the main board touches the control board's solder joints. Run with KiCad's Python."""
import sys
import dump_geom, placement_control as c, placement_main as m

GAP = 8.5+2.54                           # socket body and header base, from their drawings
PINS_BELOW = 2.0                         # longest pot, jack or encoder pin under the control board
TALL = {"100u": 7.7, "470n_film": 7.5, "47u": 5.4, "PINS2": 8.6, "PINS5": 8.6}      # loose pin headers stand 8.6 mm: checked below
g = {"m": dump_geom.dump(m.B), "c": dump_geom.dump(c.B)}
errs = []


def turn(x, y, rot, side):
    x = -x if side == "B" else x
    for _ in range(rot//90):
        x, y = y, -x
    return x, y


def pads(pl, geom, ref, at=(0, 0)):
    x, y, rot, side = pl.FIXED[ref]
    out = {}
    for num, px, py, *_ in geom[ref][1]:
        q = turn(px, py, rot, side)
        out.setdefault(num, []).append((x+q[0]+at[0], y+q[1]+at[1]))
    return out


def box(pl, geom, ref, at=(0, 0)):
    x, y, rot, side = pl.FIXED[ref]
    b = getattr(pl, "REACH", {}).get(ref, geom[ref][0])
    p, q = turn(b[0], b[1], rot, side), turn(b[2], b[3], rot, side)
    return x+min(p[0], q[0])+at[0], y+min(p[1], q[1])+at[1], x+max(p[0], q[0])+at[0], y+max(p[1], q[1])+at[1]


hit = lambda a, b: a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]
joined = 0
for name, r in (("digital", m.J_DIG), ("analog1", m.J_CV), ("analog2", m.J_AUD)):
    s = c.ref(name)
    a, b = pads(m, g["m"], r, c.MAIN_AT), pads(c, g["c"], s)
    for n in a:
        (x1, y1), (x2, y2) = a[n][0], b[n][0]
        if abs(x1-x2)+abs(y1-y2) > 0.01:
            errs.append(f"{name} pin {n}: {x1:.2f},{y1:.2f} on the main board, {x2:.2f},{y2:.2f} on the control board")
        if m.PARTS[r]["nets"][n] != c.PARTS[s]["nets"][n]:
            errs.append(f"{name} pin {n}: different nets")
        joined += 1
for h, (x, y) in zip(m.HOLES, c.SPACERS):
    if abs(m.FIXED[h][0]+c.MAIN_AT[0]-x)+abs(m.FIXED[h][1]+c.MAIN_AT[1]-y) > 0.01:
        errs.append(f"spacer hole {h} is off")
if c.MAIN_AT[0] < 0 or c.MAIN_AT[1] < 0 or c.MAIN_AT[0]+m.W > c.W or c.MAIN_AT[1]+m.H > c.H:
    errs.append("the main board sticks out from under the control board")
bx = {r: box(c, g["c"], r) for r in c.FIXED if c.FIXED[r][3] == "T"}
names = list(bx)
for i, r in enumerate(names):
    for q in names[:i]:
        if hit(bx[r], bx[q]):
            errs.append(f"panel clash: {r} {c.PARTS[r]['value']} and {q} {c.PARTS[q]['value']}")
# solder joints of the sockets come out on top: no fixed part may cover them
for name in ("digital", "analog1", "analog2"):
    b = box(c, g["c"], c.ref(name))
    for r in names:
        if hit(b, bx[r]):
            errs.append(f"{c.PARTS[r]['value']} covers the {name} socket's joints")
for kind, h in TALL.items():
    if h+PINS_BELOW <= GAP-0.5:
        continue
    joints = [(xy, c.PARTS[r]["value"]) for r in c.FIXED for n in pads(c, g["c"], r).values() for xy in n
              if any(q[5] for q in g["c"][r][1]) and c.PARTS[r]["kind"] not in ("HOLE", "SOCKET40")]
    for p in m.B.parts:
        if p["kind"] == kind and p["ref"] in m.FIXED:
            b = box(m, g["m"], p["ref"], c.MAIN_AT)
            errs += [f"{p['value']} pins ({h} mm tall) stand under the joints of {v}" for (x, y), v in joints if b[0]-1 < x < b[2]+1 and b[1]-1 < y < b[3]+1]
if errs:
    print("\n".join(errs[:40]))
    sys.exit(f"boards DON'T fit: {len(errs)} problems")
print(f"boards fit: {joined} pins meet, {len(c.SPACERS)} spacer holes line up, {GAP:.2f} mm between them, tallest soldered part {max(v for k, v in TALL.items() if 'PINS' not in k)} mm")
