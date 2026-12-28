"""Control-board floor plan: the panel. Everything a hand touches is fixed here; place.py fits the small parts between.

Local mm, x right, y towards the player, (0, 0) at the rear left corner, seen from the front. Every part is on the front,
so it takes one reflow, except the three sockets, which are soldered to the underside last and meet the main board."""
import control_board, placement_main as main

OX, OY = 30.0, 40.0
W, H, R_CORNER = 235.0, 120.0, 3.0
LAYERS, TITLE, BOOST = 2, "paraSynth One  control  rev 1.0", None
MAIN_AT = (58.5, 17.0)                   # the main board's corner under this board; it is seen from its top, same way up
B = control_board.BOARD
PARTS = {p["ref"]: p for p in B.parts}
BLOCK = {p["ref"]: next(iter(p["units"].values())) for p in B.parts}


def ref(value, kind=None):
    hits = [p["ref"] for p in B.parts if p["value"] == value and kind in (None, p["kind"])]
    assert len(hits) == 1, (value, hits)
    return hits[0]


def knob(name):
    hits = [p["ref"] for p in B.parts if p["kind"].startswith("POT") and p["value"] == f"{name} {p['kind'][3:]}" or p["kind"] == "ENCODER" and p["value"] == name]
    assert len(hits) == 1, (name, hits)
    return hits[0]


COL = [13.25+13.5*i+2*(i//4) for i in range(16)]                                        # step buttons, in fours
KNOB_X = [25.5, 49.5, 73.5, 97.5, 121.5, 145.5]
ROW1, ROW2, KEYS_Y, STEPS_Y = 36.0, 62.0, 81.0, 103.0
KNOBS = {**{n: (x, ROW1) for n, x in zip(("TUNE", "CUTOFF", "RESONANCE", "ENV MOD", "DECAY", "ACCENT"), KNOB_X)},
         "SLIDE TIME": (KNOB_X[0], ROW2), "FILTER FM": (KNOB_X[1], ROW2), "ACC DECAY": (KNOB_X[4], ROW2), "DRIVE": (KNOB_X[5], ROW2),
         "TEMPO / VALUE": (187.0, ROW2), "VOLUME": (216.0, ROW2)}
KEY_COL = dict(zip(control_board.KEYS, (0, 1, 2, 3, 4, 5, 6, 7, 12, 13, 14, 15)))
JACKS = {"MIDI IN": 38, "MIDI OUT": 56, "CV IN": 84, "GATE IN": 102, "CV OUT": 120, "GATE OUT": 138, "LINE": 176, "PHONES": 196}
LED_UP = 6.3                             # light above its button, under the same translucent cap

FIXED = {}
for name, (x, y) in KNOBS.items():
    FIXED[knob(name)] = (x-2.5, y+(7.5 if name == "TEMPO / VALUE" else 7.0), 90, "T")        # pin 1; terminals face the player, shaft at (x, y)
for name, col, y in [(n, i, STEPS_Y) for i, n in enumerate(control_board.STEPS)]+[(n, c, KEYS_Y) for n, c in KEY_COL.items()]:
    FIXED[ref(name, "BUTTON")] = (COL[col], y, 90, "T")
    FIXED[ref(name, "LED")] = (COL[col], y-LED_UP, 0, "T")
for name, x in JACKS.items():
    FIXED[ref(name)] = (x-0.9, 2.4, 0, "T")                                             # nose reaches 2.8 mm past the edge, through the case
FIXED[ref("USB-C")] = (14.0, 3.0, 180, "T")
FIXED[ref("SAW / SQUARE")] = (KNOB_X[2]+12, ROW2, 0, "T")
OLED = ref("OLED 0.91in")
FIXED[OLED] = (184.5, ROW1+3.81, 180, "T")                                              # with its pins at the left, the module's pin 1 is the front one
REACH = {OLED: (-36.7, -2.4, 1.7, 10.0)}                                                 # the module lies over this area, in the footprint's frame
for name, r in (("digital", main.J_DIG), ("analog1", main.J_CV), ("analog2", main.J_AUD)):
    x, y, rot, _ = main.FIXED[r]
    FIXED[ref(name)] = (x+MAIN_AT[0], y+MAIN_AT[1], rot, "B")
HOLES = [p["ref"] for p in B.parts if p["kind"] == "HOLE"]
SPACERS = [(main.FIXED[h][0]+MAIN_AT[0], main.FIXED[h][1]+MAIN_AT[1]) for h in main.HOLES]
CASE = [(4.5, 4.5), (230.5, 4.5), (4.5, 115.5), (230.5, 115.5)]
FIXED.update({h: (x, y, 0, "T") for h, (x, y) in zip(HOLES, SPACERS+CASE)})

BOTTOM_ONLY = {"SOCKET40"}
TOP_ONLY = {p["kind"] for p in B.parts}-BOTTOM_ONLY-{"HOLE"}
REGION, ELSEWHERE = {}, (0, 0, W, H)
CALM = {"+3V3", "+5V", "R6", "R5"}
TIGHT = {"VBUS": 1.5, "USB_DP": 2, "USB_DM": 2, "CV_IN": 1.5, "GTI_B": 2, "MIN_A": 1.5, "CC1": 1.5, "CC2": 1.5}
# the lights' supply side can be long; resistors sit beside their light
TIGHT.update({f"LIT{i}K": 2.0 for i in range(1, 29)})


def net_weight(n):
    return 0.0 if n == "GND" else 0.12 if n in CALM else TIGHT.get(n, 1.0)


def near():
    """[(ref, pad, ref, pad, weight)]: chip capacitors beside the supply pin, protection beside its jack."""
    out, last = [], None
    jack = lambda net: next((p["ref"], k) for p in B.parts if p["kind"] in ("JACK", "USBC") for k, v in p["nets"].items() if v == net)
    for p in B.parts:
        if p["ref"][0] == "U":
            last = p
        n = p["nets"]
        if p["kind"] in ("100n", "10u") and n["2"] == "GND" and n["1"] in ("+3V3", "+5V") and last:
            pin = next((k for k, v in last["nets"].items() if v == n["1"]), None)
            if BLOCK[p["ref"]].startswith("WAVEFORM"):
                out.append((p["ref"], "1", OLED, "2", 3))
            elif pin and BLOCK[p["ref"]] == BLOCK[last["ref"]]:
                out.append((p["ref"], "1", last["ref"], pin, 3))
        if p["kind"] == "ESD":
            out.append((p["ref"], "1", *jack(n["1"]), 3))
        if p["kind"] == "TVS5V":
            out.append((p["ref"], "1", *jack("VBUS"), 3))
        if p["kind"] == "USBLC6":
            out.append((p["ref"], "1", *jack("USB_DP"), 4))
    return out
