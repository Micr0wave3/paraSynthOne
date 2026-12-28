"""Simulates the drawings themselves. KiCad exports both schematics, the boards are joined pin by pin through their
connectors, and every analog part becomes a SPICE device with the value written on the drawing. Only the supplies and
the controller's outputs are replaced by sources. Regulators, logic, LEDs and protection parts are left out."""
import re
import numpy as np
import voice
from vcf import run, V
import check_netlist, control_board, main_board
from parts import DUAL, QUAD

RAILS = {"+12V": 12.0, "+5V": 5.0, "+5VA": 5.0, "+3V3": 3.3, "+3V3A": 3.3}
SKIP = {"SMF5.0A", "PESD5V0S1BA", "B5819W"}
SKIP_PARTS = {"LED", "SW_Push", "TestPoint", "L", "FerriteBead", "Polyfuse", "MountingHole", "USB_C_Receptacle_USB2.0_16P", "AudioJack3",
              "Conn_01x02", "Conn_01x04", "Conn_01x05", "RotaryEncoder_Switch_MP", "USBLC6-2SC6", "H11L1", "74HC165", "74HCT595",
              "74AHCT125", "MCP4822", "STM32F072CBTx", "MT3608", "L7812", "L78L05_SOT89", "TPS7A20xxxDBV"}
# settled voltages at the ends of the capacitors, so a run needn't wait for the supplies and coupling capacitors
SETTLED = {"GND": 0, "R6": 6, "R6O": 6, "R6E": 6, "R6_RAW": 6, "R5_RAW": 5.333, "VB_RAW": 2.495, "VBE_RAW": 0.96, "+14V5": 14.5, "+14V5F": 14.5,
           "+5V_BST": 5, "BST_EN": 5, "VBUS": 5, "NRST": 3.3, "V12_SENSE": 2.16, "VCO_CAP": 5, "VCO_DRV": 1.7, "VCO_REF": 5.333, "SQ_E": 4.5, "SAW": 5,
           "FM_HI": 0, "OSC_SEL": 4.5, "LAD_IN": 3, "LAD_BL": 2.495, "INV_C": 6, "FBK": 6, "FBK_C": 2.495, "ENV_C": 0, "VEG_C": 0, "RB_W": 0, "VCF": 6, "VCA_C": 6,
           "VCA": 6, "VCA_S": 6, "DRV_O": 6, "DRV_FB": 6, "DRV_G": 6, "VOL_D": 6, "VOL_HI": 6, "LSN_C": 6, "LINE_SENSE": 0, "LIN_C": 6, "LINE_TIP": 0,
           "HPL_C": 6, "HPR_C": 6, "HP_L": 0, "HP_R": 0, "WAVE_SEL": 12, "RES_X": 6, "RES_HI": 0, "RES_W": 0, "RES_P": 6, "PITCH_SNS": 0.76, "CV_IN": 0, "TUNE_W": 1.65, "ENC_A": 3.3, "ENC_B": 3.3}
for _s in ("REF", "OSC", "FLT", "ENV", "AMP", "OUT"):
    SETTLED["+12V_"+_s] = 12
SETTLED.update(RAILS)
SETTLED.update({f"L{i}{s}": 0 for i in (1, 2, 3, 4) for s in "LR"})                   # only their difference matters


def number(text):
    """First value written in a part's value field: '4.7k', '100n C0G', '2x100k'."""
    m = re.search(r"(?:^|[ x])(\d+(?:\.\d+)?)(R|k|M|p|n|u)\b", text)
    return float(m[1])*{"R": 1, "k": 1e3, "M": 1e6, "p": 1e-12, "n": 1e-9, "u": 1e-6}[m[2]]


