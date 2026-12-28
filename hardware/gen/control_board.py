"""Control board: every knob, button, light and jack, plus USB power entry."""
from links import PINS
from parts import Board

b = BOARD = Board("parasynth_control", "paraSynth One: control board", 201)
R, C, D, Q = b.R, b.C, b.D, b.Q
STEPS = [f"STEP {i}" for i in range(1, 17)]
KEYS = ["PLAY", "REC", "PATTERN", "COPY", "LENGTH", "SHIFT", "OCT-", "OCT+", "ACCENT", "SLIDE", "TIE", "REST"]
NOTES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B", "HIGH C"]                  # the keyboard

b.block("TO THE MAIN BOARD", "Sockets on the underside. Pin numbers match on both boards.")
for name in ("digital", "analog1", "analog2"):
    b.add("SOCKET40", PINS[name], value=name)

b.block("USB-C AND PROTECTION", "The only power input. About 390 mA with everything on.")
usb = {p: "GND" for p in ("A1", "A12", "B1", "B12", "SH")}
usb.update({p: "VBUS" for p in ("A4", "A9", "B4", "B9")})
usb.update({"A5": "CC1", "B5": "CC2", "A6": "USB_DP", "B6": "USB_DP", "A7": "USB_DM", "B7": "USB_DM", "A8": None, "B8": None})
b.add("USBC", usb)
R(5.1e3, "CC1", "GND"); R(5.1e3, "CC2", "GND")
b.add("USBLC6", {"1": "USB_DP", "6": "USB_DP", "3": "USB_DM", "4": "USB_DM", "2": "GND", "5": "VBUS"})
D("GND", "VBUS", "TVS5V"); C("2u2", "VBUS")
b.add("FUSE", ["VBUS", "+5V"]); C("10u", "+5V"); C("100n", "+5V")

b.block("MIDI IN", "3.5 mm TRS type A: ring is DIN pin 4, tip is DIN pin 5. Isolated, so the sleeve stays open.")
b.add("JACK", {"T": "MIN_T", "R": "MIN_R", "S": None}, value="MIDI IN")
R(220, "MIN_R", "MIN_A"); D("MIN_T", "MIN_A")
b.add("H11L1", {"1": "MIN_A", "2": "MIN_T", "3": None, "4": "MIDI_RX", "5": "GND", "6": "+3V3"})
C("100n", "+3V3"); R(1e3, "+3V3", "MIDI_RX")

b.block("MIDI OUT", "3.3 V drive. Two 100R in parallel share the heat if the plug shorts the jack.")
b.add("JACK", {"T": "MOUT_T", "R": "MOUT_R", "S": "GND"}, value="MIDI OUT")
R(100, "+3V3", "MOUT_R"); R(100, "+3V3", "MOUT_R"); R(10, "MIDI_TX", "MOUT_T")
b.add("ESD", ["MOUT_T", "GND"]); b.add("ESD", ["MOUT_R", "GND"])

b.block("CV AND GATE JACKS", "CV IN: 0 to 10 V, 1 V per octave. GATE IN: on above about 2 V. GATE OUT: 5 V.")
b.add("JACK", {"T": "CVI_T", "R": None, "S": "GND"}, value="CV IN")
R(100e3, "CVI_T", "CV_IN"); R(47e3, "CV_IN", "GND"); C("10n", "CV_IN"); D("CV_IN", "+3V3"); D("GND", "CV_IN")
b.add("JACK", {"T": "GTI_T", "R": None, "S": "GND"}, value="GATE IN")
R(47e3, "GTI_T", "GTI_B"); R(22e3, "GTI_B", "GND"); D("GND", "GTI_B"); Q("NPN", "GATE_IN_N", "GTI_B", "GND"); R(10e3, "+3V3", "GATE_IN_N")
b.add("JACK", {"T": "CV_OUT", "R": None, "S": "GND"}, value="CV OUT"); b.add("ESD", ["CV_OUT", "GND"])
b.add("JACK", {"T": "GTO_T", "R": None, "S": "GND"}, value="GATE OUT"); R(470, "GATE_OUT", "GTO_T"); b.add("ESD", ["GTO_T", "GND"])

b.block("LINE AND PHONES", "LINE: use a normal mono or balanced cable. The ring senses the far end's ground.")
b.add("JACK", {"T": "LINE_TIP", "R": "LINE_SENSE", "S": "GND"}, value="LINE"); b.add("ESD", ["LINE_TIP", "GND"])
b.add("JACK", {"T": "HP_L", "R": "HP_R", "S": "GND"}, value="PHONES")


def knob(kind, name, hi, wiper, lo):
    """hi is the clockwise end."""
    b.add(kind, {"3": hi, "2": wiper, "1": lo, "MP": "GND"}, value=f"{name} {kind[3:]}")


