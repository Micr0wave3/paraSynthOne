"""Main-board floor plan: what place.py may move, where, and what pulls parts together.

Local mm, x right, y down, (0, 0) at the board's top-left corner, seen from the top. The top faces the control board and
carries the tall parts. The underside has about 3 mm to the case base and carries every small part, plus what you reach
with the base off: trimmers, RESET and BOOT, test points."""
import main_board

OX, OY = 60.0, 40.0                      # where the board sits on KiCad's page
W, H, R_CORNER = 100.0, 100.0, 3.0
LAYERS, TITLE = 4, "paraSynth One  main  rev 1.0"
REACH = {}                               # ref: box to keep clear when it is larger than the footprint's
B = main_board.BOARD
PARTS = {p["ref"]: p for p in B.parts}
BOOST = "BOOST TO 14.5 V"
BLOCK = {p["ref"]: next(iter(p["units"].values())) for p in B.parts}


def by_value(v):
    return next(p["ref"] for p in B.parts if p["value"] == v)


HOLES = [p["ref"] for p in B.parts if p["kind"] == "HOLE"]
J_DIG, J_CV, J_AUD = (by_value(n) for n in ("digital", "analog1", "analog2"))
# ref: (x, y, rotation, side), positions of pin 1. Digital on the left, controls along the top, audio on the right, so knob
# and audio wiring on the control board never crosses the step buttons. The top one means the boards join only one way.
FIXED = {J_DIG: (4.3, 74.0, 180, "T"), J_CV: (28.0, 5.2, 90, "T"), J_AUD: (98.24, 74.0, 180, "T"),
         by_value("5 V BENCH"): (12.0, 96.0, 90, "T"), by_value("DEBUG"): (11.0, 4.0, 90, "T")}
FIXED.update({h: (x, y, 0, "T") for h, (x, y) in zip(HOLES, ((4.0, 4.0), (96.0, 4.0), (4.0, 96.0), (96.0, 96.0)))})

# One reflow: every small part is on the underside, soldered first on a hot plate while the top is still bare. The parts on
# top are few and big, and go on afterwards with an iron.
TOP_ONLY = {"470n_film", "100u", "47u", "PINS2", "PINS5", "HEADER40"}
BOTTOM_ONLY = {p["kind"] for p in B.parts}-TOP_ONLY-{"HOLE"}
POWER = ("5 V INPUT", "BOOST TO 14.5 V", "CLEAN 12 V")
REGION = {**dict.fromkeys(POWER, (9, 70, 41, 99)), "5 V FOR THE DAC, 3.3 V FOR LOGIC": (9, 50, 42, 99),
          "CONTROLLER": (9, 18, 38, 66), "PITCH DAC": (9, 9, 46, 44), "LOGIC TO THE 12 V SWITCHES": (12, 9, 60, 70),
          "OSCILLATOR": (60, 9, 99, 48), "SQUARE SHAPER, TUNING SENSE": (54, 9, 99, 54),
          "DIODE LADDER": (52, 30, 99, 80), "LADDER OUTPUT AMPLIFIER": (50, 30, 99, 80),
          "HEADPHONES": (42, 50, 94, 97), "VOLUME AND LINE OUT": (42, 45, 94, 97)}
ELSEWHERE = (38, 9, 96, 97)              # analog circuits keep away from the boost and the controller

RAILS = {n for n in B.netmap() if n.startswith("+")}
CALM = RAILS | {"R6", "R6O", "R6E", "R5"}                       # low-impedance nets: length matters little
TIGHT = {"BST_SW": 6, "BST_FB": 3, "VCO_CAP": 10, "VCO_B": 8, "VCO_E": 6, "VCO_REF": 7, "VCO_TS": 5, "CMP_P": 2, "RST_B": 2, "RST_E": 2,
         "LAD_BL": 6, "LAD_BR": 6, "LAD_TAIL": 6, "CUT_FB": 3, "CUT_BB": 2, "CUT_E": 2, "CUT_BR": 5, "SUM": 8, "SLA_C": 5, "ENV_C": 3, "VEG_C": 5,
         "RB_W": 1.5, "VCA_P": 4, "VCA_N": 4, "VCA_S": 6, "VCA_I": 7, "DRV_FB": 2, "RES_P": 5, "IA1": 2, "IA2": 2, "DIF_P": 2, "DIF_M": 2, "INV_M": 2,
         "OUT_G": 2, "HPL_G": 2, "HPR_G": 2, "LIN_N": 2, "LIN_P": 2, "PITCH": 2.5, "CMP_O": 1.5, "NRST": 0.6, "BOOT0": 0.6}
TIGHT.update({f"L{i}{s}": 4 for i in (1, 2, 3, 4) for s in "LR"})


def net_weight(n):
    return 0.0 if n == "GND" else 0.12 if n in CALM else TIGHT.get(n, 1.0)


def near():
    """[(ref, pad, ref, pad, weight)]: supply capacitors beside the pin they serve, the boost's loop, the PTC on its pair."""
    out, last, mcu = [], None, iter(("24", "36", "48", "1", "24"))
    boost = next(p for p in B.parts if p["kind"] == "MT3608")["ref"]
    diode = next(p for p in B.parts if p["kind"] == "SCHOTTKY")["ref"]
    coil = next(p for p in B.parts if p["name"] == "L_BOOST")["ref"]
    for p in B.parts:
        if p["ref"][0] == "U":
            last = p
        n = p["nets"]
        if p["ref"][0] != "C" or n["2"] != "GND" or n["1"] not in RAILS | {"R6O", "R6E"}:
            continue
        rail, block = n["1"], BLOCK[p["ref"]]
        if block == "SECTION SUPPLIES":
            continue
        if rail == "+14V5":
            out += [(p["ref"], "1", diode, "1", 3), (p["ref"], "2", boost, "2", 3)]
        elif last is not None:
            pins = [k for k, v in last["nets"].items() if v == rail]
            if last["kind"] == "STM32" and rail == "+3V3":
                pins = [next(mcu)]
            if pins:
                out.append((p["ref"], "1", last["ref"], pins[0], 3 if p["value"] == "100n" or block in POWER else 1.5))
    out += [(diode, "2", boost, "1", 4), (coil, "2", boost, "1", 3)]
    ptc = next(p for p in B.parts if p["kind"] == "PTC")["ref"]
    pair = next(p for p in B.parts if p["kind"] == "PAIR" and "VCO_CAP" in p["nets"].values())["ref"]
    out.append((ptc, "1", pair, "5", 5))
    return out
