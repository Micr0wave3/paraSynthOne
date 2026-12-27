"""Power supply: ripple filter simulation and the current budget."""
from vcf import V, run

# mA. Datasheet typical supply currents, plus what the circuit makes each part deliver.
LOAD_12V = {"4 x TLV2374 (4 x 0.55 mA)": 8.8, "3 x TL074 (4 x 1.4 mA)": 16.8, "LM13700 and its control currents": 4.0,
            "NJM4556A idle": 9.0, "headphones, 1.3 V rms into 2 x 32 ohm, average from the supply": 37.0,
            "references, comparator, envelopes, bias": 6.0, "L78M12 own current": 6.0}
LOAD_3V3 = {"STM32F072 at 48 MHz with USB": 30.0, "MCP4822": 0.8, "OLED, half lit": 12.0, "button readers, encoder, pull-ups": 3.0}
LOAD_5V = {"28 blue LEDs at 1 mA, all lit": 28.0, "74HCT595 x 4, MIDI isolator": 6.0}
BOOST_EFF = 0.85


def usb_current():
    i12 = sum(LOAD_12V.values())
    return i12*V["V_BOOST"]/(5.0*BOOST_EFF) + sum(LOAD_3V3.values()) + sum(LOAD_5V.values())


def boost_ripple_current(vin=5.0):
    """Peak-to-peak and average inductor current, A."""
    d = 1-vin/(V["V_BOOST"]+0.4)
    return vin*d/(V["L_BOOST"]*V["F_BOOST"]), sum(LOAD_12V.values())*1e-3*V["V_BOOST"]/(vin*BOOST_EFF)


def filter_gain(f, load=130.0):
    """Ripple from the boost output to the regulator input. 50 mohm ESL/ESR parts, 100 uF electrolytic + 10 uF ceramic
    derated to 4 uF."""
    d = run(f"""Vr in 0 DC {V['V_BOOST']} AC 1
L1 in a {V['L_FILT']} IC=0
Rl a out 0.45
Ce out e1 {V['C_FILT']}
Re e1 0 0.4
Cc out c1 4u
Rc c1 c2 5m
Lc c2 0 1n
Rload out 0 {load}""", f"ac lin 1 {f} {f}")
    return abs(d["out"][0])
