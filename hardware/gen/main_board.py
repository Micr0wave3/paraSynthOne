"""Main board: power, controller, DAC and every sound circuit."""
from links import PINS
from parts import Board

b = BOARD = Board("parasynth_main", "paraSynth One: main board", 1)
R, C, D, Q, tp = b.R, b.C, b.D, b.Q, b.tp

# ------------------------------------------------------------------ connectors
b.block("TO THE CONTROL BOARD", "Pin numbers match on both boards. Signals and grounds alternate on the analog connectors.")
for name in ("digital", "analog1", "analog2"):
    b.add("HEADER40", PINS[name], value=name)

# ------------------------------------------------------------------ power
b.block("5 V INPUT", "J4: bench supply input for testing this board alone. Never use it together with USB.")
b.add("PINS2", ["+5V", "GND"], value="5 V BENCH")
C("22u", "+5V"); C("100n", "+5V")
b.add("BEAD", ["+5V", "+5V_BST"])
tp("+5V", "GND")

b.block("BOOST TO 14.5 V", "R/C on EN delays the boost about 0.1 s after 5 V arrives.")
b.add("MT3608", {"5": "+5V_BST", "4": "BST_EN", "2": "GND", "1": "BST_SW", "3": "BST_FB", "6": None})
C("22u", "+5V_BST"); C("100n", "+5V_BST")
R(100e3, "+5V_BST", "BST_EN"); C("1u", "BST_EN")
b.add("22uH", ["+5V_BST", "BST_SW"], name="L_BOOST")
D("BST_SW", "+14V5", "SCHOTTKY")
R("R_FBT", "+14V5", "BST_FB"); R("R_FBB", "BST_FB", "GND")
C("22u", "+14V5"); C("22u", "+14V5"); C("100n", "+14V5")
tp("+14V5")

b.block("CLEAN 12 V", "LC filter, then a linear regulator.")
b.add("22uH", ["+14V5", "+14V5F"], name="L_FILT")
C("100u", "+14V5F", name="C_FILT"); C("10u", "+14V5F")
b.add("78M12", {"1": "+14V5F", "2": "GND", "3": "+12V"})
C("10u", "+12V"); C("100n", "+12V")
tp("+12V")

b.block("5 V FOR THE DAC, 3.3 V FOR LOGIC")
b.add("78L05", {"3": "+12V", "2": "GND", "1": "+5VA"})
C("1u", "+12V"); C("10u", "+5VA"); C("100n", "+5VA")
b.add("TPS7A2033", {"1": "+5V", "2": "GND", "3": "+5V", "4": None, "5": "+3V3"})
C("2u2", "+5V"); C("10u", "+3V3"); C("100n", "+3V3")
tp("+5VA", "+3V3")

b.block("SECTION SUPPLIES", "Fit each 2.2R link only when its section is built. 22 mV across it means 10 mA.")
RAILS = {s: "+12V_"+s for s in ("REF", "OSC", "FLT", "ENV", "AMP", "OUT")}
REF, OSC, FLT, ENV, AMP, OUT = RAILS.values()
for rail in RAILS.values():
    R(2.2, "+12V", rail, desc="Section link"); C("47u", rail)

# ------------------------------------------------------------------ references
b.block("REFERENCES", "R6: audio midpoint. R6O: oscillator. R6E: envelopes. Separate buffers keep their currents apart.")
uref = b.opamps("TLV2374", REF, "References")
R(10e3, REF, "R6_RAW"); R(10e3, "R6_RAW", "GND"); C("47u", "R6_RAW")
R(25e3, REF, "R5_RAW"); R(20e3, "R5_RAW", "GND"); C("10u", "R5_RAW")
R(38.1e3, REF, "VB_RAW"); R(10e3, "VB_RAW", "GND"); C("10u", "VB_RAW")
R(115e3, REF, "VBE_RAW"); R(10e3, "VBE_RAW", "GND"); C("10u", "VBE_RAW")
b.amp(uref, 1, "R6_RAW", "R6O_D", "R6O_D"); R(10, "R6O_D", "R6O"); C("10u", "R6O"); C("100n", "R6O")
b.amp(uref, 2, "R5_RAW", "R5", "R5")
b.amp(uref, 3, "VB_RAW", "VBIAS", "VBIAS")
b.amp(uref, 4, "VBE_RAW", "VBEM", "VBEM")
tp("R6O", "R5", "VBIAS", "VBEM")

