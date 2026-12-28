"""3D models for the parts KiCad has none for, or only at another height, as coloured STEP files in hardware/parasynth.3dshapes.
gen_pcb.py points the footprints at them. Needs CadQuery, in an ordinary Python 3.10 to 3.12 (pip install cadquery).

Each is drawn in its footprint's frame: x right, footprint y down (model y = -y), z up from the board. Sizes are from the
makers' drawings:
  jack     CUI SJ1-3533NG: body 8.2 x 14 x 12.3, nose 6 mm wide and 4 mm long, axis 7.0 above the board
  pots     Alps RK09K1130 and RK09K12C: body 9.8 x 12, 6.8 high, shaft tip at 15 mm (single) and 20 mm (dual)
  encoder  Alps EC11E18244A5: body 4.5 high, bushing 7 mm to 11.5, shaft tip at 24.5
  switch   Shou Han SS-12D07VG4: body 8.7 x 4.4 x 4.7, lever 2 x 2 x 4, 2 mm travel
  button   ZX-QC66-8.5TP: 6 x 6 x 3.45 body, stem 3.5 mm wide, 8.5 high
  display  HS91L02W2C01: 38 x 12 x 1.2 board, 30 x 11.56 x 1.4 glass, lit area 22.38 x 5.58
  trimmer  Bourns TC33X-2, 1.2 high;  small button XKB TS-1187A, 1.5 high;  USB-C HRO TYPE-C-31-M-12, 3.26 high"""
import os
import cadquery as cq
from paths import HW

OUT = os.path.join(HW, "parasynth.3dshapes")
C = lambda *v: cq.Color(*v)
BLACK, DARK, CHROME, STEEL, GOLD, TIN = C(.08, .08, .09), C(.18, .18, .2), C(.78, .79, .82), C(.62, .63, .66), C(.86, .69, .25), C(.75, .75, .73)
GLASS, LIT, BLUE, WHITE = C(.03, .03, .05), C(.55, .75, .95), C(.05, .12, .3), C(.92, .92, .9)


def box(x1, x2, y1, y2, z1, z2):
    return cq.Workplane("XY").box(x2-x1, y2-y1, z2-z1, centered=False).translate((x1, -y2, z1))


def cyl(x, y, d, z1, z2):
    return cq.Workplane("XY").circle(d/2).extrude(z2-z1).translate((x, -y, z1))


def cyl_y(y1, y2, x, z, d):
    return cq.Workplane("XZ").circle(d/2).extrude(y2-y1).translate((x, -y1, z))


def join(parts):
    out = parts[0]
    for p in parts[1:]:
        out = out.union(p)
    return out


def model(name, *parts):
    a = cq.Assembly(name=name)
    for i, (shape, color) in enumerate(parts):
        a.add(shape, name=f"{name}_{i}", color=color)
    a.export(os.path.join(OUT, name+".step"))
    print("wrote", name)


def shaft(x, y, z1, tip, flat):
    """6 mm shaft with a flat (4.5 mm left) over its top `flat` mm. At mid-turn the flat faces the terminals (-x)."""
    return cyl(x, y, 6.0, z1, tip).edges(">Z").chamfer(0.5).cut(box(x-4, x-1.5, y-4, y+4, tip-flat, tip+1))


def pot(name, tip, flat, pins):
    body = box(1.0, 13.0, -2.4, 7.4, 0.8, 6.8).edges("|Z").fillet(0.8)
    rivets = join([cyl(x, y, 1.6, 6.8, 7.6) for x in (3.0, 11.0) for y in (-0.7, 5.7)])
    legs = [box(6.0, 8.0, y-0.3, y+0.3, -3.8, 5.0) for y in (-2.3, 7.3)]+[box(x-0.2, x+0.2, y-0.4, y+0.4, -3.2, z) for x, y, z in pins]
    legs += [box(x-0.2, 1.4, y-0.4, y+0.4, z-0.4, z) for x, y, z in pins]
    model(name, (body, STEEL), (rivets.union(join(legs)), TIN), (shaft(7.0, 2.5, 6.8, tip, flat), DARK))


def jack():
    ax, az = 0.9, 7.0
    body = box(-4.0, 4.2, -1.2, 12.8, 0.0, 12.3)
    nose = cyl_y(-5.2, -1.2, ax, az, 6.0).faces("<Y or >Y").edges().chamfer(0.3)
    bore = cyl_y(-6.0, 11.0, ax, az, 3.6)
    ring = cyl_y(-5.25, -1.0, ax, az, 4.8).cut(bore)
    pins = join([box(x-0.75, x+0.75, y-0.2, y+0.2, -3.3, 0.3) for x, y in ((0, 0), (2.0, 2.4), (2.0, 7.9))])
    model("Jack_3.5mm_CUI_SJ1-3533NG_Horizontal", (body.union(nose).cut(cyl_y(-6.0, 11.0, ax, az, 4.8)), BLACK), (ring, CHROME), (pins, TIN))


