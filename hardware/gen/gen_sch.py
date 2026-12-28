"""Draws both schematics: one titled frame per block, packed into columns in reading order.
python gen_sch.py   writes hardware/main and hardware/control, then docs/schematics/*.pdf"""
import json, math, os, subprocess, sys
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
import control_board, main_board
from paths import GEN, HW, KICAD_CLI
from schlib import Sheet
from sexp import find1

DATE, REV = "2026-12-28", {"parasynth_main": "1.0", "parasynth_control": "1.1"}
G = 2.54
CH = 1.12                                       # width of a character of 1.27 mm text
VERTICAL = {"Device:D", "Device:D_Schottky", "Device:D_Zener", "Device:D_TVS", "Device:LED"}       # drawn lying down in the library
PAGES = {"A1": (841, 594), "A0": (1189, 841)}


# track width, clearance (mm), nets. 0.3 mm via holes are the largest JLCPCB drills without a surcharge
NET_CLASSES = {
    "Default": (0.15, 0.15, []),
    "Audio": (0.2, 0.18, ["/"+n for n in ("VCA", "VCA_C", "VCF", "SAW", "SQ", "DRV", "DRV_O", "MUTE_O", "VOL_D", "VOL_HI", "VOL_W", "OUT_V", "LIN_O", "LIN_C", "LINE_TIP",
                                              "PITCH", "SLA_C", "SLA_S", "VCO_CAP", "VCO_B", "VCO_E", "VCO_TS", "VCO_REF", "USB_DP", "USB_DM")]),
    "Rail": (0.3, 0.15, ["GND", "/R6", "/R6O", "/R6E", "/R5"]+["/+"+n for n in ("12V_AMP", "12V_ENV", "12V_FLT", "12V_OSC", "12V_OUT", "12V_REF", "3V3", "3V3A", "5VA")]
             + ["/HPL_O", "/HPR_O", "/HPL_C", "/HPR_C", "/HP_L", "/HP_R"]),
    "Supply": (0.6, 0.2, ["/+5V", "/+5V_BST", "/BST_SW", "/+14V5", "/+14V5F", "/+12V"]),
}


def up(v):
    return math.ceil(v/G-1e-6)*G


