"""Part library and the Board class both netlists are built with.

A part is a dict: ref, kind, lib, value, fp, nets {pin: net or None}, units {unit: block title}, lcsc, mpn, own, desc.
'own' marks parts expected to be left over from the microDAC build."""
from values import V

R_FP = "Resistor_SMD:R_0603_1608Metric_Pad0.98x0.95mm_HandSolder"
C_FP = "Capacitor_SMD:C_%s_Pad%s_HandSolder"
C0603, C0805, C1206 = (C_FP % x for x in (("0603_1608Metric", "1.08x0.95mm"), ("0805_2012Metric", "1.18x1.45mm"),
                                           ("1206_3216Metric", "1.33x1.80mm")))
FILM = "Capacitor_THT:C_Rect_L7.2mm_W3.5mm_P5.00mm_FKS2_FKP2_MKS2_MKP2"          # the part is 7.5 mm tall
SO14, SO16, SO8 = "Package_SO:SOIC-14_3.9x8.7mm_P1.27mm", "Package_SO:SOIC-16_3.9x9.9mm_P1.27mm", "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm"
SOT23 = "Package_TO_SOT_SMD:SOT-23"

# value: (LCSC, MPN, left over)
RES = {
    2.2: ("C2780098", "NQ03WAF220KT5E", 1), 10: ("C2906983", "FRC0603F10R0TS", 0), 22: ("C2907129", "FRC0603J220 TS", 1),
    47: ("C2907043", "FRC0603F47R0TS", 0), 100: ("C22775", "0603WAF1000T5E", 0), 220: ("C22962", "0603WAF2200T5E", 0),
    470: ("C23179", "0603WAF4700T5E", 1), 680: ("C88607", "RS-03K6800FT", 1), 1e3: ("C21190", "0603WAF1001T5E", 0),
    1.5e3: ("C22843", "0603WAF1501T5E", 1), 2.2e3: ("C4190", "0603WAF2201T5E", 1), 4.7e3: ("C23162", "0603WAF4701T5E", 1),
    5.1e3: ("C23186", "0603WAF5101T5E", 1), 10e3: ("C98220", "RC0603FR-0710KL", 1), 15e3: ("C2906995", "FRC0603F1502TS", 1),
    22e3: ("C2907015", "FRC0603F2202TS", 1), 33e3: ("C4216", "0603WAF3302T5E", 1), 47e3: ("C25819", "0603WAF4702T5E", 1),
    82e3: ("C310289", "RS-03K8202FT", 1), 100e3: ("C25803", "0603WAF1003T5E", 1), 200e3: ("C2907009", "FRC0603F2003TS", 1),
    470e3: ("C2907040", "FRC0603F4703TS", 0), 1e6: ("C22935", "0603WAF1004T5E", 1), 6.8e6: ("C23213", "0603WAF6804T5E", 0)}
# values made from resistors in series
SERIES = {57e3: (47e3, 10e3), 147e3: (100e3, 47e3), 2e6: (1e6, 1e6), 25e3: (15e3, 10e3), 20e3: (10e3, 10e3), 7.3e3: (5.1e3, 2.2e3), 1150.0: (680, 470),
          38.1e3: (33e3, 5.1e3), 115e3: (100e3, 15e3), 23150.0: (22e3, 680, 470)}

