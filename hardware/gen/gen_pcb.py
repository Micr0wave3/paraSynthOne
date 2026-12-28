"""Writes a board (gen_pcb.py [main|control]): outline, footprints with their nets and symbol links, placement, pours, silkscreen.
Nets come from the drawn schematic's own netlist (kicad-cli), so board and schematic can't drift apart.
Run with KiCad's Python, after gen_sch.py and place.py."""
import json, math, os, re, subprocess, tempfile, uuid
import pcbnew
import sexp
from kilib import fp_dir
from paths import GEN, HW, KICAD_CLI
from pick import NAME, PCB, pl
from schlib import _ns
from sexp import find, find1

SCH, PRO = PCB[:-3]+"sch", PCB[:-3]+"pro"
B, OX, OY, W, H, R_CORNER = pl.B, pl.OX, pl.OY, pl.W, pl.H, pl.R_CORNER
mm = pcbnew.ToMM
V = lambda x, y: pcbnew.VECTOR2I(pcbnew.FromMM(OX+x), pcbnew.FromMM(OY+y))


def netlist():
    out = os.path.join(tempfile.mkdtemp(prefix="pso-"), "net.net")
    subprocess.run([KICAD_CLI, "sch", "export", "netlist", "--format", "kicadsexpr", "-o", out, SCH], check=True, capture_output=True)
    with open(out, encoding="utf-8") as f:
        tree = sexp.parse(f.read())
    return {(find1(x, "ref")[1], find1(x, "pin")[1]): find1(n, "name")[1] for n in find(find1(tree, "nets"), "net") for x in find(n, "node")}


def outline(b):
    def add(s):
        s.SetLayer(pcbnew.Edge_Cuts); s.SetWidth(pcbnew.FromMM(0.05)); b.Add(s)
    r, k = R_CORNER, R_CORNER*(1-math.sqrt(0.5))
    for a, c in (((r, 0), (W-r, 0)), ((W, r), (W, H-r)), ((W-r, H), (r, H)), ((0, H-r), (0, r))):
        s = pcbnew.PCB_SHAPE(b, pcbnew.SHAPE_T_SEGMENT); s.SetStart(V(*a)); s.SetEnd(V(*c)); add(s)
    for a, m, c in (((W-r, 0), (W-k, k), (W, r)), ((W, H-r), (W-k, H-k), (W-r, H)), ((r, H), (k, H-k), (0, H-r)), ((0, r), (k, k), (r, 0))):
        s = pcbnew.PCB_SHAPE(b, pcbnew.SHAPE_T_ARC); s.SetArcGeometry(V(*a), V(*m), V(*c)); add(s)


def put(fp, x, y, turns, side):
    """The placer's convention: mirror left-right for the underside, then turn counter-clockwise."""
    fp.SetPosition(V(x, y))
    if side:
        fp.Flip(fp.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
    fp.Rotate(fp.GetPosition(), pcbnew.EDA_ANGLE(90*turns, pcbnew.DEGREES_T))


def box_of(item, grow=0.0):
    bb = item.GetBoundingBox()
    return (mm(bb.GetLeft())-OX-grow, mm(bb.GetTop())-OY-grow, mm(bb.GetRight())-OX+grow, mm(bb.GetBottom())-OY+grow)


def courtyard(fp, grow=0.0):
    cy = fp.GetCourtyard(pcbnew.B_CrtYd if fp.IsFlipped() else pcbnew.F_CrtYd)
    bb = cy.BBox() if cy.OutlineCount() else fp.GetBoundingBox(False)
    return (mm(bb.GetLeft())-OX-grow, mm(bb.GetTop())-OY-grow, mm(bb.GetRight())-OX+grow, mm(bb.GetBottom())-OY+grow)


overlaps = lambda a, c: a[0] < c[2] and c[0] < a[2] and a[1] < c[3] and c[1] < a[3]


def zone(b, net, layer, pts, priority=0, name=""):
    z = pcbnew.ZONE(b)
    z.SetLayer(layer); z.SetNet(net); z.SetAssignedPriority(priority)
    z.SetLocalClearance(pcbnew.FromMM(0.2)); z.SetMinThickness(pcbnew.FromMM(0.2))
    z.SetThermalReliefGap(pcbnew.FromMM(0.25)); z.SetThermalReliefSpokeWidth(pcbnew.FromMM(0.35))
    z.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL)            # reliefs everywhere: this board is soldered by hand
    z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS); z.SetZoneName(name)
    ol = z.Outline(); ol.NewOutline()
    for x, y in pts:
        ol.Append(V(x, y))
    b.Add(z)


FULL = [(-1, -1), (W+1, -1), (W+1, H+1), (-1, H+1)]
POURS = {"GND top": pcbnew.F_Cu, "GND back": pcbnew.B_Cu, **({"GND In2": pcbnew.In2_Cu} if pl.LAYERS == 4 else {})}


