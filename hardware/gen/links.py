"""The three 2x20 connectors between the boards. Pin n on the main board meets pin n on the control board."""


def checker(signals):
    """Signals and grounds alternate in both directions, so every signal is surrounded by ground pins."""
    assert len(signals) == 20, len(signals)
    pins = []
    for row, s in enumerate(signals):
        pins += [s, "GND"] if row % 2 == 0 else ["GND", s]
    return pins


PINS = {
    # power and logic. USB is a facing pair with ground on both sides
    "digital": ["GND", "GND", "USB_DP", "USB_DM", "GND", "GND", "+5V", "+5V", "+5V", "+5V", "GND", "GND",
                "+3V3", "+3V3", "GND", "GND", "SR_CLK", "GND", "SR_MOSI", "GND", "SR_MISO", "GND", "LED_LATCH", "GND",
                "BTN_LOAD", "LED_OFF", "GND", "GND", "SCL", "SDA", "GND", "GND", "ENC_A", "ENC_B", "MIDI_TX", "GND",
                "MIDI_RX", "GND", "GATE_IN_N", "GATE_OUT"],
    # control voltages
    "analog1": checker(["SLA_D", "SLA_P", "SLB_D", "SLB_P", "FM_HI", "FM_W", "R5", "CUT_W", "ENV", "VBEM", "EM_W",
                        "ENV_DT", "DEC_W", "ADEC_W", "ACC_HI", "ACC_W", "RB_HI", "RB_W", "TUNE_W", "WAVE_SEL"]),
    # audio, and the CV jacks
    "analog2": checker(["RES_HI", "RES_W", "R6", "DRV_O", "DRV_FB", "VOL_HI", "VOL_W", "R6", "GND", "LINE_TIP", "LINE_SENSE",
                        "GND", "HP_L", "HP_L", "HP_R", "HP_R", "GND", "CV_OUT", "CV_IN", "GND"]),
}