# ------------------------------------------------------------------ controller
b.block("CONTROLLER", "USB loads the firmware: hold BOOT, tap RESET. No audio passes through here.")
b.add("STM32", {
    "1": "+3V3", "9": "+3V3A", "24": "+3V3", "36": "+3V3", "48": "+3V3", "8": "GND", "23": "GND", "35": "GND", "47": "GND",
    "2": None, "3": None, "4": None, "5": None, "6": None, "7": "NRST", "44": "BOOT0",
    "10": "PITCH_SNS", "11": "TUNE_W", "12": "CV_IN", "13": "V12_SENSE", "14": "DAC_CS", "15": "DAC_SCK", "16": None, "17": "DAC_SDI",
    "18": "GATE_3V", "19": "LED_OFF", "20": "ACC", "21": "BTN_LOAD", "22": "SLIDE",
    "25": "LED_LATCH", "26": "SR_CLK", "27": "SR_MISO", "28": "SR_MOSI",
    "29": "UNMUTE", "30": "MIDI_TX", "31": "MIDI_RX", "32": "USB_DM", "33": "USB_DP", "34": "SWDIO", "37": "SWCLK",
    "38": "VCO_SENSE", "39": "GATE_IN_N", "40": "ENC_A", "41": "ENC_B", "42": "SCL", "43": "SDA", "45": "TRIG", "46": "REL"})
for _ in range(4):
    C("100n", "+3V3")
C("2u2", "+3V3")
b.add("BEAD", ["+3V3", "+3V3A"]); C("1u", "+3V3A"); C("100n", "+3V3A")
C("100n", "NRST"); b.add("TINYBTN", ["NRST", "GND"], value="RESET")
R(10e3, "BOOT0", "GND"); b.add("TINYBTN", ["+3V3", "BOOT0"], value="BOOT")
b.add("PINS5", ["+3V3", "SWDIO", "SWCLK", "GND", "NRST"], value="DEBUG")
R(4.7e3, "+3V3", "SCL"); R(4.7e3, "+3V3", "SDA")
R(100e3, "+12V", "V12_SENSE"); R(22e3, "V12_SENSE", "GND"); C("100n", "V12_SENSE")

b.block("PITCH DAC", "Channel A plays the oscillator, channel B feeds CV OUT. The DAC needs 5 V logic levels.")
b.add("AHCT125", {"1": "GND", "2": "DAC_SCK", "3": "DAC5_SCK", "4": "GND", "5": "DAC_SDI", "6": "DAC5_SDI", "10": "GND", "9": "DAC_CS",
                  "8": "DAC5_CS", "13": "GND", "12": "GATE_3V", "11": "GATE_OUT", "14": "+5VA", "7": "GND"})
b.parts[-1]["units"] = {u: "PITCH DAC" for u in (1, 2, 3, 4, 5)}
R(10e3, "+3V3", "DAC_CS"); R(100e3, "GATE_3V", "GND"); C("100n", "+5VA")
b.add("MCP4822", {"1": "+5VA", "2": "DAC5_CS", "3": "DAC5_SCK", "4": "DAC5_SDI", "5": "GND", "6": "DAC_B", "7": "GND", "8": "DAC_A"})
C("100n", "+5VA"); C("10u", "+5VA")
tp("DAC_A", "DAC_B")

