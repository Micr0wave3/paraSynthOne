"""Paints the plugin's panel from the printed case's own measurements (hardware/gen/gen_case.py): panel.png, parts.png and src/layout.h.
Run with KiCad's Python (NumPy and Pillow). The results are kept in the repository, so building the plugin doesn't need this."""
import math, os, sys
from unittest.mock import MagicMock
import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "hardware", "gen"))
for m in ("cadquery", "join_boards"):                 # only the measurements are wanted, not the solids
    sys.modules[m] = MagicMock()
import control_board
import gen_case as g
import placement_control as pc

PX, SS = 10, 2                                       # pixels per mm in the files, and drawing at twice that
S = PX*SS
X0, Y0, WMM, HMM = -g.E0, -g.E0, g.W+2*g.E0, g.H+2*g.E0
SIZE = (round(WMM*S), round(HMM*S))
INK, rng = (22, 22, 24, 255), np.random.default_rng(3)
DISPLAY = (176.0, 27.6, 222.8, 41.4)                 # larger than the real one, which would be too small to read on a screen
P = lambda x, y: ((x-X0)*S, (y-Y0)*S)
font = lambda f, mm: ImageFont.truetype("C:/Windows/Fonts/"+f, round(mm*S*1.02))
smooth = lambda im: im.resize((im.width//SS, im.height//SS), Image.LANCZOS)


def metal(w, h, base, grain=5, lines=9):
    """Brushed metal: long horizontal scratches and a soft light from above."""
    a = rng.normal(0, 1, (h, w//24+2)); a = np.repeat(a, 24, 1)[:, :w]
    k = np.ones(61)/61; a = np.apply_along_axis(lambda r: np.convolve(r, k, "same"), 1, a)*lines
    v = a+rng.normal(0, 1, (h, w))*grain*.35+np.linspace(7, -9, h)[:, None]
    return Image.fromarray(np.clip(np.array(base)[None, None, :]+v[..., None], 0, 255).astype("uint8"), "RGB").convert("RGBA")


def panel():
    im = metal(*SIZE, (190, 192, 194))
    d = ImageDraw.Draw(im)
    # raised bar over the jacks, and its slope
    y1, y2 = P(0, g.BAR_FRONT-(g.BAR_TOP-g.TOP))[1], P(0, g.BAR_FRONT)[1]
    im.alpha_composite(Image.new("RGBA", (SIZE[0], round(y1)), (255, 255, 255, 26)))
    im.alpha_composite(Image.new("RGBA", (SIZE[0], round(y2-y1)), (30, 32, 38, 92)), (0, round(y1)))
    d.line([(0, y1), (SIZE[0], y1)], fill=(236, 238, 240, 255), width=3)
    soft = Image.new("RGBA", SIZE, (0, 0, 0, 0)); ImageDraw.Draw(soft).rectangle([0, y2, SIZE[0], y2+1.1*S], fill=(0, 0, 0, 90))
    im.alpha_composite(soft.filter(ImageFilter.GaussianBlur(.5*S)))

    ink = Image.new("RGBA", SIZE, INK[:3]+(0,)); k = ImageDraw.Draw(ink)
    def text(s, mm, x, y, f="arialbd.ttf", fill=INK, anchor="mm"): k.text(P(x, y), s, font=font(f, mm*1.38), fill=fill, anchor=anchor)
    def line(pts, w): k.line([P(*p) for p in pts], fill=INK, width=round(w*S), joint="curve")
    def rect(x1, y1, x2, y2, r=0, fill=INK): k.rounded_rectangle([*P(x1, y1), *P(x2, y2)], r*S, fill=fill)
    for n, x in list(pc.JACKS.items())+[("USB", g.USB_X)]:
        text(n, 2.4, x, 6.6)
        k.polygon([P(x-1.3, 3.4), P(x+1.3, 3.4), P(x, 1.2)], fill=INK)
    line([(4, 46.55), (g.W-4, 46.55)], .5)
    for n, (x, y) in pc.KNOBS.items():
        text("TEMPO" if n not in g.POTS else n, 2.7, x, y-12)
        if n in g.POTS:
            k.ellipse([*P(x-7.9, y-7.9), *P(x+7.9, y+7.9)], fill=INK)
            for i in range(11):
                a = math.radians(-150+30*i); r = 9.5 if i % 5 == 0 else 9.2
                line([(x+8.6*math.sin(a), y-8.6*math.cos(a)), (x+r*math.sin(a), y-r*math.cos(a))], .6 if i % 5 == 0 else .45)
    x, y = g.SWITCH
    text("WAVEFORM", 2.4, x, y-6)
    line([(x-10.6, y+1.3), (x-6.6, y-1.3), (x-6.6, y+1.3)], .5)
    line([(x+6.6, y+1.3), (x+6.6, y-1.3), (x+9, y-1.3), (x+9, y+1.3), (x+11.4, y+1.3)], .5)
    rect(x-3.8, y-2.8, x+3.8, y+2.8, .8, (12, 12, 13, 255))
    x1, y1, x2, y2 = DISPLAY
    rect(x1-1.6, y1-1.6, x2+1.6, y2+1.6, .9); rect(x1, y1, x2, y2, .3, (4, 5, 8, 255))
    # key field, as frame() in gen_case.py
    a, b, c, e, mid, half = 4.0, g.W-4.0, 70.8, 137.6, 114.8, pc.PITCH/2
    for q in ((a, c, b, c+.6), (a, e-.6, b, e), (a, c, a+.6, e), (b-.6, c, b, e), (a, mid-.25, b, mid+.25)): rect(*q)
    for x in (pc.COL[8], pc.COL[10]): rect(x-.25, c, x+.25, mid)
    for i in range(15):
        x = pc.COL[i]+half
        rect(x-.25, mid, x+.25, e) if i in (3, 7, 11) else rect(x-.2, 117, x+.2, 131.2)
        if i < 7: rect(x-.2, 73 if i in (2, 6) else 93.4, x+.2, 109.6)
    for n in control_board.KEYS:
        x, y = pc.KEY_AT[n]; rect(x-5.3, c+.3 if y == pc.UPPER_Y else y-9.9, x+5.3, y+7)
    for n in control_board.KEYS+control_board.NOTES:
        x, y = pc.KEY_AT[n]; text(n.replace("HIGH ", ""), 2.1 if n in control_board.KEYS else 2.5, x, y+(9.6 if y == pc.UPPER_Y else 9.1))
    for i, x in enumerate(pc.COL):
        rect(x-2.9, 132.5, x+2.9, 136); text(str(i+1), 2.8, x, 134.25, fill=(206, 208, 210, 255))
    y = 13.3
    text("paraSynth One", 5.0, 5, y, "framd.ttf", anchor="lm"); line([(52, y), (g.W-62, y)], .5); text("Analog Bass Synthesizer", 3.6, g.W-5, y, "framd.ttf", anchor="rm")
    im.alpha_composite(ink)
    # openings of keys and lights, and the shadows that knobs throw
    d = ImageDraw.Draw(im); q = g.GAP_CAP
    for x, stem in pc.KEY_AT.values():
        ys = g.span(stem)
        d.rounded_rectangle([*P(x-g.KEY_W/2-q, ys[0]-q), *P(x+g.KEY_W/2+q, ys[1]+q)], .6*S, fill=(8, 8, 9, 255))
        l = g.LENS_D/2+q; cy = stem-pc.LED_UP; d.ellipse([*P(x-l, cy-l), *P(x+l, cy+l)], fill=(8, 8, 9, 255))
    sh = Image.new("RGBA", SIZE, (0, 0, 0, 0)); k = ImageDraw.Draw(sh)
    for n, (x, y) in pc.KNOBS.items():
        r = 7.2 if n in g.POTS else 8.8; k.ellipse([*P(x-r+1.2, y-r+2.6), *P(x+r+1.2, y+r+2.6)], fill=(0, 0, 0, 130))
    im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(1.1*S)))
    # case corners
    m = Image.new("L", SIZE, 0); ImageDraw.Draw(m).rounded_rectangle([0, 0, SIZE[0]-1, SIZE[1]-1], g.R_OUT*S, fill=255)
    out = Image.new("RGBA", SIZE, (24, 25, 27, 255)); out.paste(im, (0, 0), m)
    return smooth(out.convert("RGB"))


def knob(dia, flutes, turn, ring):
    """Seen from above, lit from the upper left; the pointer is drawn by the plugin."""
    n = round((dia+1)*S); c = (n-1)/2; y, x = np.mgrid[0:n, 0:n]; x = (x-c)/S; y = (y-c)/S
    r, a = np.hypot(x, y), np.arctan2(y, x); R = dia/2
    edge = R-.32*(.5+.5*np.cos(flutes*(a-turn)))**1.5
    top = R-.95
    light = np.cos(a+math.radians(125))                                   # 1 where the side faces the light
    side = 104+46*light+26*np.sin(flutes*(a-turn))*np.sin(a+math.radians(125)+1.57)
    # turned top: a sheen that sweeps round, as on spun aluminium
    face = 188+16*np.cos(2*(a+math.radians(40)))+7*light*(r/top)+rng.normal(0, 1, (n, n))*1.6+2.2*np.sin(r*26)
    v = np.where(r < top, face, side); v = np.where((r > top-.22) & (r < top), 214+30*light, v)
    if ring: v = np.where((r > 4.9) & (r < 5.5), 28, v)
    alpha = np.clip((edge-r)*S+.5, 0, 1)*255
    rgb = np.stack([v*.985, v*.99, v], -1)
    return smooth(Image.fromarray(np.dstack([np.clip(rgb, 0, 255), alpha]).astype("uint8"), "RGBA"))


def key(down, face=208):
    w, h = round((g.KEY_W)*S), round((g.KEY_L[1]-g.KEY_L[0])*S)
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0)); d = ImageDraw.Draw(im); b = 0 if not down else -22 if face > 99 else -12
    t = 14 if face > 99 else 0; c = lambda v: tuple(max(round(v-m*t+b), 0) for m in (0, .22, 1))+(255,)
    d.rounded_rectangle([0, 0, w-1, h-1], .8*S, fill=c(face*.72)); d.rounded_rectangle([0, 0, w-1-.35*S, h-1-.6*S], .8*S, fill=c(face+28))
    d.rounded_rectangle([.35*S, .4*S, w-1-.45*S, h-1-.85*S], .6*S, fill=c(face))
    shade = Image.new("L", (1, h)); shade.putdata([int(34*i/h) for i in range(h)])
    dark = Image.new("RGBA", (w, h), (0, 0, 0, 255)); dark.putalpha(ImageChops.multiply(shade.resize((w, h)), im.getchannel("A").point(lambda a: 255 if a else 0)))
    im.alpha_composite(dark)
    return smooth(im)