def pours(b):
    for name, layer in POURS.items():
        zone(b, b.GetNetsByName()["GND"], layer, FULL, 0, name)


def text(b, s, x, y, size=1.0, back=False, bold=False, angle=0):
    t = pcbnew.PCB_TEXT(b)
    t.SetText(s); t.SetPosition(V(x, y)); t.SetLayer(pcbnew.B_SilkS if back else pcbnew.F_SilkS)
    t.SetTextSize(pcbnew.VECTOR2I(pcbnew.FromMM(size), pcbnew.FromMM(size)))
    t.SetTextThickness(pcbnew.FromMM(size*(0.2 if bold else 0.15))); t.SetTextAngleDegrees(angle); t.SetMirrored(back)
    b.Add(t)
    return t


OFFS = sorted(((dx*0.25, dy*0.25) for dx in range(-60, 61) for dy in range(-60, 61)), key=lambda d: d[0]**2+d[1]**2)


def silkscreen(b, fps):
    """Names what the builder touches first, then every reference that fits beside its part (the rest are in the drawings)."""
    taken = {0: [], 1: []}
    for f in fps.values():
        taken[int(f.IsFlipped())].append(courtyard(f, 0.05))
        for p in f.Pads():
            for s in ((0, 1) if p.GetAttribute() != pcbnew.PAD_ATTRIB_SMD else (int(f.IsFlipped()),)):
                taken[s].append(box_of(p, 0.15))
    missed = []

    def fits(item, x, y, side, reach):
        item.SetPosition(V(x, y)); q = box_of(item)
        near = [t for t in taken[side] if overlaps((q[0]-reach, q[1]-reach, q[2]+reach, q[3]+reach), t)]
        for ox, oy in OFFS:
            if ox*ox+oy*oy > reach*reach:
                break
            c = (q[0]+ox, q[1]+oy, q[2]+ox, q[3]+oy)
            if c[0] > 0.4 and c[1] > 0.4 and c[2] < W-0.4 and c[3] < H-0.4 and not any(overlaps(c, t) for t in near):
                item.SetPosition(V(x+ox, y+oy)); taken[side].append(c)
                return True
        return False

    def label(s, x, y, size=1.0, back=False, bold=False, reach=14):
        t = text(b, s, x, y, size, back, bold)
        for k in (1.0, 0.89) if size < 1 else (1.0, 0.85):
            t.SetTextSize(pcbnew.VECTOR2I(pcbnew.FromMM(size*k), pcbnew.FromMM(size*k)))
            if fits(t, x, y, int(back), reach):
                return
        b.Delete(t); missed.append(s)

    for side in (False, True):
        label(pl.TITLE, W/2, H/2, 1.0 if side else 1.2, side, True, 14.9)
    for p in B.parts:                             # headers that a wrong guess would damage: every pin gets its name
        for num, name in PIN_NAMES.get(p["kind"], {}).items():
            at = next(a for a in fps[p["ref"]].Pads() if a.GetNumber() == num).GetPosition()
            label(name, mm(at.x)-OX, mm(at.y)-OY, 0.9, reach=5)
    for ref, name in LABELS.items():
        f = fps[ref]; q = courtyard(f)
        label(name, (q[0]+q[2])/2, (q[1]+q[3])/2, 0.9, f.IsFlipped(), reach=6 if ref[:2] == "TP" or name in PLAIN.values() else 14)
    hidden = 0
    for p in sorted(B.parts, key=lambda p: ("UJQDL".find(p["ref"][0])+9) % 9):
        f = fps[p["ref"]]; r = f.Reference()
        if p["kind"] in ("TP", "HOLE"):
            r.SetVisible(False); continue
        q = courtyard(f); ok = False
        for size in (0.8,) if p["ref"][0] in "RC" else (0.9, 0.8):
            r.SetTextSize(pcbnew.VECTOR2I(pcbnew.FromMM(size), pcbnew.FromMM(size))); r.SetTextThickness(pcbnew.FromMM(0.12))
            for ang in (0, 90):
                r.SetTextAngleDegrees(ang)
                ok = ok or fits(r, (q[0]+q[2])/2, (q[1]+q[3])/2, int(f.IsFlipped()), max(q[2]-q[0], q[3]-q[1])/2+1.1)
                if ok:
                    break
            if ok:
                break
        r.SetVisible(ok); hidden += not ok
    print(f"silkscreen: {hidden} references had no room" + (f", no room for {missed}" if missed else ""))


