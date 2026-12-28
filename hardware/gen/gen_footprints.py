"""Writes the footprints KiCad's libraries lack into hardware/parasynth.pretty, from the makers' drawings."""
import os, re
from paths import FOOTPRINTS, PRETTY


def write(name, text):
    os.makedirs(PRETTY, exist_ok=True)
    with open(os.path.join(PRETTY, name+".kicad_mod"), "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def pad(num, x, y, drill=1.0, size=(1.8, 1.8), shape="circle"):
    return (f'\t(pad "{num}" thru_hole {shape}\n\t\t(at {x} {y})\n\t\t(size {size[0]} {size[1]})\n\t\t(drill {drill})\n'
            '\t\t(layers "*.Cu" "*.Mask")\n\t\t(remove_unused_layers no)\n\t)\n')


def dual_pot():
    """Alps RK09K12C, drawing 10 on page 333 of the RK09K/RK09D data. Same frame as the single RK09K; seen from above
    with the terminals on the left, the outer row is 2.5 mm further out. Terminal 1 serves both sections."""
    name = "Potentiometer_Alps_RK09K12C_Double_Vertical"
    s = open(os.path.join(FOOTPRINTS, "Potentiometer_THT.pretty", "Potentiometer_Alps_RK09K_Single_Vertical.kicad_mod"), encoding="utf-8").read()
    s = s.replace("Potentiometer_Alps_RK09K_Single_Vertical", name).replace("RK09K Single", "RK09K12C double")
    s = re.sub(r'\(descr "[^"]*"\)', '(descr "Alps RK09K12C dual potentiometer, vertical. Pads 1 and 4 are the shared low end")', s)
    s = re.sub(r'\n\t\(model .*?\n\t\)', "", s, flags=re.S)                   # the single pot's 3D model has the wrong pins
    s = s.replace("(start -1.15 ", "(start -3.65 ").replace("(end -1.15 ", "(end -3.65 ")     # courtyard
    s, n = re.subn(r'\t\(pad "[123]" .*?\n\t\)\n', "", s, flags=re.S)
    assert n == 3, n
    pads = pad(1, 0, 0, shape="rect")+pad(3, 0, 2.5)+pad(6, 0, 5)+pad(2, -2.5, 0)+pad(5, -2.5, 5)
    pads += '\t(pad "4" smd circle\n\t\t(at 0 0)\n\t\t(size 1.4 1.4)\n\t\t(layers "F.Cu")\n\t)\n'
    i = s.index('\t(pad "MP"')
    write(name, s[:i]+pads+s[i:])


def slider():
    """Shou Han SS-12D07VG4, drawing HR-DR-SS12D07-00: three pins 2 mm apart in line, two frame legs 8.3 mm apart."""
    name = "SW_Slide_SPDT_SS12D07"
    line = lambda a, b, c, d, layer, w: f'\t(fp_line\n\t\t(start {a} {b})\n\t\t(end {c} {d})\n\t\t(stroke\n\t\t\t(width {w})\n\t\t\t(type solid)\n\t\t)\n\t\t(layer "{layer}")\n\t)\n'
    box = lambda x, y, layer, w: "".join(line(*p, layer, w) for p in ((-x, -y, x, -y), (x, -y, x, y), (x, y, -x, y), (-x, y, -x, -y)))
    prop = lambda k, v, y, layer: (f'\t(property "{k}" "{v}"\n\t\t(at 0 {y} 0)\n\t\t(layer "{layer}")\n\t\t(effects\n\t\t\t(font\n\t\t\t\t(size 1 1)\n'
                                   '\t\t\t\t(thickness 0.15)\n\t\t\t)\n\t\t)\n\t)\n')
    s = (f'(footprint "{name}"\n\t(version 20260206)\n\t(generator "pcbnew")\n\t(generator_version "10.0")\n\t(layer "F.Cu")\n'
         '\t(descr "Vertical slide switch SS12D07VG4, body 8.7 x 4.4 x 4.7 mm, 4 mm lever")\n\t(tags "slide switch SPDT")\n'
         + prop("Reference", "REF**", -3.4, "F.SilkS")+prop("Value", name, 3.4, "F.Fab")+'\t(attr through_hole)\n'
         + box(4.35, 2.2, "F.Fab", 0.1)+line(-4.45, -2.3, 4.45, -2.3, "F.SilkS", 0.12)+line(-4.45, 2.3, 4.45, 2.3, "F.SilkS", 0.12)
         + box(5.25, 2.5, "F.CrtYd", 0.05)
         + "".join(pad(i+1, x, 0, 0.8, (1.4, 2.2), "oval") for i, x in enumerate((-2, 0, 2))))
    for x in (-4.15, 4.15):                                                       # frame legs, 1.2 x 0.4 mm
        s += (f'\t(pad "" thru_hole oval\n\t\t(at {x} 0)\n\t\t(size 1.6 2.4)\n\t\t(drill oval 0.8 1.6)\n\t\t(layers "*.Cu" "*.Mask")\n'
              '\t\t(remove_unused_layers no)\n\t)\n')
    write(name, s+")\n")


if __name__ == "__main__":
    dual_pot(); slider()
    print("footprints:", ", ".join(sorted(os.listdir(PRETTY))))