def lens(on):
    n = round(12*S); c = (n-1)/2; y, x = np.mgrid[0:n, 0:n]; x = (x-c)/S; y = (y-c)/S; r = np.hypot(x, y); R = g.LENS_D/2
    body = np.clip((R-r)*S+.5, 0, 1); spot = np.exp(-((x+.7)**2+(y+.8)**2)/.35)
    if on:
        rgb = np.stack([70+185*np.exp(-r**2/1.5), 150+105*np.exp(-r**2/2.2), np.full_like(r, 255)], -1); glow = .62*np.exp(-np.maximum(r-R, 0)/1.15)*np.clip((5.9-r)/2, 0, 1)
        a = np.maximum(body, glow)
    else:
        v = 126-26*(r/R)**2; rgb = np.stack([v*.93, v*1.0, v*1.1], -1)+150*spot[..., None]; a = body
    return smooth(Image.fromarray(np.dstack([np.clip(rgb, 0, 255), a*255]).astype("uint8"), "RGBA"))


def switch():
    n = round(4.8*S); im = Image.new("RGBA", (n, n), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    d.rounded_rectangle([0, 0, n-1, n-1], .6*S, fill=(120, 121, 123, 255)); d.rounded_rectangle([.5*S, .45*S, n-1-.5*S, n-1-.7*S], .4*S, fill=(204, 205, 206, 255))
    return smooth(im)


def main():
    panel().save(os.path.join(HERE, "panel.png"), optimize=True)
    parts = {"KNOB": [knob(14, 30, math.radians(12*i/6), False) for i in range(6)], "DIAL": [knob(17, 36, math.radians(10*i/5), True) for i in range(5)],
             "KEY_UP": [key(False)], "KEY_DOWN": [key(True)], "SHARP_UP": [key(False, 46)], "SHARP_DOWN": [key(True, 46)], "LENS_OFF": [lens(False)], "LENS_ON": [lens(True)], "SWITCH": [switch()]}
    W, x, y, row, place = 1100, 0, 0, 0, {}
    for n, ims in parts.items():
        for im in ims:
            if x+im.width > W: x, y, row = 0, y+row+2, 0
            place.setdefault(n, []).append((x, y, im)); x += im.width+2; row = max(row, im.height)
    sheet = Image.new("RGBA", (W, y+row), (0, 0, 0, 0))
    for v in place.values():
        for x, y, im in v: sheet.paste(im, (x, y))
    sheet.save(os.path.join(HERE, "parts.png"), optimize=True)
    n = lambda v: f"{v:.3f}f"
    out = ["// Made by art/make_art.py from the printed case's measurements. Millimetres from the panel's upper left corner; parts in pixels, 10 to the millimetre.", "#pragma once",
           f"const float PANEL_W = {n(WMM)}, PANEL_H = {n(HMM)}, PER_MM = {PX};", "struct Spot { float x, y; };", "struct Piece { int x, y, w, h; };",
           f"const float KEY_W = {n(g.KEY_W)}, KEY_H = {n(g.KEY_L[1]-g.KEY_L[0])}, LENS_BOX = 12, KNOB_R = 7, DIAL_R = 8.5f;"]
    order = ["TUNE", "CUTOFF", "RESONANCE", "ENV MOD", "DECAY", "ACCENT", "SLIDE TIME", "FILTER FM", "ACC DECAY", "DRIVE", "VOLUME"]
    out.append("const Spot KNOB_AT[11] = {"+", ".join(f"{{{n(pc.KNOBS[k][0]-X0)}, {n(pc.KNOBS[k][1]-Y0)}}}" for k in order)+"};       // in the order of Param")
    out.append(f"const Spot DIAL_AT = {{{n(g.ENC[0]-X0)}, {n(g.ENC[1]-Y0)}}}, SWITCH_AT = {{{n(g.SWITCH[0]-X0)}, {n(g.SWITCH[1]-Y0)}}};")
    keys = [pc.KEY_AT.get(k) for k in control_board.NAMES]           # None: the encoder's switch and inputs that aren't used
    out.append(f"const Spot KEY_AT[{len(keys)}] = {{"+", ".join(f"{{{n(k[0]-g.KEY_W/2-X0)}, {n(g.span(k[1])[0]-Y0)}}}" if k else "{-99, -99}" for k in keys)+"};              // upper left corners, in the firmware's order; -99: no such key")
    out.append(f"const Spot LENS_AT[{len(keys)}] = {{"+", ".join(f"{{{n(k[0]-X0)}, {n(k[1]-pc.LED_UP-Y0)}}}" if k else "{-99, -99}" for k in keys)+"};")
    out.append(f"const float SCREEN[4] = {{{', '.join(n(v) for v in (DISPLAY[0]-X0, DISPLAY[1]-Y0, DISPLAY[2]-X0, DISPLAY[3]-Y0))}}};")
    for k, v in place.items():
        out.append(f"const Piece {k}[{len(v)}] = {{"+", ".join(f"{{{x}, {y}, {im.width}, {im.height}}}" for x, y, im in v)+"};")
    open(os.path.join(HERE, "..", "src", "layout.h"), "w", encoding="utf-8", newline="\n").write("\n".join(out)+"\n")


if __name__ == "__main__":
    main()