# test points and trimmers whose net name means nothing, or is also a resistor's number
PLAIN = {"R5": "5.33V", "R6": "6V AUDIO", "R6O": "6V OSC", "R6E": "6V ENV", "T_FB": "RESONANCE", "T_VTRIM": "VCA NULL"}
PIN_NAMES = {"PINS2": {"1": "+5V", "2": "GND"}, "PINS5": {"1": "3V3", "2": "DIO", "3": "CLK", "4": "GND", "5": "RST"},
             "OLED": {"1": "GND", "2": "VCC", "3": "SCL", "4": "SDA"}}
LABELS = {p["ref"]: PLAIN.get(p["value"], p["value"].replace("_", " ")) for p in B.parts if p["kind"] in ("TP",)}
LABELS.update({p["ref"]: PLAIN.get(p["name"], p["name"] or p["value"]) for p in B.parts if p["kind"] in ("TINYBTN", "TRIM10k", "TRIM100k", "PINS2", "PINS5", "HEADER40", "SOCKET40", "BUTTON", "JACK", "SLIDER", "ENCODER", "USBC", "OLED", "POT10k", "POT50k", "POT2x50k")})


def look(path):
    """Black solder mask, white print (KiCad's Python can't reach the stackup, so the saved file is edited)."""
    s = open(path, encoding="utf-8").read()
    for kind, color in (("Top Solder Mask", "#0C0C0EF2"), ("Bottom Solder Mask", "#0C0C0EF2"), ("Top Silk Screen", "White"), ("Bottom Silk Screen", "White"),
                        ("prepreg", "#161618FF"), ("core", "#161618FF")):
        s = re.sub(r'(\(type "%s"\)\n)(\t+)(?:\(color "[^"]*"\)\n\t+)?' % kind, lambda m: f'{m[1]}{m[2]}(color "{color}")\n{m[2]}', s)
    open(path, "w", encoding="utf-8", newline="\n").write(s)


def save(b):
    pro = open(PRO, "rb").read()                  # SaveBoard rewrites the project from defaults and would drop the net classes
    pcbnew.SaveBoard(PCB, b)
    open(PRO, "wb").write(pro)
    look(PCB)


def models(fp, name, kind):
    """Own 3D models (gen_models.py) where KiCad has none or one of another height."""
    own = {"BUTTON": "SW_Push_6x6mm_H8.5mm", "OLED": "OLED_0.91in_HS91L02W2C01"}.get(kind, name)
    if not os.path.exists(os.path.join(HW, "parasynth.3dshapes", own+".step")):
        return
    if kind != "OLED":                            # the display comes on top of its pin header
        fp.Models().clear()
    m = pcbnew.FP_3DMODEL()
    m.m_Filename = f"${{KIPRJMOD}}/../parasynth.3dshapes/{own}.step"
    m.m_Show = True
    fp.Add3DModel(m)


def build():
    b = pcbnew.LoadBoard(os.path.join(GEN, "template.kicad_pcb" if pl.LAYERS == 4 else "template_2layer.kicad_pcb"))
    outline(b)
    pins, nets = netlist(), {}
    for name in sorted(set(pins.values())):
        nets[name] = pcbnew.NETINFO_ITEM(b, name); b.Add(nets[name])
    where = json.load(open(os.path.join(GEN, f"placement_{NAME}.json")))
    fps = {}
    for p in B.parts:
        lib, name = p["fp"].split(":")
        fp = pcbnew.FootprintLoad(fp_dir(lib), name)
        fp.SetFPID(pcbnew.LIB_ID(lib, name)); fp.SetReference(p["ref"]); fp.SetField("Description", p["desc"]); fp.SetValue(p["value"])
        models(fp, name, p["kind"])
        unit = min(p["units"])
        key = "sym"+p["ref"]+(f".{unit}" if unit > 1 else "")
        fp.SetPath(pcbnew.KIID_PATH("/"+str(uuid.uuid5(_ns, B.name+key))))
        fp.SetSheetfile(B.name+".kicad_sch"); fp.SetSheetname("/")
        for k, v in (("LCSC", p["lcsc"]), ("MPN", p["mpn"])):
            if v:
                fp.SetField(k, v); fp.GetField(k).SetVisible(False)
        fp.Value().SetVisible(False)
        b.Add(fp)
        for pad in fp.Pads():
            n = pins.get((p["ref"], pad.GetNumber()))
            if n:
                pad.SetNet(nets[n])
        if p["desc"] == "Section link":           # soldered by hand, one section at a time: no paste
            for pad in fp.Pads():
                ls = pad.GetLayerSet(); ls.RemoveLayer(pcbnew.F_Paste); pad.SetLayerSet(ls)
        put(fp, *where[p["ref"]])
        fps[p["ref"]] = fp
    if pl.LAYERS == 4:
        zone(b, nets["GND"], pcbnew.In1_Cu, FULL, 0, "GND plane")
    pours(b)
    silkscreen(b, fps)
    b.SetFileName(PCB)
    save(b)
    print("board written:", len(fps), "footprints")


if __name__ == "__main__":
    build()
