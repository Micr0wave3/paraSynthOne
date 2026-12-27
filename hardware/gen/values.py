"""Circuit values, in ohms, farads and volts. The simulations and the netlist both read this file."""

V = dict(
    # references
    VA=12.0, VREF6=6.0, VREF5=5.333,
    # slide: DAC -> R_SL_MIN + SLIDE pot -> C_SL, shorted by a CD4053 path when the step has no slide
    R_SL_MIN=15e3, P_SLIDE=100e3, C_SL=1.47e-6, R_SL_SHORT=47.0,
    # oscillator: exponential converter
    R_CV=57e3, R_TC=1e3, TC_TC=4110e-6, R_TS=220.0, VO_BIAS=2.5, R_IREF=6.8e6, R_EXPE=100e3,
    # oscillator: saw core, ramps down from VREF6 and is reset by a PNP
    C_OSC=1650e-12, R_HI=10e3, R_HF=33e3, R_CPU=2.2e3, R_RB=4.7e3, R_RBE=10e3, R_RE=22.0,
    R_THA=22e3, R_THB=33e3,
    # square shaper
    R_SQB=10e3, R_SQE=22e3, C_SQ=1e-6, R_SQC=47e3,

    # filter: diode ladder. C_L1 sits at the input pair and is about half the others
    C_L1=18e-9, C_L=33e-9, VB_LAD=2.5, R_BASE=10e3, R_IN_SAW=200e3, R_IN_SQ=300e3, C_IN=100e-9,
    # ladder output amplifier: gain 1 + 2*R_IA/R_IG
    R_IA=33e3, R_IG=2.2e3, R_ID=10e3,
    # resonance: pot, buffer, then C_FB, R_FB + trimmer into R_BASE
    P_RESO=100e3, C_FB=1e-6, R_FB=4.7e3, T_FB=10e3, T_FB_SET=0.15,
    # cutoff current: reference, exponential converter, limiting emitter resistor
    R_FREF=2e6, R_FCV=57e3, R_FTC=1e3, R_FE=220.0,
    # cutoff summing amplifier: sources through R_SUM (FM through R_SUMFM), gain 1 + R_SF/R_SG
    R_SUM=100e3, R_SUMFM=200e3, R_SF=33e3, R_SG=15e3, P_CUT=10e3, P_ENVMOD=10e3, V_EMBASE=0.95,
)