b.block("LOGIC TO THE 12 V SWITCHES", "Each stage inverts. With the controller off or resetting: no slide, no accent, muted.")
for sig in ("SLIDE", "ACC", "UNMUTE"):
    out = {"SLIDE": "SHORT_12", "ACC": "NORM_12", "UNMUTE": "MUTE_12"}[sig]
    R(10e3, sig, sig+"_B"); R(100e3, sig, "GND"); Q("NPN", out, sig+"_B", "GND")
    R(22e3, OSC if sig == "SLIDE" else ENV, out)

# ------------------------------------------------------------------ slide
b.block("SLIDE", "An analog glide for the oscillator. The switch shorts it on steps without slide.",
        "The CD4053's third section picks saw (high) or square (low) for the filter.")
uosc = b.opamps("TLV2374", OSC, "Slide and oscillator")
usum = b.opamps("TLV2374", FLT, "Cutoff control and CV OUT")
b.amp(uosc, 1, "DAC_A", "SLA_D", "SLA_D")
R("R_SL_MIN", "SLA_P", "SLA_C"); R("R_SL_SHORT", "SLA_D", "SLA_S")
b.film(6, "SLA_C", name="C_SL")
b.amp(uosc, 2, "SLA_C", "PITCH", "PITCH")
b.add("CD4053", {"16": OSC, "6": "GND", "7": "GND", "8": "GND", "11": "SHORT_12", "10": "SHORT_12", "9": "WAVE_SEL",
                 "14": "SLA_C", "13": "SLA_S", "12": None, "15": "GND", "1": "GND", "2": "GND",
                 "4": "OSC_SEL", "3": "SAW", "5": "SQ"})
C("100n", OSC)
R(100e3, OSC, "WAVE_SEL"); C("100n", "WAVE_SEL")
tp("PITCH")

b.block("CV OUT", "The controller reads the gliding pitch (PITCH_SNS) and DAC B follows it, so CV OUT slides too.")
R(4.7e3, "PITCH", "PITCH_SNS"); R(15e3, "PITCH_SNS", "GND"); C("100n", "PITCH_SNS")
R(10e3, "DAC_B", "CVB_F"); C("100n", "CVB_F")
b.amp(usum, 2, "CVB_F", "CVO_FB", "CVO_D"); b.amp(usum, 1, "R6", "SPARE2", "SPARE2")
R(470, "CVO_D", "CV_OUT"); R(10e3, "CV_OUT", "CVO_FB"); C("100p", "CVO_D", "CVO_FB")

# ------------------------------------------------------------------ oscillator
b.block("OSCILLATOR", "Exponential converter, then a ramp that falls from 5 V and is reset by the comparator.",
        "Place the PTC against the matched pair. Keep the VCO_CAP node short and clean.")
R("R_CV", "PITCH", "VCO_B")
b.add("PTC", ["VCO_B", "VCO_TS"], name="R_TC"); R("R_TS", "VCO_TS", "VBIAS")
R("R_IREF", REF, "VCO_REF")
b.pair(("VCO_REF", "VBIAS", "VCO_E"), ("VCO_CAP", "VCO_B", "VCO_E"))
b.amp(uosc, 3, "R5", "VCO_REF", "VCO_DRV"); C("100p", "VCO_DRV", "VCO_REF"); R("R_EXPE", "VCO_DRV", "VCO_E")
for _ in range(5):
    C("330p", "VCO_CAP", name="C_OSC")
b.amp(uosc, 4, "VCO_CAP", "SAW", "SAW")
ucmp = b.opamps("LM393", OSC, "Oscillator reset and tuning sense")
R("R_HI", "SAW", "CMP_P"); R("R_HF", "CMP_O", "CMP_P")
R("R_THA", "R6O", "CMP_TH"); R("R_THB", "CMP_TH", "GND")
b.amp(ucmp, 1, "CMP_P", "CMP_TH", "CMP_O"); R("R_CPU", "R6O", "CMP_O")
R("R_RB", "CMP_O", "RST_B"); R("R_RBE", "RST_B", "R6O"); R("R_RE", "R6O", "RST_E"); Q("PNP", "VCO_CAP", "RST_B", "RST_E")
tp("SAW")

