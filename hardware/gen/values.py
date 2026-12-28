"""Circuit values, in ohms, farads and volts. The simulations and the netlist both read this file."""

V = dict(
    # references
    VA=12.0, VREF6=6.0, VREF5=5.333,
    # slide: DAC -> R_SL_MIN + SLIDE pot -> C_SL, shorted by a CD4053 path when the step has no slide
    R_SL_MIN=7.3e3, P_SLIDE=50e3, C_SL=2.82e-6, R_SL_SHORT=47.0,
    # oscillator: exponential converter
    R_CV=57e3, R_TC=1e3, TC_TC=4110e-6, R_TS=220.0, VO_BIAS=2.5, R_IREF=6.8e6, R_EXPE=100e3,
    # oscillator: saw core, ramps down from VREF6 and is reset by a PNP
    C_OSC=1650e-12, R_HI=10e3, R_HF=33e3, R_CPU=2.2e3, R_RB=4.7e3, R_RBE=10e3, R_RE=22.0,
    R_THA=22e3, R_THB=33e3,
    # square shaper
    R_SQB=10e3, R_SQE=22e3, C_SQ=1e-6, R_SQC1=15e3, R_SQC2=33e3,   # tapped so the square matches the saw's level

    # filter: diode ladder. C_L1 sits at the input pair and is about half the others
    C_L1=18e-9, C_L=33e-9, VB_LAD=2.5, R_BASE=10e3, R_IN=200e3, C_IN=100e-9,
    # ladder output amplifier: gain 1 + 2*R_IA/R_IG
    R_IA=33e3, R_IG=2.2e3, R_ID=10e3,
    # film capacitors are pairs of 470 nF, because every 1 uF part is too tall to fit between the boards
    # resonance: pot (AC-coupled, because both sections of the dual pot share a grounded end), buffer, then C_FB, R_FB + trimmer into R_BASE
    P_RESO=50e3, C_RES=470e-9, C_RESW=100e-9, R_RESB=1e6, C_FB=0.94e-6, R_FB=4.7e3, T_FB=10e3, T_FB_SET=0.09, R_FBA=4.7e3, R_FBG=10e3,
    # volume compensation: inverted input mixed into the feedback, so resonance costs less level
    C_INV=100e-9, R_INV=100e3, R_INVF=147e3, R_MF=10e3, R_MI=33e3,
    # cutoff current: reference, exponential converter, limiting emitter resistor
    R_FREF=2e6, R_FCV=57e3, R_FTC=1e3, R_FE=220.0,
    # cutoff summing amplifier: sources through R_SUM (FM through R_SUMFM), gain 1 + R_SF/R_SG
    R_SUM=100e3, R_SUMFM=200e3, R_SF=33e3, R_SG=15e3, P_CUT=10e3, P_ENVMOD=10e3, V_EMBASE=0.95,

    # filter envelope: charged to 6 V through R_CHG by a trigger pulse; decays through R_DEC into a node
    # held at a fraction of the envelope by the DECAY or ACC DECAY pot, which stretches the time constant
    T_TRIG=3e-3, C_ENV=0.94e-6, R_CHG=680.0, R_DEC=82e3, P_DEC=10e3, R_DECTOP=470.0,
    # amp envelope: same trigger, slow decay, fast release when the gate ends
    C_VEG=0.94e-6, R_VEG=2e6, R_REL=4.7e3,
    # accent: pot, then diode, R_AC and the second RESONANCE section into C_AC
    P_ACC=10e3, R_AC=22e3, C_AC=1.88e-6,

    # VCA: half an LM13700; control current from the amp envelope plus the accent
    P_FM=50e3, C_FM=100e-9, C_VCA=0.94e-6, R_VIN=100e3, R_VSH=1e3, R_VCV=33e3, R_VACC=47e3, R_VOUT=4.7e3, R_VTRIM=470e3, T_VTRIM=100e3,
    # drive: gain 1 to 1 + P_DRIVE/R_DRG, then two diodes each way
    P_DRIVE=50e3, R_DRG=1150.0, C_DRG=2e-6, R_CLIP=2.2e3,
    # volume and outputs
    C_VOL=0.94e-6, P_VOL=50e3, R_LN=10e3, R_LOUT=100.0, C_LOUT=100e-6, R_LSENSE=100.0,
    R_VBF=10e3, R_VBG=4.7e3, R_HPF=2.2e3, R_HPG=1.5e3, R_HPO=10.0, C_HPO=200e-6,

    # power: boost to V_BOOST (MT3608, 0.6 V feedback), ferrite and LC filter, then an L78M12
    V_BOOST=14.5, R_FBT=(22e3+680.0+470.0), R_FBB=1e3, L_BOOST=22e-6, F_BOOST=1.2e6, L_FILT=22e-6, C_FILT=100e-6,
)