# kind: (prefix, symbol, value, footprint, LCSC, MPN, left over, description)
KIND = {
    "22p": ("C", "Device:C", "22p C0G", C0603, "C1653", "CL10C220JB8NNNC", 1, ""),
    "100p": ("C", "Device:C", "100p C0G", C0603, "C14858", "CL10C101JB8NNNC", 0, ""),
    "330p": ("C", "Device:C", "330p C0G", C0603, "C190577", "0603CG331J500NT", 1, ""),
    "10n": ("C", "Device:C", "10n C0G", C0805, "C97905", "GRM2195C1H103JA01D", 0, ""),
    "18n": ("C", "Device:C", "18n C0G", C0805, "C162313", "GRM21B5C1H183JA01L", 0, ""),
    "33n": ("C", "Device:C", "33n C0G", C0805, "C342800", "CGA4J2C0G1H333JT0Y0N", 0, ""),
    "100n_C0G": ("C", "Device:C", "100n C0G", C1206, "C97946", "GRM31C5C1H104JA01L", 0, ""),
    "470n_film": ("C", "Device:C", "470n film", FILM, "C401241", "C241J474J2SA201", 0, ""),
    "100n": ("C", "Device:C", "100n", C0603, "C1591", "CL10B104KB8NNNC", 1, "X7R 50 V"),
    "1u": ("C", "Device:C", "1u", C0603, "C128624", "CC0603KRX5R9BB105", 1, "X5R 50 V"),
    "2u2": ("C", "Device:C", "2.2u", C0603, "C23630", "CL10A225KO8NNNC", 1, "X5R 16 V"),
    "10u": ("C", "Device:C", "10u 25V", C0805, "C15850", "CL21A106KAYNNNE", 1, "X5R 25 V"),
    "22u": ("C", "Device:C", "22u 25V", C0805, "C45783", "CL21A226MAQNNNE", 1, "X5R 25 V"),
    "47u": ("C", "Device:C_Polarized", "47u 25V", "Capacitor_SMD:CP_Elec_6.3x5.4", "C72521", "RVT1E470M0605", 0, ""),
    "100u": ("C", "Device:C_Polarized", "100u 25V", "Capacitor_SMD:CP_Elec_6.3x7.7", "C72477", "RVT1E101M0607", 0, ""),
    "PTC": ("RT", "Device:Thermistor_PTC", "1k 4110ppm", "Resistor_SMD:R_0805_2012Metric_Pad1.20x1.40mm_HandSolder",
            "C142559", "TFPT0805L1001FV", 0, "Temperature compensation, sits against the oscillator's transistor pair"),
    "TRIM10k": ("RV", "Device:R_Potentiometer_Trim", "10k", "Potentiometer_SMD:Potentiometer_Bourns_TC33X_Vertical",
                "C719176", "TC33X-2-103E", 0, ""),
    "TRIM100k": ("RV", "Device:R_Potentiometer_Trim", "100k", "Potentiometer_SMD:Potentiometer_Bourns_TC33X_Vertical",
                 "C719186", "TC33X-2-104E", 0, ""),
    "POT10k": ("RV", "Device:R_Potentiometer_MountingPin", "10k", "Potentiometer_THT:Potentiometer_Alps_RK09K_Single_Vertical",
               "C209770", "RK09K1130A6S", 0, ""),
    "POT50k": ("RV", "Device:R_Potentiometer_MountingPin", "50k", "Potentiometer_THT:Potentiometer_Alps_RK09K_Single_Vertical",
               "C470291", "RK09K1130ACL", 0, ""),
    "POT2x50k": ("RV", "Device:R_Potentiometer_Dual_Separate", "2x50k", "parasynth:Potentiometer_Alps_RK09K12C_Double_Vertical",
                 "C470419", "RK09K12C0A2S", 0, "Pins 1 and 4 are one terminal inside the part"),
    "NPN": ("Q", "Transistor_BJT:BC847", "BC847B", SOT23, "C57668", "BC847B,215", 0, ""),
    "PNP": ("Q", "Transistor_BJT:BC857", "BC857B", SOT23, "C59205", "BC857B,215", 0, ""),
    "PAIR": ("Q", "Transistor_BJT:BC847BS", "BCM847BS", "Package_TO_SOT_SMD:SOT-363_SC-70-6", "C396099", "BCM847BS,115", 0, "Matched NPN pair"),
    "4148": ("D", "Device:D", "1N4148WS", "Diode_SMD:D_SOD-323_HandSoldering", "C2128", "1N4148WS", 0, ""),
    "SCHOTTKY": ("D", "Device:D_Schottky", "B5819W", "Diode_SMD:D_SOD-123", "C8598", "B5819W", 1, ""),
    "TVS5V": ("D", "Device:D_Zener", "SMF5.0A", "Diode_SMD:D_SOD-123F", "C151296", "SMF5.0A", 1, "5 V TVS, one direction"),
    "ESD": ("D", "Device:D_TVS", "PESD5V0S1BA", "Diode_SMD:D_SOD-323_HandSoldering", "C19224", "PESD5V0S1BA,115", 1, ""),
    "LED": ("D", "Device:LED", "blue", "LED_SMD:LED_0603_1608Metric_Pad1.05x0.95mm_HandSolder", "C965807", "XL-1608UBC-04", 1, ""),
    "BEAD": ("FB", "Device:FerriteBead", "600R", "Inductor_SMD:L_0603_1608Metric_Pad1.05x0.95mm_HandSolder", "C85833", "BLM18KG601SN1D", 1, ""),
    "22uH": ("L", "Device:L", "22uH", "Inductor_SMD:L_Changjiang_FNR4020S", "C167838", "FNR4020S220MT", 0, ""),
    "FUSE": ("F", "Device:Polyfuse", "750mA", "Fuse:Fuse_1206_3216Metric_Pad1.42x1.75mm_HandSolder", "C545214", "SMD1206P075TFT", 0, "Resettable"),
    "TLV2374": ("U", "Amplifier_Operational:TL074", "TLV2374IDR", SO14, "C29793", "TLV2374IDR", 0, "Quad op-amp, inputs and outputs reach both rails"),
    "TL074": ("U", "Amplifier_Operational:TL074", "TL074CDR", SO14, "C12594", "TL074CDR", 0, ""),
    "NJM4556": ("U", "Amplifier_Operational:NJM4556A", "NJM4556AM", SO8, "C3018893", "NJM4556AM-TE1", 0, ""),
    "LM393": ("U", "Comparator:LM393", "LM393DR", SO8, "C67470", "LM393DR", 0, ""),
    "LM13700": ("U", "Amplifier_Operational:LM13700", "LM13700MX", SO16, "C174050", "LM13700MX/NOPB", 0, ""),
    "CD4053": ("U", "Analog_Switch:CD4053B", "CD4053BM96", SO16, "C6742", "CD4053BM96", 0, ""),
    "MCP4822": ("U", "Analog_DAC:MCP4822", "MCP4822-E/SN", SO8, "C16040", "MCP4822-E/SN", 0, ""),
    "AHCT125": ("U", "74xx:74AHCT125", "SN74AHCT125DR", SO14, "C155176", "SN74AHCT125DR", 0, "3.3 V to 5 V, inputs tolerate voltage while unpowered"),
    "STM32": ("U", "MCU_ST_STM32F0:STM32F072CBTx", "STM32F072CBT6", "Package_QFP:LQFP-48_7x7mm_P0.5mm", "C81720", "STM32F072CBT6", 0, ""),
    "MT3608": ("U", "Regulator_Switching:MT3608", "MT3608", "Package_TO_SOT_SMD:SOT-23-6_Handsoldering", "C84817", "MT3608", 0, ""),
    "78M12": ("U", "Regulator_Linear:L7812", "L78M12CDT", "Package_TO_SOT_SMD:TO-252-2", "C16424", "L78M12CDT-TR", 0, ""),
    "78L05": ("U", "Regulator_Linear:L78L05_SOT89", "L78L05ABU", "Package_TO_SOT_SMD:SOT-89-3_Handsoldering", "C42738", "L78L05ABUTR", 0, ""),
    "TPS7A2033": ("U", "Regulator_Linear:TPS7A20xxxDBV", "TPS7A2033PDBV", "Package_TO_SOT_SMD:SOT-23-5_HandSoldering", "C2862740", "TPS7A2033PDBVR", 1, ""),
    "HCT595": ("U", "74xx:74HCT595", "74HCT595D", SO16, "C282339", "74HCT595D,118", 0, ""),
    "HC165": ("U", "74xx:74HC165", "74HC165D", SO16, "C5613", "74HC165D,653", 0, ""),
    "H11L1": ("U", "Isolator:H11L1", "H11L1S(TA)", "Package_DIP:SMDIP-6_W9.53mm", "C78589", "H11L1S(TA)", 0, ""),
    "USBLC6": ("U", "Power_Protection:USBLC6-2SC6", "USBLC6-2SC6", "Package_TO_SOT_SMD:SOT-23-6_Handsoldering", "C7519", "USBLC6-2SC6", 1, ""),
    "USBC": ("J", "Connector:USB_C_Receptacle_USB2.0_16P", "USB-C", "Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12", "C165948", "TYPE-C-31-M-12", 0, ""),
    "JACK": ("J", "Connector_Audio:AudioJack3", "", "Connector_Audio:Jack_3.5mm_CUI_SJ1-3533NG_Horizontal", "C4992459", "SJ1-3533NG", 0, ""),
    "HEADER40": ("J", "Connector_Generic:Conn_02x20_Odd_Even", "", "Connector_PinHeader_2.54mm:PinHeader_2x20_P2.54mm_Vertical", "C5224014", "PZ2.54-2*20", 0, ""),
    "SOCKET40": ("J", "Connector_Generic:Conn_02x20_Odd_Even", "", "Connector_PinSocket_2.54mm:PinSocket_2x20_P2.54mm_Vertical", "C2977589", "2.54-2*20", 0, "Solders to the underside"),
    "PINS2": ("J", "Connector_Generic:Conn_01x02", "", "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical", None, "", 0, "Cut from spare pin header"),
    "PINS5": ("J", "Connector_Generic:Conn_01x05", "", "Connector_PinHeader_2.54mm:PinHeader_1x05_P2.54mm_Vertical", None, "", 0, "Cut from spare pin header"),
    "OLED": ("J", "Connector_Generic:Conn_01x04", "OLED 0.91in", "Connector_PinHeader_2.54mm:PinHeader_1x04_P2.54mm_Vertical", "C5248081", "HS91L02W2C01", 0, "38 x 12 mm module, I2C 0x3C"),
    "ENCODER": ("SW", "Device:RotaryEncoder_Switch_MP", "EC11E", "Rotary_Encoder:RotaryEncoder_Alps_EC11E-Switch_Vertical_H20mm", "C255515", "EC11E18244A5", 0, ""),
    "BUTTON": ("SW", "Switch:SW_Push", "", "Button_Switch_SMD:SW_SPST_PTS645Sx43SMTR92", "C7470159", "ZX-QC66-8.5TP", 0, ""),
    "TINYBTN": ("SW", "Switch:SW_Push", "", "Button_Switch_SMD:SW_Push_1P1T_XKB_TS-1187A", "C318884", "TS-1187A-B-A-B", 0, ""),
    "SLIDER": ("SW", "Switch:SW_SPDT", "", "parasynth:SW_Slide_SPDT_SS12D07", "C2939726", "SS12D07VG4 087", 0, ""),
    "TP": ("TP", "Connector:TestPoint", "", "TestPoint:TestPoint_Pad_D1.5mm", None, "", 0, ""),
    "HOLE": ("H", "Mechanical:MountingHole", "M3", "MountingHole:MountingHole_3.2mm_M3", None, "", 0, ""),
}
QUAD = {1: ("3", "2", "1"), 2: ("5", "6", "7"), 3: ("10", "9", "8"), 4: ("12", "13", "14")}      # unit: +, -, out
DUAL = {1: ("3", "2", "1"), 2: ("5", "6", "7")}