def dual(name, a, c):
    p = b.add("POT2x50k", {"3": a[0], "2": a[1], "1": a[2], "6": c[0], "5": c[1], "4": c[2]}, value=f"{name} 2x50k")
    assert a[2] == c[2], "the sections share their low end"
    p["units"] = {1: b.blocks[-1][0], 2: b.blocks[-1][0]}


b.block("KNOBS", "Every sound knob acts on the analog circuit. Only TUNE is read by the controller.",
        "SLIDE TIME and DRIVE are variable resistors: more resistance clockwise.")
knob("POT10k", "TUNE", "+3V3", "TUNE_W", "GND"); C("100n", "TUNE_W")
knob("POT10k", "CUTOFF", "R5", "CUT_W", "GND")
dual("RESONANCE", ("RES_HI", "RES_W", "GND"), ("RB_HI", "RB_W", "GND"))
knob("POT10k", "ENV MOD", "ENV", "EM_W", "VBEM")
knob("POT10k", "DECAY", "ENV_DT", "DEC_W", "GND")
knob("POT10k", "ACCENT", "ACC_HI", "ACC_W", "GND")
knob("POT10k", "ACC DECAY", "ENV_DT", "ADEC_W", "GND")
knob("POT50k", "FILTER FM", "FM_HI", "FM_W", "GND")
knob("POT50k", "SLIDE TIME", "SLA_P", "SLA_P", "SLA_D")
knob("POT50k", "DRIVE", "DRV_O", "DRV_O", "DRV_FB")
knob("POT50k", "VOLUME", "VOL_HI", "VOL_W", "R6")

b.block("WAVEFORM, ENCODER, DISPLAY", "Switch open: saw. Closed: square.")
b.add("SLIDER", {"1": None, "2": "WAVE_SEL", "3": "GND"}, value="SAW / SQUARE")
b.add("ENCODER", {"A": "ENC_A", "B": "ENC_B", "C": "GND", "S1": "ENC_SW", "S2": "GND", "MP": "GND"}, value="TEMPO / VALUE")
for n in ("ENC_A", "ENC_B"):
    R(10e3, "+3V3", n); C("10n", n)
b.add("OLED", ["GND", "+3V3", "SCL", "SDA"]); C("10u", "+3V3"); C("100n", "+3V3")

# in the order they are read, eight to a chip; the lights have the same order. ENC_SW is the encoder's push switch, which has no light
NAMES = STEPS+KEYS+["ENC_SW", None, None, None]+NOTES
IN165 = ["11", "12", "13", "14", "3", "4", "5", "6"]                        # D0..D7
OUT595 = ["15", "1", "2", "3", "4", "5", "6", "7"]                         # QA..QH
for g in range(6):
    names = NAMES[g*8:g*8+8]; names += [None]*(8-len(names)); used = [n for n in names if n and n != "ENC_SW"]
    b.block(f"BUTTONS {used[0]} TO {used[-1]}", *(["Input 5 is the encoder's push switch. 6 to 8 are unused."] if g == 3 else []))
    ins = ["GND" if n is None else n if n == "ENC_SW" else f"BTN{g*8+i+1}" for i, n in enumerate(names)]
    b.add("HC165", {**dict(zip(IN165, ins)), "1": "BTN_LOAD", "2": "SR_CLK", "15": "GND", "16": "+3V3", "8": "GND", "7": None,
                    "10": "GND" if g == 5 else f"BTN_Q{g+2}", "9": "SR_MISO" if g == 0 else f"BTN_Q{g+1}"})
    C("100n", "+3V3")
    for net, name in zip(ins, names):
        if name in used:
            b.add("BUTTON", [net, "GND"], value=name)
    for net in ins:
        if net != "GND":
            R(10e3, "+3V3", net)
for g in range(6):
    names = [None if n == "ENC_SW" else n for n in NAMES[g*8:g*8+8]]; names += [None]*(8-len(names)); used = [n for n in names if n]
    b.block(f"LIGHTS {used[0]} TO {used[-1]}", *(["About 1 mA each. Off until the controller pulls LED_OFF low."] if g == 0 else []))
    lit = [n and f"LIT{g*8+i+1}" for i, n in enumerate(names)]
    b.add("HCT595", {**dict(zip(OUT595, lit)), "16": "+5V", "8": "GND", "10": "+5V", "11": "SR_CLK", "12": "LED_LATCH",
                     "13": "LED_OFF", "14": "SR_MOSI" if g == 0 else f"LED_Q{g}", "9": None if g == 5 else f"LED_Q{g+1}"})
    C("100n", "+5V")
    if g == 0:
        R(10e3, "+3V3", "LED_OFF")
    for net, name in zip(lit, names):
        if not name:
            continue
        b.add("LED", {"2": net, "1": net+"K"}, value=name); R(2.2e3, net+"K", "GND")

b.block("MECHANICAL")
for _ in range(8):
    b.add("HOLE", {})
FLAGS = ["GND", "VBUS", "+5V", "+3V3"]