b.block("SQUARE SHAPER, TUNING SENSE", "VCO_SENSE gives the controller one clean falling edge per cycle for automatic tuning.")
R("R_SQB", "SAW", "SQ_B"); R("R_SQE", "R6O", "SQ_E"); C("1u", "SQ_E", name="C_SQ"); Q("PNP", "SQ_C", "SQ_B", "SQ_E")
R("R_SQC1", "SQ_C", "SQ"); R("R_SQC2", "SQ", "GND")
R(22e3, "R6O", "SNS_TH"); R(33e3, "SNS_TH", "GND"); R(1e6, "VCO_SENSE", "SNS_TH")
b.amp(ucmp, 2, "SNS_TH", "SAW", "VCO_SENSE"); R(10e3, "+3V3", "VCO_SENSE")
tp("SQ", "VCO_SENSE")

# ------------------------------------------------------------------ filter
b.block("CUTOFF CONTROL", "Adds the CUTOFF, ENV MOD, accent and FM signals, then converts to the ladder's current.")
C("100n_C0G", "SAW", "FM_HI", name="C_FM")
R("R_SUM", "CUT_W", "SUM"); R("R_SUM", "EM_W", "SUM"); R("R_SUM", "ACC_SWEEP", "SUM"); R("R_SUMFM", "FM_W", "SUM")
b.amp(usum, 3, "SUM", "SUM_G", "VCTL"); R("R_SF", "VCTL", "SUM_G"); R("R_SG", "SUM_G", "GND")
R("R_FREF", "R6O", "CUT_BR"); b.amp(usum, 4, "CUT_BR", "CUT_BB", "CUT_BB")
b.pair(("CUT_BR", "CUT_BR", "GND"), ("LAD_TAIL", "CUT_FB", "CUT_E"))
R("R_FCV", "VCTL", "CUT_FB"); R("R_FTC", "CUT_FB", "CUT_BB"); R("R_FE", "CUT_E", "GND")
tp("VCTL")

b.block("DIODE LADDER", "Matched pairs. The capacitor at the input pair is about half the others, as on the original.")
R("R_IN", "OSC_SEL", "LAD_IN"); C("100n_C0G", "LAD_IN", "LAD_BL", name="C_IN")
R("R_BASE", "LAD_BL", "VBIAS"); R("R_BASE", "LAD_BR", "VBIAS")
b.pair(("L1L", "LAD_BL", "LAD_TAIL"), ("L1R", "LAD_BR", "LAD_TAIL"))
for i in (1, 2, 3):
    b.pair((f"L{i+1}L", f"L{i+1}L", f"L{i}L"), (f"L{i+1}R", f"L{i+1}R", f"L{i}R"))
b.pair((FLT, "R6", "L4L"), (FLT, "R6", "L4R"))
C("18n", "L1L", "L1R", name="C_L1")
for i in (2, 3, 4):
    C("33n", f"L{i}L", f"L{i}R", name="C_L")

b.block("LADDER OUTPUT AMPLIFIER")
uflt = b.opamps("TL074", FLT, "Filter")
uamp = b.opamps("TL074", AMP, "Resonance, VCA, drive")
b.amp(uflt, 1, "L4R", "IA1", "IAO1"); b.amp(uflt, 2, "L4L", "IA2", "IAO2")
R("R_IA", "IAO1", "IA1"); R("R_IA", "IAO2", "IA2"); R("R_IG", "IA1", "IA2")
R("R_ID", "IAO2", "DIF_M"); R("R_ID", "DIF_M", "VCF"); R("R_ID", "IAO1", "DIF_P"); R("R_ID", "DIF_P", "R6")
b.amp(uflt, 3, "DIF_P", "DIF_M", "VCF")
tp("VCF")

b.block("RESONANCE", "Part of the inverted input is mixed in, so resonance costs less volume.",
        "RV1 sets where self-oscillation starts.")
