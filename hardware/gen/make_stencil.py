"""One paste stencil for both boards, from the gerbers in hardware/fab:
  hardware/fab/stencil_both_boards.zip   paste layer and the two outlines, side by side
Control board, front, on the left. Main board, underside, on the right: turned over, so it is drawn as you see it when you print it.
Run with any Python after make_outputs.py; check_stencil.py then compares it with the boards."""
import os, re, zipfile
from paths import HW

GAP, VALID = 10.0, (360.0, 200.0)                                # mm between the boards; cutting area of JLCPCB's 380 x 280 mm sheet
CONTROL, MAIN = (235.0, 142.0), (100.0, 100.0)
SIZE = (CONTROL[0]+GAP+MAIN[0], CONTROL[1])
# board, paste layer, outline, (x sign, x offset, y offset): stencil x = sign * gerber x + offset
PLACE = [("control", "F_Paste.gtp", (1, -30.0, 182.0)),
         ("main", "B_Paste.gbp", (-1, 160.0+CONTROL[0]+GAP, 140.0+(CONTROL[1]-MAIN[1])/2))]
HEAD = ["%FSLAX46Y46*%", "%MOMM*%", "%LPD*%", "G01*"]
KNOWN = re.compile(r"G04.*\*|%FSLAX46Y46\*%|%MOMM\*%|%LPD\*%|G01\*|G75\*|M02\*")


def read(board, layer):
    with zipfile.ZipFile(os.path.join(HW, "fab", board+"_gerbers.zip")) as z:
        return z.read(f"parasynth_{board}-{layer}").decode().splitlines()


def num(v):
    return f"{v+0.0:.6f}"


def flip_macro(name, body, sign):
    """RoundRect takes its corners as parameters, so only a fixed outline (code 4) has x values of its own to turn over."""
    if name == "RoundRect":
        return body
    m = re.fullmatch(r"4,1,(\d+),(.*),\$1\*%", "".join(body))
    assert m, (name, body)
    v = [float(x) for x in m[2].split(",")]
    assert len(v) == 2*(int(m[1])+1), name
    return [f"4,1,{m[1]},"+",".join(num(sign*x if i % 2 == 0 else x) for i, x in enumerate(v))+",$1*%"]


def flip_aperture(shape, args, sign):
    if shape in "CRO":
        return args                                             # the same from both sides
    v = [float(a) for a in args.split("X")]
    if shape == "RoundRect":                                    # radius, four corners, a last 0
        assert len(v) == 10 and v[9] == 0, args
        return "X".join(num(sign*x if i in (1, 3, 5, 7) else x) for i, x in enumerate(v))
    assert len(v) == 1, (shape, args)
    return num(sign*v[0])                                       # rotation


def move(line, place):
    sign, dx, dy = place
    m = re.fullmatch(r"X(-?\d+)Y(-?\d+)(?:I(-?\d+)J(-?\d+))?(D0[123]\*)", line)
    assert m, line
    out = f"X{sign*int(m[1])+round(dx*1e6)}Y{int(m[2])+round(dy*1e6)}"
    if m[3] is not None:
        out += f"I{sign*int(m[3])}J{int(m[4])}"
    return out+m[5]


def paste():
    macros, apertures, draw, count = [], [], [], {}
    for board, layer, place in PLACE:
        lines, code, i, count[board] = read(board, layer), {}, 0, 0
        while i < len(lines):
            l = lines[i]; i += 1
            if l.startswith("%AM"):
                name, body = l[3:-1], []
                while not body or not body[-1].endswith("%"):
                    body.append(lines[i]); i += 1
                macros += [f"%AM{board}{name}*"]+flip_macro(name, body, place[0])
            elif l.startswith("%ADD"):
                n, shape, args = re.fullmatch(r"%ADD(\d+)([A-Za-z]\w*?),([^*]*)\*%", l).groups()
                code[n] = 10+len(apertures)
                apertures.append(f"%ADD{code[n]}{shape if shape in 'CRO' else board+shape},{flip_aperture(shape, args, place[0])}*%")
            elif re.fullmatch(r"D\d+\*", l):
                draw.append(f"D{code[l[1:-1]]}*")
            elif l.endswith("D03*"):
                draw.append(move(l, place)); count[board] += 1
            else:
                assert KNOWN.fullmatch(l), (board, l)
    return ["G04 paraSynth One: paste stencil for both boards*", "G04 Left: control board, front. Right: main board, underside, as seen when printing*",
            *HEAD, *macros, *apertures, *draw, "M02*"], count


def outline():
    draw = []
    for board, _, place in PLACE:
        for l in read(board, "Edge_Cuts.gm1"):
            if re.match(r"X-?\d", l):
                draw.append(move(l, place))
            elif l in ("G02*", "G03*"):
                draw.append(l if place[0] > 0 else {"G02*": "G03*", "G03*": "G02*"}[l])
            elif l in ("G01*", "G75*"):
                draw.append(l)
            else:
                assert KNOWN.fullmatch(l) or l in ("D10*", "%ADD10C,0.050000*%"), (board, l)
    return ["G04 paraSynth One: board outlines on the shared stencil, not to be cut*", *HEAD, "%ADD10C,0.050000*%", "D10*", *draw, "M02*"]


def main():
    assert SIZE[0] <= VALID[0] and SIZE[1] <= VALID[1], SIZE
    top, count = paste()
    with zipfile.ZipFile(os.path.join(HW, "fab", "stencil_both_boards.zip"), "w", zipfile.ZIP_DEFLATED) as z:
        for name, lines in (("parasynth_stencil-F_Paste.gtp", top), ("parasynth_stencil-Edge_Cuts.gm1", outline())):
            info = zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0)); info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, "\n".join(lines)+"\n")
    print(f"stencil: {SIZE[0]:g} x {SIZE[1]:g} mm, openings: "+", ".join(f"{b} {n}" for b, n in count.items()))


if __name__ == "__main__":
    main()
