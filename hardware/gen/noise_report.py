"""Measures what the rule check can't: fast nets running beside or over sensitive ones, the width of supply tracks,
the length of critical nets, and ground pads with no via or plane contact nearby. Run with KiCad's Python."""
import math
from collections import defaultdict
import numpy as np
import pcbnew
from pick import PCB, pl

mm = pcbnew.ToMM
FAST = {"BST_SW", "DAC_SCK", "DAC_SDI", "DAC_CS", "DAC5_SCK", "DAC5_SDI", "DAC5_CS", "SR_CLK", "SR_MOSI", "SR_MISO", "LED_LATCH", "BTN_LOAD", "SCL", "SDA", "USB_DP", "USB_DM",
        "MIDI_RX", "MIDI_TX", "LED_OFF", "SWCLK", "SWDIO", "CMP_O", "VCO_SENSE"} | {f"{a}_Q{i}" for a in ("BTN", "LED") for i in range(1, 5)}
SENSITIVE = {"VCO_CAP", "VCO_B", "VCO_E", "VCO_REF", "VCO_TS", "PITCH", "SLA_C", "SLA_S", "SLA_P", "SLA_D", "SUM", "SUM_G", "CUT_FB", "CUT_BB", "CUT_E", "CUT_BR", "LAD_BL", "LAD_BR", "LAD_TAIL",
             "LAD_IN", "DIF_P", "DIF_M", "IA1", "IA2", "INV_M", "RES_P", "RES_W", "RES_HI", "VCA_P", "VCA_N", "VCA_I", "VCA_S", "DRV_FB", "DRV_G", "ENV_C", "VEG_C", "LIN_N", "LIN_P", "OUT_G",
             "HPL_G", "HPR_G", "VOL_W", "VOL_HI", "DAC_A", "DAC_B", "R5", "R6O", "CUT_W", "EM_W", "DEC_W", "ADEC_W", "FM_W", "FM_HI", "ACC_W", "ACC_HI", "RB_W", "RB_HI", "TUNE_W", "CV_IN", "VBEM", "LINE_SENSE", "WAVE_SEL"} | {f"L{i}{s}" for i in (1, 2, 3, 4) for s in "LR"}
SEES = {0: (0,), 2: (2, 6), 6: (2, 6)} if pl.LAYERS == 4 else {0: (0, 2), 2: (0, 2)}      # copper layers with no ground plane between them (F, B, In2)


def points(t, step=0.1):
    a, b = t.GetStart(), t.GetEnd()
    n = max(2, int(mm(t.GetLength())/step)+1)
    return np.column_stack([np.linspace(mm(a.x), mm(b.x), n), np.linspace(mm(a.y), mm(b.y), n)])


def main():
    b = pcbnew.LoadBoard(PCB)
    tracks, width, length, vias = defaultdict(list), {}, defaultdict(float), defaultdict(int)
    for t in b.GetTracks():
        n = t.GetNetname().lstrip("/")
        if t.GetClass() == "PCB_VIA":
            vias[n] += 1; continue
        w = mm(t.GetWidth())
        tracks[n].append(t); length[n] += mm(t.GetLength()); width[n] = min(width.get(n, 9), w)
    fast = defaultdict(list)
    for n in FAST:
        for t in tracks[n]:
            fast[t.GetLayer()].append((n, points(t), mm(t.GetWidth())/2))
    found = defaultdict(lambda: [0.0, 9.0])
    for s in SENSITIVE:
        for t in tracks[s]:
            p = points(t); half = mm(t.GetWidth())/2; step = mm(t.GetLength())/max(1, len(p)-1)
            for layer in SEES.get(t.GetLayer(), ()):
                for n, q, hw in fast[layer]:
                    gap = np.sqrt(((p[:, None]-q[None])**2).sum(2)).min(1)-half-hw
                    m = gap < 0.5
                    if m.any():
                        k = found[s, n, "same layer" if layer == t.GetLayer() else "layer above/below"]
                        k[0] += float(m.sum()*step); k[1] = min(k[1], float(gap.min()))
    print("fast nets within 0.5 mm of sensitive ones, longest first:")
    for (s, n, how), (l, g) in sorted(found.items(), key=lambda k: -k[1][0])[:25]:
        print(f"  {s:8} beside {n:9} for {l:5.1f} mm, gap {max(0, g):.2f} mm, {how}")
    print("supplies: "+", ".join(f"{n} {width[n]:.2f} mm wide, {length[n]:.0f} mm, {vias[n]} vias" for n in sorted(width) if n.startswith("+") or n in ("BST_SW", "R6", "HPL_O", "HPR_O")))
    print("critical nets: "+", ".join(f"{n} {length[n]:.0f} mm/{vias[n]}v" for n in ("VCO_CAP", "VCO_B", "VCO_E", "PITCH", "SLA_C", "SUM", "VCA_I", "LAD_TAIL", "USB_DP", "USB_DM", "DAC_A", "DRV_FB", "RES_W", "VOL_W", "CUT_W") if length[n]))
    gv = np.array([(mm(t.GetPosition().x), mm(t.GetPosition().y)) for t in b.GetTracks() if t.GetClass() == "PCB_VIA" and t.GetNetname() == "GND"]
                  + [(mm(p.GetPosition().x), mm(p.GetPosition().y)) for f in b.GetFootprints() for p in f.Pads() if p.GetNetname() == "GND" and p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH])
    far = []
    for f in b.GetFootprints():
        for p in f.Pads():
            if p.GetNetname() == "GND" and p.GetAttribute() == pcbnew.PAD_ATTRIB_SMD:
                d = np.hypot(*(gv-(mm(p.GetPosition().x), mm(p.GetPosition().y))).T).min()
                far.append((round(float(d), 1), f.GetReference()+"."+p.GetNumber()))
    far.sort(reverse=True)
    print(f"{len(far)} surface GND pads; farthest from a hole to the plane: {far[:12]}")


if __name__ == "__main__":
    main()