C("100n_C0G", "OSC_SEL", "INV_C", name="C_INV"); R("R_INV", "INV_C", "INV_M"); R("R_INVF", "INV_M", "INV_O")
b.amp(uflt, 4, "R6", "INV_M", "INV_O")
R("R_MF", "VCF", "RES_X"); R("R_MI", "INV_O", "RES_X"); b.film(1, "RES_X", "RES_HI", name="C_RES")
C("100n_C0G", "RES_W", "RES_P", name="C_RESW"); R("R_RESB", "RES_P", "R6")
b.amp(uamp, 1, "RES_P", "FBK_G", "FBK"); R("R_FBA", "FBK", "FBK_G"); R("R_FBG", "FBK_G", "R6")
b.film(2, "FBK", "FBK_C", name="C_FB"); R("R_FB", "FBK_C", "FBK_T")
b.add("TRIM10k", ["FBK_T", "LAD_BR", "LAD_BR"], value="10k RESO LIMIT", name="T_FB")
tp("FBK")

# ------------------------------------------------------------------ envelopes
b.block("ENVELOPE TRIGGER", "A 3 ms pulse charges both envelopes. A high REL ends the note.")
uenv = b.opamps("TLV2374", ENV, "Envelopes")
b.amp(uenv, 1, "R6_RAW", "R6E_D", "R6E_D"); R(10, "R6E_D", "R6E"); C("100u", "R6E")
R(10e3, "TRIG", "TRIG_B"); R(100e3, "TRIG", "GND"); Q("NPN", "TRIG_C", "TRIG_B", "GND")
R(10e3, "R6E", "TRIG_C"); R(4.7e3, "TRIG_C", "CHG_B1"); R(4.7e3, "TRIG_C", "CHG_B2")
Q("PNP", "CHG_1", "CHG_B1", "R6E"); Q("PNP", "CHG_2", "CHG_B2", "R6E")
tp("R6E")

b.block("FILTER ENVELOPE", "Returning the decay resistor to a fraction of the envelope stretches the decay.")
R("R_CHG", "CHG_1", "ENV_C"); b.film(2, "ENV_C", name="C_ENV")
b.amp(uenv, 2, "ENV_C", "ENV", "ENV"); R("R_DECTOP", "ENV", "ENV_DT"); R("R_DEC", "ENV_C", "DEC_SEL")
tp("ENV")

b.block("AMP ENVELOPE")
R("R_CHG", "CHG_2", "VEG_C"); b.film(2, "VEG_C", name="C_VEG"); R("R_VEG", "VEG_C", "GND")
R(10e3, "REL", "REL_B"); R(100e3, "REL", "GND"); Q("NPN", "REL_C", "REL_B", "GND"); R("R_REL", "VEG_C", "REL_C")
b.amp(uenv, 3, "VEG_C", "VEG", "VEG")
tp("VEG")

b.block("ACCENT, DECAY SELECT, MUTE", "Accented notes use ACC DECAY and send the envelope to the ACCENT knob.",
        "The third switch section mutes the outputs during start-up and tuning.")
b.add("CD4053", {"16": ENV, "6": "GND", "7": "GND", "8": "GND", "11": "NORM_12", "10": "NORM_12", "9": "MUTE_12",
                 "14": "DEC_SEL", "12": "ADEC_W", "13": "DEC_W", "15": "ACC_HI", "2": "ENV", "1": "GND",
                 "4": "MUTE_O", "5": "DRV", "3": "R6"})
C("100n", ENV)
D("ACC_W", "ACC_D"); R("R_AC", "ACC_D", "RB_HI"); b.film(4, "RB_W", name="C_AC")
b.amp(uenv, 4, "RB_W", "ACC_SWEEP", "ACC_SWEEP")
tp("ACC_SWEEP")

# ------------------------------------------------------------------ VCA, drive, outputs
b.block("VCA", "RV2 removes the click that the envelope would otherwise leave in the audio.")
vca = b.add("LM13700", {"14": "VCA_P", "13": "VCA_N", "15": None, "16": "VCA_I", "12": "VCA_S", "11": AMP, "6": "GND",
                        "3": "R6", "4": "R6", "2": None, "1": "GND", "5": None, "7": "GND", "8": None, "10": "GND", "9": None})
