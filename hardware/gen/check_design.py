"""Checks both netlists against the libraries, each other and the design's own rules. Exit code 0 = OK."""
import sys
from collections import Counter
import control_board, kilib, links, main_board
from parts import KIND
from values import V

MAIN, CTRL = main_board.BOARD, control_board.BOARD
NO_CODE = {"PINS2", "PINS5", "TP", "HOLE"}
STABLE = ("C0G", "film")
TIMING = {"C_OSC": V["C_OSC"], "C_SL": V["C_SL"], "C_RES": V["C_RES"], "C_RESW": V["C_RESW"], "C_L1": V["C_L1"], "C_L": 3*V["C_L"], "C_IN": V["C_IN"], "C_INV": V["C_INV"],
          "C_FM": V["C_FM"], "C_FB": V["C_FB"], "C_ENV": V["C_ENV"], "C_VEG": V["C_VEG"], "C_AC": V["C_AC"],
          "C_VCA": V["C_VCA"], "C_VOL": V["C_VOL"]}
# C_DRG only sees signal inside the distortion stage, so a ceramic is fine there
OTHER = {"C_DRG": V["C_DRG"], "C_SQ": V["C_SQ"], "C_LOUT": V["C_LOUT"], "C_LSENSE": 100e-6, "C_HPO": 2*V["C_HPO"], "C_FILT": V["C_FILT"]}
LOGIC_3V3 = {n for p in MAIN.parts if p["kind"] == "STM32" for n in p["nets"].values() if n} - {"GND", "+3V3", "+3V3A"}


def farads(p):
    t = p["value"].split()[0]
    return float(t[:-1])*{"p": 1e-12, "n": 1e-9, "u": 1e-6}[t[-1]]


def check():
    errs = []
    for b in (MAIN, CTRL):
        for r, n in Counter(p["ref"] for p in b.parts).items():
            if n > 1:
                errs.append(f"{b.name}: {r} used {n} times")
        for net, pins in b.netmap().items():
            if len(pins) < 2:
                errs.append(f"{b.name}: net {net} has only {pins}")
        for p in b.parts:
            pins, pads = kilib.symbol_pins(p["lib"]), kilib.footprint_pads(p["fp"])
            for x in p["nets"]:
                if x not in pins and x != "MP":
                    errs.append(f"{p['ref']}: pin {x} not on {p['lib']}")
                if p["nets"][x] and x not in pads:
                    errs.append(f"{p['ref']}: pin {x} not on {p['fp']}")
            for x, (unit, name, _) in pins.items():
                if x not in p["nets"]:
                    errs.append(f"{p['ref']}: pin {x} {name} not assigned")
                if unit and unit not in p["units"]:
                    errs.append(f"{p['ref']}: unit {unit} not placed in any block")
            for x in pads:
                if x not in pins and x != "MP" and p["kind"] != "HOLE":
                    errs.append(f"{p['ref']}: pad {x} not on the symbol")
            if not p["lcsc"] and p["kind"] not in NO_CODE:
                errs.append(f"{p['ref']}: no order code")
    both = {p["ref"] for p in MAIN.parts} & {p["ref"] for p in CTRL.parts}
    if both:
        errs.append(f"references used on both boards: {sorted(both)[:8]}")
    # boards: same net on every connector pin, and every shared net crosses a connector
    for name, nets in links.PINS.items():
        assert len(nets) == 40
        for b in (MAIN, CTRL):
            j = next(p for p in b.parts if p["value"] == name)
            if [j["nets"][str(i)] for i in range(1, 41)] != nets:
                errs.append(f"{b.name}: connector {name} differs from links.py")
        if name != "digital":
            for i in range(0, 40, 2):
                if (nets[i] == "GND") == (nets[i+1] == "GND") and nets[i] != "GND":
                    errs.append(f"connector {name}: pins {i+1},{i+2} have no ground")
    crossing = {n for v in links.PINS.values() for n in v}
    for n in set(MAIN.netmap()) & set(CTRL.netmap()) - crossing:
        errs.append(f"net {n} is on both boards but crosses no connector")
    # the socket's pin rows are mirrored, so header pin n meets socket pin n once the socket is on the underside
    h, s = (kilib.footprint_pads(KIND[k][3]) for k in ("HEADER40", "SOCKET40"))
    if any(h[p][0] != (-s[p][0][0], s[p][0][1]) for p in h):
        errs.append("header and socket don't mate pin for pin")
    # design rules
    for p in MAIN.parts:
        if p["kind"] == "CD4053" and LOGIC_3V3 & {p["nets"][x] for x in ("9", "10", "11")}:
            errs.append(f"{p['ref']}: 3.3 V logic drives a 12 V switch directly")
        if p["kind"] == "MCP4822" and LOGIC_3V3 & {p["nets"][x] for x in ("2", "3", "4")}:
            errs.append(f"{p['ref']}: 3.3 V logic drives the DAC directly")
        if p["name"] in TIMING and not p["value"].endswith(STABLE):
            errs.append(f"{p['ref']} ({p['name']}): {p['value']} is not C0G or film")
    for name, want in {**TIMING, **OTHER}.items():
        got = sum(farads(p) for p in MAIN.parts if p["name"] == name)
        if abs(got-want) > 1e-3*want:
            errs.append(f"{name}: capacitors add up to {got:.4g} F, expected {want:.4g}")
    return errs


if __name__ == "__main__":
    e = check()
    print("\n".join(e))
    for b in (MAIN, CTRL):
        print(f"{b.name}: {len(b.parts)} parts, {len(b.netmap())} nets")
    print(f"design FAILED: {len(e)} problems" if e else "design OK")
    sys.exit(bool(e))