class Drawing:
    def __init__(self, mod):
        self.b, self.flags = mod.BOARD, mod.FLAGS
        self.sh = Sheet(self.b.name, {}, power_nets=("GND",), uuid_salt=self.b.name)

    def body(self, sym, unit, r):
        """Corners of the unit's graphics."""
        pts = []
        def walk(e):
            for x in e:
                if not isinstance(x, list) or not x:
                    continue
                if x[0] == "symbol" and int(x[1].split("_")[-2]) not in (0, unit):
                    continue
                if x[0] in ("start", "end", "mid", "xy"):
                    pts.append((float(x[1]), float(x[2])))
                elif x[0] == "circle":
                    c, rad = find1(x, "center"), float(find1(x, "radius")[1])
                    pts.extend((float(c[1])+i*rad, float(c[2])+j*rad) for i in (-1, 1) for j in (-1, 1))
                elif x[0] not in ("pin", "property"):
                    walk(x)
        walk(sym)
        return [self.sh.rot(x, -y, r) for x, y in pts] or [(0, 0)]

    def cell(self, p, unit):
        """Space one symbol needs around its origin, and where its reference and value go."""
        r = 90 if p["lib"] in VERTICAL else 0
        if r and p["nets"].get("1") == "GND":
            r = 90
        elif r:
            r = 270
        sym = self.sh.get_symbol(p["lib"])
        body = self.body(sym, unit, r)
        pts = list(body)
        pins = self.sh.lib_pins(sym, unit)
        flat = {n: l[0] for n, l in pins.items() if l[0][2] in (0, 180)} if r == 0 else {}
        stubs = {}                                     # sideways ground symbols go out past the neighbouring labels
        for n, (x, y, _) in flat.items():
            if p["nets"].get(n) == "GND":
                near = [len(p["nets"][m]) for m, (x2, y2, _) in flat.items()
                        if x2 == x and 0 < abs(y2-y) < 2.6 and p["nets"].get(m) not in (None, "GND")]
                if near:
                    stubs[n] = up(2.54+max(near)*CH)
        for num, lst in pins.items():
            net = p["nets"].get(num)
            for px, py, pa in lst:
                sx, sy = self.sh.rot(px, -py, r)
                a = math.radians(pa)
                dx, dy = self.sh.rot(-round(math.cos(a)), round(math.sin(a)), r)
                n = 0 if net is None else stubs.get(num, 2.54)+(3.5 if net == "GND" else len(net)*CH+1)
                ex, ey = sx+dx*n, sy+dy*n
                pts += [(ex-1.4*abs(dy), ey-1.4*abs(dx)), (ex+1.4*abs(dy), ey+1.4*abs(dx))]
        x0, x1 = min(x for x, _ in pts), max(x for x, _ in pts)
        y0, y1 = min(y for _, y in pts), max(y for _, y in pts)
        w = max(len(p["ref"]), len(p["value"]))*CH
        upright = r or all(l[0][2] in (90, 270) for l in pins.values())
        if len(pins) == 2 and upright or p["lib"].startswith("Transistor_BJT"):
            tx = max(x for x, _ in body)+1.0
            ref, val = (tx, -1.27), (tx, 1.27)
            x1 = max(x1, tx+w)
        else:
            tx = min(x for x, _ in body)
            ref, val = (tx, y0-3.6), (tx, y0-1.4)
            y0 -= 5
            x1 = max(x1, tx+w)
        return dict(p=p, unit=unit, r=r, x0=x0, x1=x1, y0=y0, y1=y1, ref=ref, val=val, stubs=stubs)

    def flow(self, cells, width):
        """Rows of symbols with their origins on one line. Returns [(cell, x, y)], width, height."""
        rows, row, x = [], [], 0.0
        for c in cells:
            w = up(c["x1"]-c["x0"]+1.5)
            if row and x+w > width:
                rows.append(row); row, x = [], 0.0
            row.append((c, x)); x += w
        rows.append(row)
        out, y, wide = [], 0.0, 0.0
        for row in rows:
            above, below = up(max(-c["y0"] for c, _ in row)), up(max(c["y1"] for c, _ in row)+1)
            for c, x in row:
                out.append((c, x+up(-c["x0"]), y+above))
                wide = max(wide, x+up(c["x1"]-c["x0"]+1.5))
            y += above+below
        return out, wide, y

    def columns(self, heights, n):
        """Splits the blocks, in order, into n columns with the lowest possible tallest column."""
        lo, hi = max(heights), sum(heights)
        while hi-lo > 0.5:
            mid, cols, h = (lo+hi)/2, 1, 0
            for x in heights:
                if h+x > mid:
                    cols, h = cols+1, 0
                h += x
            lo, hi = (lo, mid) if cols <= n else (mid, hi)
        out, h = [[]], 0
        for i, x in enumerate(heights):
            if h+x > hi:
                out.append([]); h = 0
            out[-1].append(i); h += x
        return out, hi

    def draw(self):
        b, sh = self.b, self.sh
        blocks = []
        for title, notes in b.blocks:
            cells = [self.cell(p, u) for p in b.parts for u, t in sorted(p["units"].items()) if t == title]
            blocks.append((title, notes, cells))
        best = None
        for paper, (W, H) in PAGES.items():
            for n in range(2, 9):
                inner = (W-24)/n-10
                laid = [self.flow(c, inner) for _, _, c in blocks]
                if max(w for _, w, _ in laid) > inner+G:
                    continue
                heads = [9+4*len(notes) for _, notes, _ in blocks]
                cols, tall = self.columns([h+up(hd)+6 for (_, _, h), hd in zip(laid, heads)], n)
                if tall < H-62:
                    best = (paper, W, n, laid, heads, cols, tall); break
            if best:
                break
        assert best, "doesn't fit"
        paper, W, n, laid, heads, cols, tall = best
        cw = (W-24)/n
        for ci, col in enumerate(cols):
            x0, y = up(14+ci*cw), up(14)
            for i in col:
                title, notes, _ = blocks[i]
                placed, _, h = laid[i]
                sh.rect(x0-1.5, y-1, x0+cw-7, y+up(heads[i])+h)
                sh.text(title, x0+1, y+4.5, size=2.5)
                for k, t in enumerate(notes):
                    sh.text(t, x0+1, y+9+4*k, size=1.5)
                top = y+up(heads[i])
                for c, cx, cy in placed:
                    X, Y = x0+up(2)+cx, top+cy
                    sh.place(c["p"], X, Y, c["r"], unit=c["unit"], stubs=c["stubs"], ref_at=(X+c["ref"][0], Y+c["ref"][1], "left"),
                             val_at=(X+c["val"][0], Y+c["val"][1], "left"))
                y = up(y+up(heads[i])+h+5)
        fy = up(PAGES[paper][1]-32)
        sh.text("POWER FLAGS (tell the rule check where supplies come from)", 16, fy-9, size=1.5)
        for i, net in enumerate(self.flags):
            sh.flag(net, up(20+i*15), fy)
        touch = sh.check()
        folder = os.path.join(HW, b.name.split("_")[1])
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, b.name+".kicad_sch")
        sh.write(path, b.title, REV[b.name], DATE, paper=paper,
                 comments=["Drawn by hardware/gen/gen_sch.py: edit the netlist there, not here",
                           "Values come from hardware/gen/values.py, the same file the simulations read"])
        pro = json.load(open(os.path.join(GEN, "template.kicad_pro"), encoding="utf-8"))
        pro["meta"]["filename"] = b.name+".kicad_pro"
        base = pro["net_settings"]["classes"][0]
        pro["net_settings"]["classes"] = [dict(base, name=n, priority=i if i else 2147483647, clearance=cl, track_width=w, via_diameter=0.6 if n == "Supply" else 0.55, via_drill=0.3)
                                          for i, (n, (w, cl, _)) in enumerate(NET_CLASSES.items())]
        pro["net_settings"]["netclass_patterns"] = [{"netclass": n, "pattern": p} for n, (_, _, nets) in NET_CLASSES.items() for p in nets]
        pro["sheets"] = [[sh.root, ""]]
        if "top_level_sheets" in pro.get("schematic", {}):
            pro["schematic"]["top_level_sheets"] = [dict(pro["schematic"]["top_level_sheets"][0], uuid=sh.root, filename=b.name+".kicad_sch", name=b.name)]
        json.dump(pro, open(path[:-4]+"_pro", "w", encoding="utf-8", newline="\n"), indent=2)
        with open(os.path.join(folder, "fp-lib-table"), "w", encoding="utf-8", newline="\n") as f:
            f.write('(fp_lib_table\n  (version 7)\n  (lib (name "parasynth")(type "KiCad")(uri "${KIPRJMOD}/../parasynth.pretty")(options "")(descr ""))\n)\n')
        print(f"{b.name}: {paper}, {n} columns, {tall:.0f} mm tall, {len(touch)} touching")
        for t in touch[:10]:
            print("  TOUCH", t)
        return path, len(touch)


def one(name):
    return Drawing({"main": main_board, "control": control_board}[name]).draw()


def main():
    with ProcessPoolExecutor(2) as ex:
        out = list(ex.map(one, ["main", "control"]))
    docs = os.path.join(HW, "..", "docs", "schematics")
    os.makedirs(docs, exist_ok=True)
    def pdf(path):
        name = os.path.splitext(os.path.basename(path))[0]
        return subprocess.run([KICAD_CLI, "sch", "export", "pdf", "-o", os.path.join(docs, name+".pdf"), path], capture_output=True, text=True)
    with ThreadPoolExecutor(2) as ex:
        for r in ex.map(pdf, [p for p, _ in out]):
            if r.returncode:
                print(r.stdout, r.stderr)
                return 1
    return any(n for _, n in out)


if __name__ == "__main__":
    sys.exit(main())