vca["units"] = {u: "VCA" for u in (1, 2, 3, 4, 5)}
C("100n", AMP)
b.film(2, "VCF", "VCA_C", name="C_VCA"); R("R_VIN", "VCA_C", "VCA_P"); R("R_VSH", "VCA_P", "R6"); R("R_VSH", "VCA_N", "R6")
R("R_VTRIM", "VCA_N", "VCA_T"); b.add("TRIM100k", [AMP, "VCA_T", "GND"], value="100k VCA NULL", name="T_VTRIM")
R("R_VCV", "VEG", "VCA_I"); D("ACC_W", "VCA_A"); R("R_VACC", "VCA_A", "VCA_I")
b.amp(uamp, 2, "R6", "VCA_S", "VCA"); R("R_VOUT", "VCA", "VCA_S"); C("100p", "VCA", "VCA_S")
tp("VCA")

b.block("DRIVE", "Gain of 1 to 46, then two diodes each way.")
b.amp(uamp, 3, "VCA", "DRV_FB", "DRV_O"); C("22p", "DRV_O", "DRV_FB")
R("R_DRG", "DRV_FB", "DRV_G"); C("1u", "DRV_G", "R6", name="C_DRG"); C("1u", "DRV_G", "R6", name="C_DRG"); R("R_CLIP", "DRV_O", "DRV")
D("DRV", "CLP_1"); D("CLP_1", "R6"); D("R6", "CLP_2"); D("CLP_2", "DRV")
b.amp(uamp, 4, "R6_RAW", "R6", "R6")
tp("DRV", "R6")

b.block("VOLUME AND LINE OUT", "The line driver adds the far end's ground, sensed on the jack's ring, which cancels ground hum.")
uout = b.opamps("TL074", OUT, "Outputs")
b.amp(uout, 1, "MUTE_O", "VOL_D", "VOL_D"); b.film(2, "VOL_D", "VOL_HI", name="C_VOL")
b.amp(uout, 2, "VOL_W", "OUT_G", "OUT_V"); R("R_VBF", "OUT_V", "OUT_G"); R("R_VBG", "OUT_G", "R6")
R("R_LN", "OUT_V", "LIN_P"); R("R_LN", "LSN_C", "LIN_P"); C("100u", "LSN_C", "LINE_SENSE", name="C_LSENSE"); R(100e3, "LSN_C", "R6")
R("R_LSENSE", "LINE_SENSE", "GND")
b.amp(uout, 3, "LIN_P", "LIN_N", "LIN_O"); R("R_LN", "LIN_O", "LIN_N"); R("R_LN", "LIN_N", "R6")
R("R_LOUT", "LIN_O", "LIN_C"); C("100u", "LIN_C", "LINE_TIP", name="C_LOUT"); R(100e3, "LINE_TIP", "GND")
b.amp(uout, 4, "R6", "SPARE", "SPARE")
tp("OUT_V", "LIN_O")

b.block("HEADPHONES", "The same signal in both ears.")
uhp = b.opamps("NJM4556", OUT, "Headphones")
for i, ch in ((1, "L"), (2, "R")):
    b.amp(uhp, i, "OUT_V", f"HP{ch}_G", f"HP{ch}_O"); R("R_HPF", f"HP{ch}_O", f"HP{ch}_G"); R("R_HPG", f"HP{ch}_G", "R6")
    R("R_HPO", f"HP{ch}_O", f"HP{ch}_C"); C("100u", f"HP{ch}_C", f"HP_{ch}", name="C_HPO"); C("100u", f"HP{ch}_C", f"HP_{ch}", name="C_HPO")
    R(1e3, f"HP_{ch}", "GND")

b.block("MECHANICAL")
for _ in range(4):
    b.add("HOLE", {})
FLAGS = ["GND", "+5V", "+5V_BST", "+14V5F", *RAILS.values(), "+3V3A"]