def encoder():
    x, y = 7.5, 2.5
    body = box(1.5, 13.5, -3.35, 8.35, 0.0, 4.5).edges("|Z").fillet(0.5)
    legs = [box(6.2, 8.8, a-0.2, a+0.2, -3.5, 2.0) for a in (-3.3, 8.3)]+[cyl(a, b, 0.8, -3.5, 1.0) for a in (0, 14.5) for b in (0, 5)]+[cyl(0, 2.5, 0.8, -3.5, 1.0)]
    legs += [box(0, 1.6, b-0.4, b+0.4, 0.6, 1.0) for b in (0, 2.5, 5)]+[box(13.4, 14.5, b-0.4, b+0.4, 0.6, 1.0) for b in (0, 5)]
    model("RotaryEncoder_Alps_EC11E-Switch_Vertical_H20mm", (body, STEEL), (cyl(x, y, 7.0, 4.5, 11.5), CHROME), (join(legs), TIN),
          (shaft(x, y, 11.5, 24.5, 10.0), CHROME))


def slider():
    body = box(-4.35, 4.35, -2.2, 2.2, 0.0, 4.7).edges("|X and >Z").fillet(0.5)
    legs = [box(a-0.2, a+0.2, -0.6, 0.6, -2.5, 1.0) for a in (-4.15, 4.15)]+[box(a-0.25, a+0.25, -0.15, 0.15, -2.6, 1.0) for a in (-2, 0, 2)]
    model("SW_Slide_SPDT_SS12D07", (body, STEEL), (box(-2.0, 0.0, -1.0, 1.0, 4.7, 8.7), BLACK), (join(legs), TIN))


def button():
    body = box(-3.0, 3.0, -3.0, 3.0, 0.1, 3.2)
    cover = box(-3.0, 3.0, -3.0, 3.0, 3.2, 3.45)
    legs = join([box(min(s*2.9, s*4.3), max(s*2.9, s*4.3), a-0.35, a+0.35, 0.0, 0.25) for s in (-1, 1) for a in (-2.25, 2.25)])
    model("SW_Push_6x6mm_H8.5mm", (body.union(cyl(0, 0, 3.5, 3.45, 8.5)), BLACK), (cover, STEEL), (legs, TIN))


def display():
    """Seen from the front with the pins at the left, pin 1 is the front one: the footprint is turned by 180 degrees."""
    z = 2.54
    px = lambda a: 1.5-a                                                       # from the module's pin end
    py = lambda b: -2.19+b                                                     # from the pin 1 edge
    pcb = box(px(38), px(0), py(0), py(12), z, z+1.2)
    glass = box(px(35.5), px(5.5), py(0.22), py(11.78), z+1.2, z+2.6)
    lit = box(px(30.0), px(7.62), py(4.05), py(9.63), z+2.6, z+2.62)
    model("OLED_0.91in_HS91L02W2C01", (pcb, BLUE), (glass, GLASS), (lit, LIT))


def trimmer():
    model("Potentiometer_Bourns_TC33X_Vertical", (box(-2.0, 1.8, -1.5, 1.5, 0.0, 0.5), WHITE), (cyl(0, 0, 3.0, 0.5, 1.2).cut(
        box(-1.05, 1.05, -0.25, 0.25, 0.8, 1.3)).cut(box(-0.25, 0.25, -1.05, 1.05, 0.8, 1.3)), STEEL),
        (join([box(-2.05, -1.2, a-0.4, a+0.4, 0, 0.55) for a in (-1, 1)]+[box(1.1, 1.85, -0.75, 0.75, 0, 0.55)]), TIN))


def small_button():
    legs = join([box(min(s*2.4, s*3.3), max(s*2.4, s*3.3), a-0.3, a+0.3, 0, 0.2) for s in (-1, 1) for a in (-1.85, 1.85)])
    model("SW_Push_1P1T_XKB_TS-1187A", (box(-2.55, 2.55, -2.55, 2.55, 0.05, 1.0).edges("|Z").chamfer(1.0), STEEL), (cyl(0, 0, 2.0, 1.0, 1.5), BLACK), (legs, TIN))


def usb_c():
    w, h, y1, y2 = 8.94, 3.26, -3.65, 3.65
    slot = lambda a, b, p, q: cq.Workplane("XZ", origin=(0, -p, h/2)).rect(a, b).extrude(q-p).edges("|Y").fillet(b/2-0.01)
    shell = slot(w, h, y1, y2).cut(slot(w-0.6, h-0.6, y1+1.2, y2+0.1))
    leads = [box(x-0.12, x+0.12, -4.6, -3.4, 0, 0.15) for x in (-3.25, -2.45, -1.75, -1.25, -0.75, -0.25, 0.25, 0.75, 1.25, 1.75, 2.45, 3.25)]
    leads += [box(x-0.3, x+0.3, y-n/2, y+n/2, -1.4, 1.0) for x in (-4.32, 4.32) for y, n in ((-3.13, 1.7), (1.05, 1.2))]
    model("USB_C_Receptacle_HRO_TYPE-C-31-M-12", (shell, STEEL), (box(-3.3, 3.3, -2.4, 3.0, h/2-0.35, h/2+0.35), BLACK), (join(leads), GOLD))


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    pot("Potentiometer_Alps_RK09K_Single_Vertical", 15.0, 6.0, [(0, 0, 2.2), (0, 2.5, 2.2), (0, 5, 2.2)])
    pot("Potentiometer_Alps_RK09K12C_Double_Vertical", 20.0, 7.0, [(0, 0, 2.2), (0, 2.5, 2.2), (0, 5, 2.2), (-2.5, 0, 4.4), (-2.5, 5, 4.4)])
    jack(); encoder(); slider(); button(); display(); trimmer(); small_button(); usb_c()