class Drawn:
    def __init__(self):
        self.pin, self.comp = {}, {}
        for tag, b in (("m", main_board.BOARD), ("c", control_board.BOARD)):
            nets, comp = check_netlist.export(b)
            self.comp.update(comp)
            for net, nodes in nets.items():
                for ref, p in nodes:
                    self.pin[ref, p] = (tag, net)
        # join the boards: pin n of each connector on one board meets pin n on the other
        self.join = {}
        conn = {}
        for ref, (value, part) in self.comp.items():
            if part == "Conn_02x20_Odd_Even":
                conn.setdefault(value, []).append(ref)
        assert len(conn) == 3 and all(len(x) == 2 for x in conn.values()), conn
        for a, c in conn.values():
            a, c = sorted((a, c), key=lambda r: self.pin[r, "1"][0], reverse=True)        # main board first
            for n in range(1, 41):
                x, y = self.pin[a, str(n)], self.pin[c, str(n)]
                assert self.join.setdefault(y, x) == x, (y, x, self.join[y])

    def net(self, ref, p):
        k = self.pin.get((ref, p))
        return self.join.get(k, k) if k else ("nc", f"{ref}_{p}")

    def node(self, ref, p):
        return self.name(self.net(ref, p))

    @staticmethod
    def name(net):
        if net[1] == "GND":
            return "0"
        return ("" if net[0] == "m" else net[0]+"_")+net[1].replace("+", "p").replace("-", "n").lower()

    def netlist(self, knobs, square=False, pitch=0.0):
        """pitch: DAC voltage before the first note. knobs: position 0..1 for each knob and trimmer, by the name on the drawing."""
        out, used = [], set()
        settled = {**SETTLED, **dict.fromkeys(("SLA_C", "CVB_F", "CVO_D", "CVO_FB"), pitch)}
        def dev(line, *nodes):
            out.append(line); used.update(nodes)
        for ref, (value, part) in sorted(self.comp.items()):
            n = lambda p: self.node(ref, p)
            if value in SKIP or part in SKIP_PARTS or part == "Conn_02x20_Odd_Even":
                continue
            if part in ("R", "Thermistor_PTC"):
                warm = 1+V["TC_TC"]*(27-25) if part == "Thermistor_PTC" else 1                   # runs are at 27 C
                dev(f"R{ref} {n('1')} {n('2')} {number(value)*warm}", n("1"), n("2"))
            elif part in ("C", "C_Polarized"):
                ic = [settled[self.net(ref, p)[1]] for p in "12"]
                dev(f"C{ref} {n('1')} {n('2')} {number(value)} IC={ic[0]-ic[1]}", n("1"), n("2"))
            elif part.startswith("R_Potentiometer"):
                name = re.sub(r" ?\b(2x)?\d+k\b ?", "", value)
                x = knobs[name]
                used.add(name)
                for a, w, c in (("1", "2", "3"), ("4", "5", "6"))[:2 if "Dual" in part else 1]:
                    r = number(value)
                    dev(f"R{ref}{a} {n(a)} {n(w)} {max(r*x, 1)}\nR{ref}{c} {n(w)} {n(c)} {max(r*(1-x), 1)}", n(a), n(w), n(c))
            elif part in ("BC847", "BC857"):
                dev(f"Q{ref} {n('3')} {n('1')} {n('2')} {'NPN' if part == 'BC847' else 'PNP'}", n("1"), n("2"), n("3"))
            elif part == "BC847BS":
                dev(f"Q{ref}a {n('6')} {n('2')} {n('1')} NPN\nQ{ref}b {n('3')} {n('5')} {n('4')} NPN", *map(n, "123456"))
            elif part == "D":
                dev(f"D{ref} {n('2')} {n('1')} D4148", n("1"), n("2"))
            elif value in ("TLV2374IDR", "TL074CDR", "NJM4556AM", "LM393DR"):
                dual = value in ("NJM4556AM", "LM393DR")
                vp, vn = ("8", "4") if dual else ("4", "11")
                model = {"TLV2374IDR": "OPA_RRIO", "TL074CDR": "OPA_FET", "NJM4556AM": "OPA_HP", "LM393DR": "CMP_OC"}[value]
                for u, (a, b, o) in (DUAL if dual else QUAD).items():
                    dev(f"X{ref}_{u} {n(a)} {n(b)} {n(vp)} {n(vn)} {n(o)} {model}", n(a), n(b), n(o), n(vp))
            elif part == "LM13700":
                for i, (a, b, bias, o) in enumerate((("14", "13", "16", "12"), ("3", "4", "1", "5"))):
                    if n(bias) != "0":                                                   # the spare half is switched off
                        dev(f"X{ref}_{i} {n(a)} {n(b)} {n(bias)} {n('11')} {n('6')} {n(o)} OTA", n(a), n(b), n(bias), n("11"), n(o))
            elif part == "CD4053B":
                assert n("6") == n("7") == n("8") == "0"
                for s, com, lo, hi in (("11", "14", "12", "13"), ("10", "15", "2", "1"), ("9", "4", "5", "3")):
                    k = f"{ref}_{s}".lower()
                    dev(f"B{k}h {k}h 0 V = 0.5+0.5*tanh(3*(V({n(s)})-V({n('16')})/2))\nB{k}l {k}l 0 V = 1-V({k}h)\n"
                        f"C{k} {n(s)} 0 8p IC=12\nX{k}h {n(hi)} {n(com)} {k}h SW4053\nX{k}l {n(lo)} {n(com)} {k}l SW4053", n(s), n(com), n(lo), n(hi), n("16"))
            elif part == "SW_SPDT":
                dev(f"R{ref} {n('2')} {n('3')} {0.1 if square else 1e9}", n("2"), n("3"))
            else:
                raise ValueError(f"no model for {ref} {value} {part}")
        missing = set(knobs)-used
        assert not missing, f"knobs not on the drawing: {missing}"
        out += [f"Vr{i} {self.name(('m', r))} 0 {v}" for i, (r, v) in enumerate(RAILS.items())]
        nodes = sorted(used-{"0"}-set(knobs))
        out += [f"Rleak{i} {x} 0 1e12" for i, x in enumerate(nodes)]
        # 2 pF of wiring on every node, except the timing capacitor's, where it would shift the pitch comparison
        out += [f"Cstray{i} {x} 0 2p" for i, x in enumerate(nodes) if x != "vco_cap"]
        return "\n".join(out)