def eng(x):
    for m, s in ((1e6, "M"), (1e3, "k"), (1, "R")):
        if x >= m:
            return f"{x/m:.4g}{s}"


class Board:
    def __init__(self, name, title, first_ref):
        self.name, self.title, self.first = name, title, first_ref
        self.parts, self.blocks, self.count, self.mid = [], [], {}, 0

    def block(self, title, *notes):
        self.blocks.append((title, notes))

    def add(self, kind, nets, value=None, desc=None, **over):
        """nets: {pin: net} or, for simple parts, a list of nets for pins 1, 2, ..."""
        pre, lib, val, fp, lcsc, mpn, own, d = KIND[kind]
        n = self.count[pre] = self.count.get(pre, self.first-1)+1
        if not isinstance(nets, dict):
            nets = {str(i+1): x for i, x in enumerate(nets)}
        p = dict(ref=f"{pre}{n}", kind=kind, lib=lib, value=value or val, fp=fp, lcsc=lcsc, mpn=mpn, own=own,
                 desc=desc if desc is not None else d, nets=nets, units={1: self.blocks[-1][0]}, ohms=None, name=None)
        p.update(over)
        self.parts.append(p)
        return p

    def R(self, value, a, b, desc=""):
        """value: ohms, or a name in values.V. Splits into a series chain where no single part has the value."""
        name = value if isinstance(value, str) else None
        ohms = float(V[name] if name else value)
        chain = SERIES.get(ohms, (ohms,))
        assert abs(sum(chain)-ohms) < 1e-6*ohms
        for i, r in enumerate(chain):
            if i < len(chain)-1:
                self.mid += 1
                nxt = f"M{self.mid + (100 if self.first > 1 else 0)}"
            else:
                nxt = b
            lcsc, mpn, own = RES[r]
            self.parts.append(dict(self._r(), nets={"1": a, "2": nxt}, value=eng(r), ohms=r, lcsc=lcsc, mpn=mpn, own=own, desc=desc, name=name))
            a = nxt

    def _r(self):
        n = self.count["R"] = self.count.get("R", self.first-1)+1
        return dict(ref=f"R{n}", kind="R", lib="Device:R", fp=R_FP, units={1: self.blocks[-1][0]})

    def C(self, kind, a, b="GND", name=None, desc=None):
        """For electrolytics a is the positive end."""
        return self.add(kind, [a, b], name=name, desc=desc)

    def film(self, n, a, b="GND", name=None):
        """n 470 nF film capacitors in parallel."""
        for _ in range(n):
            self.C("470n_film", a, b, name=name)

    def opamps(self, kind, supply, title):
        """Op-amp package. Its power pins are drawn in the current block, its amplifiers where amp() is called."""
        vp, vn = ("8", "4") if kind in ("NJM4556", "LM393") else ("4", "11")
        p = self.add(kind, {vp: supply, vn: "GND"}, desc=title)
        p["units"] = {3 if vp == "8" else 5: self.blocks[-1][0]}
        self.C("100n", supply)
        return p

    def amp(self, ic, unit, plus, minus, out):
        pins = (DUAL if ic["kind"] in ("NJM4556", "LM393") else QUAD)[unit]
        assert unit not in ic["units"], (ic["ref"], unit)
        ic["nets"].update(zip(pins, (plus, minus, out)))
        ic["units"][unit] = self.blocks[-1][0]

    def pair(self, left, right):
        """Matched NPN pair; each side is (collector, base, emitter)."""
        p = self.add("PAIR", {"6": left[0], "2": left[1], "1": left[2], "3": right[0], "5": right[1], "4": right[2]})
        p["units"] = {1: self.blocks[-1][0], 2: self.blocks[-1][0]}
        return p

    def Q(self, kind, c, b, e):
        return self.add(kind, {"3": c, "1": b, "2": e})

    def D(self, a, k, kind="4148"):
        return self.add(kind, {"2": a, "1": k})

    def tp(self, *nets):
        for n in nets:
            self.add("TP", [n], value=n)

    def netmap(self):
        m = {}
        for p in self.parts:
            for pin, net in p["nets"].items():
                if net:
                    m.setdefault(net, []).append((p["ref"], pin))
        return m
