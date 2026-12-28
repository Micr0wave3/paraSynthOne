"""Adds ground vias after routing: one beside every surface GND pad that has none close by, more at the boost converter,
and a loose grid that ties the pours together. Every via keeps the board's clearances; freeroute.py calls this."""
import math
import pcbnew
from pick import pl

B, BLOCK, OX, OY, W, H = pl.B, pl.BLOCK, pl.OX, pl.OY, pl.W, pl.H

MM = pcbnew.FromMM
SIZE, DRILL, CLEAR, HOLE = 0.55, 0.3, 0.2, 0.28
CU = (pcbnew.F_Cu, pcbnew.In2_Cu, pcbnew.B_Cu) if pl.LAYERS == 4 else (pcbnew.F_Cu, pcbnew.B_Cu)
NEAR = 1.6                                   # mm from pad to via that needs no extra one


class Room:
    def __init__(self, b):
        self.b, self.gnd = b, b.GetNetsByName()["GND"]
        self.items = []                      # (left, top, right, bottom, item, is_gnd, hole)
        for f in b.GetFootprints():
            for p in f.Pads():
                self.add(p)
        for t in b.GetTracks():
            self.add(t)

    def add(self, it):
        q = it.GetBoundingBox()
        self.items.append((q.GetLeft(), q.GetTop(), q.GetRight(), q.GetBottom(), it, it.GetNetname() == "GND"))

    def near(self, x, y, r):
        return [i for i in self.items if i[0]-r < x < i[2]+r and i[1]-r < y < i[3]+r]

    def fits(self, x, y):
        if min(x-MM(OX), y-MM(OY), MM(OX+W)-x, MM(OY+H)-y) < MM(0.8):
            return False
        c = pcbnew.VECTOR2I(int(x), int(y))
        disc, hole = pcbnew.SHAPE_CIRCLE(c, MM(SIZE/2)), pcbnew.SHAPE_CIRCLE(c, MM(DRILL/2))
        for *_, it, gnd in self.near(x, y, MM(0.8)):
            smd = it.GetClass() == "PAD" and it.GetAttribute() == pcbnew.PAD_ATTRIB_SMD
            if it.GetClass() == "PCB_VIA":       # by hand: collision shapes of vias fresh from an import come out empty
                d = math.hypot(it.GetPosition().x-x, it.GetPosition().y-y)
                if d < MM(DRILL+HOLE) or not gnd and d < MM(SIZE/2+CLEAR)+pcbnew.ToMM(it.GetWidth(pcbnew.F_Cu))*MM(1)/2:
                    return False
                continue
            if it.HasHole() and it.GetEffectiveHoleShape().Collide(hole, MM(HOLE)):
                return False
            for l in CU:
                if it.IsOnLayer(l) and (not gnd or smd) and it.GetEffectiveShape(l).Collide(disc, MM(CLEAR if not gnd else 0.1)):
                    return False             # a via in or touching a pad would draw the solder away
        return True

    def path(self, a, c, layer, width):
        s = pcbnew.SHAPE_SEGMENT(a, c, MM(width))
        r = MM(width+0.5)+abs(a.x-c.x)+abs(a.y-c.y)
        return not any(not g and it.IsOnLayer(layer) and it.GetEffectiveShape(layer).Collide(s, MM(CLEAR)) for *_, it, g in self.near((a.x+c.x)/2, (a.y+c.y)/2, r))

    def via(self, x, y):
        v = pcbnew.PCB_VIA(self.b)
        v.SetPosition(pcbnew.VECTOR2I(int(x), int(y))); v.SetWidth(MM(SIZE)); v.SetDrill(MM(DRILL)); v.SetNet(self.gnd)
        self.b.Add(v); self.add(v)

    def track(self, a, c, layer, width):
        t = pcbnew.PCB_TRACK(self.b)
        t.SetStart(a); t.SetEnd(c); t.SetLayer(layer); t.SetWidth(MM(width)); t.SetNet(self.gnd)
        self.b.Add(t); self.add(t)


def holes(b):
    return ([t.GetPosition() for t in b.GetTracks() if t.GetClass() == "PCB_VIA" and t.GetNetname() == "GND"]
            + [p.GetPosition() for f in b.GetFootprints() for p in f.Pads() if p.GetNetname() == "GND" and p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH])


def stitch(b):
    room, at = Room(b), holes(b)
    dist = lambda p, q: math.hypot(p.x-q.x, p.y-q.y)
    boost = {p["ref"] for p in B.parts if BLOCK[p["ref"]] == pl.BOOST}
    beside = failed = 0
    for f in b.GetFootprints():
        for p in f.Pads():
            if p.GetNetname() != "GND" or p.GetAttribute() != pcbnew.PAD_ATTRIB_SMD or f.GetReference().startswith("TP"):
                continue
            c, layer = p.GetPosition(), pcbnew.B_Cu if f.IsFlipped() else pcbnew.F_Cu
            need = 3 if f.GetReference() in boost and f.GetReference()[0] in "CU" else 1
            need -= sum(dist(c, q) < MM(NEAR) for q in at)
            width = min(0.4, pcbnew.ToMM(min(p.GetBoundingBox().GetWidth(), p.GetBoundingBox().GetHeight())))
            spots = sorted(((r, k) for r in (0.9, 1.1, 1.3, 1.5, 1.8, 2.1, 2.5) for k in range(24)))
            for r, k in spots:
                if need <= 0:
                    break
                v = pcbnew.VECTOR2I(int(c.x+MM(r)*math.cos(k*math.pi/12)), int(c.y+MM(r)*math.sin(k*math.pi/12)))
                if room.fits(v.x, v.y) and room.path(c, v, layer, width):
                    room.via(v.x, v.y); room.track(c, v, layer, width); at.append(v)
                    need -= 1; beside += 1
            failed += need > 0 and not any(dist(c, q) < MM(2.6) for q in at)
    grid = 0
    for i in range(1, int(W/5)):
        for j in range(1, int(H/5)):
            x, y = MM(OX+5*i), MM(OY+5*j)
            q = pcbnew.VECTOR2I(int(x), int(y))
            if all(dist(q, h) > MM(3.5) for h in at) and room.fits(x, y):
                room.via(x, y); at.append(q); grid += 1
    print(f"ground vias: {beside} beside pads, {grid} on the grid, {failed} pads still without one within 2.6 mm")