KNOBS = dict(cut="CUTOFF", reso="RESONANCE", envmod="ENV MOD", decay="DECAY", acc_decay="ACC DECAY", accent="ACCENT",
             drive="DRIVE", slide="SLIDE TIME", volume="VOLUME", fm="FILTER FM")
DEFAULT = dict(cut=0.35, reso=0.75, envmod=0.6, decay=0.3, acc_decay=0.0, accent=0.7, drive=0.35, slide=0.0, volume=0.6, fm=0.0)


def play(pattern, square=False, mute=False, **knobs):
    """The same pattern, knobs and timing as voice.play, on the drawn circuit."""
    k = {**DEFAULT, **knobs}
    text, T = voice.netlist(pattern, **k)
    logic = [x for x in text.split("\n") if x.startswith(("Vdac ", "Vctl ", "Ve_"))]
    assert len(logic) == 5, logic
    pos = {KNOBS[n]: x for n, x in k.items()}
    pos.update({"TUNE": 0.5, "RESO LIMIT": V["T_FB_SET"], "VCA NULL": 0.5})
    drive = "\n".join(logic)+f"""
Bdaca dac_a 0 V = V(dac)
Bdacb dac_b 0 V = V(dac)
* cables: a line input and 32 ohm headphones
Rline line_tip 0 10k
Rring line_sense 0 1
Rhl hp_l 0 32
Rhr hp_r 0 32
Bslide slide 0 V = 3.3*(1-V(ctl))
Vunm unmute 0 {0 if mute else 3.3}"""
    return run(Drawn().netlist(pos, square, pattern[0][0]/14.0)+"\n"+drive, f"tran 20u {T} 0 12u uic", timeout=115, reltol=1e-3)
