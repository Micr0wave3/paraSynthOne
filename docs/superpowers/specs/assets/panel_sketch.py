"""Draws the paraSynth One panel concept to scale (1 SVG unit = 1 mm)."""
from pathlib import Path

W, H = 241, 126                      # case outline, mm
STEP0, PITCH = 19.25, 13.5           # first step button centre, column pitch
BIG = [(24, "CUTOFF"), (52, "RESONANCE"), (80, "ENV MOD"), (108, "DECAY"), (136, "ACCENT"), (164, "DRIVE")]
SMALL = [(52, "TUNE"), (80, "FILTER FM"), (108, "ACC DECAY"), (136, "SLIDE TIME"), (164, "VOLUME")]
FUNC = {1: "PLAY", 2: "REC", 4: "PATTERN", 5: "COPY", 6: "LENGTH", 8: "SHIFT",
        10: "OCT -", 11: "OCT +", 13: "ACCENT", 14: "SLIDE", 15: "TIE", 16: "REST"}
REAR = [(20, "USB-C"), (50, "MIDI IN"), (66, "MIDI OUT"), (92, "CV IN"), (108, "GATE IN"),
        (124, "CV OUT"), (140, "GATE OUT"), (190, "LINE"), (212, "PHONES")]
INK, DIM, LIT = "#e8e8ea", "#8d8f96", "#3d8bff"
o = []

def text(x, y, s, size=2.3, fill=INK, anchor="middle", weight=500, extra=""):
    o.append(f'<text x="{x}" y="{y}" font-size="{size}" fill="{fill}" text-anchor="{anchor}" font-weight="{weight}" {extra}>{s}</text>')

def rect(x, y, w, h, r, fill, stroke="none", sw=0.3):
    o.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"/>')

def knob(x, y, d, label):
    o.append(f'<circle cx="{x}" cy="{y}" r="{d/2}" fill="#0d0e10" stroke="#4a4c52" stroke-width="0.5"/>')
    o.append(f'<line x1="{x}" y1="{y-d/2+0.8}" x2="{x}" y2="{y-d/2+4}" stroke="{INK}" stroke-width="0.9" stroke-linecap="round"/>')
    text(x, y + d/2 + 4.2, label)

col = lambda n: STEP0 + (n - 1) * PITCH
rect(0, 0, W, H, 5, "#1b1c1f", "#3a3c42")
for x, n in BIG: knob(x, 27, 18, n)
rect(19.5, 52.5, 9, 5, 1, "#0d0e10", "#4a4c52"); rect(20, 53, 4, 4, 0.8, INK)
text(24, 65.2, "SAW / SQUARE")
for x, n in SMALL: knob(x, 55, 12, n)
rect(184, 17, 42, 16, 1.5, "#050506", "#4a4c52")
text(186.5, 23.5, "P 12", 4, LIT, "start", 600); text(223.5, 23.5, "128.0", 4, LIT, "end", 600)
text(186.5, 30, "STEP 5   A#2  ACC", 2.8, LIT, "start")
knob(205, 53, 15, "TEMPO / VALUE")
for n, s in FUNC.items():
    lit = n in (1, 13)
    rect(col(n)-5.5, 76, 11, 8, 1.5, LIT if lit else "#33353a", "#4a4c52"); text(col(n), 88, s, 2)
for n in range(1, 17):
    rect(col(n)-5.75, 98, 11.5, 14, 1.8, LIT if n in (1, 4, 5, 7, 11, 12, 15) else "#33353a", "#4a4c52")
    text(col(n), 117, n, 2.4, INK if n % 4 == 1 else DIM)
text(W-7, 8, "paraSynth One", 3.6, INK, "end", 600)

RY = 140                             # rear edge, drawn as seen from above-left to right
rect(0, RY, W, 30, 3, "#1b1c1f", "#3a3c42")
for x, n in REAR:
    if n == "USB-C": rect(x-4.5, RY+8, 9, 3.2, 1.6, "#050506", DIM)
    else: o.append(f'<circle cx="{x}" cy="{RY+9.6}" r="3" fill="#050506" stroke="{DIM}" stroke-width="0.7"/>')
    text(x, RY+18.5, n, 2.2)
text(0, RY-3, "Rear edge (positions as seen from above)", 3, "#55575e", "start")
text(W/2, 179, "Case 241 x 126 x about 30 mm. Drawn to scale. Lit buttons and screen text are examples.", 3, "#55575e")
svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="-6 -6 {W+12} 192" font-family="Segoe UI, Arial, sans-serif"><rect x="-6" y="-6" width="{W+12}" height="192" fill="#f4f4f2"/>{"".join(o)}</svg>'
Path(__file__).with_name("panel_sketch.svg").write_text(svg, encoding="utf-8")
