"""Device models. Transistors and diodes are Gummel-Poon / junction models with typical datasheet
values. Op-amps, comparator and analog switch are behavioural: gain-bandwidth, slew rate, output
swing and on-resistance are modelled, noise and input common-mode limits are not (tests check the
common-mode range separately)."""

LIB = r"""
.model NPN NPN(IS=1.8e-14 BF=324 NF=0.995 VAF=82 IKF=0.11 ISE=2.9e-16 NE=1.4 BR=8.3 VAR=18 ISC=1e-13 RB=10 RC=0.7 RE=0.6 CJE=12.4p CJC=3.3p TF=0.44n TR=50n XTI=3 EG=1.11 XTB=1.5)
.model PNP PNP(IS=2.0e-14 BF=315 NF=0.997 VAF=39 IKF=0.1 ISE=6.8e-15 NE=1.5 BR=8 VAR=11 ISC=1e-13 RB=10 RC=0.6 RE=0.6 CJE=16p CJC=4.5p TF=0.6n TR=50n XTI=3 EG=1.11 XTB=1.5)
.model D4148 D(IS=2.7n N=1.84 RS=0.6 BV=100 CJO=2p TT=6n)
.model B5819 D(IS=1u N=1.04 RS=0.05 BV=40 CJO=110p)

* behavioural op-amp: gbw Hz, sr V/s, vh/vl output headroom to each rail, vos offset
.subckt OPAMP p n vcc vee out gbw=3e6 sr=2.4e6 vh=0.05 vl=0.05 vos=0 ro=50
* (the ratio is precomputed: ngspice misreads a*{b}/{c} in a B source)
Bg 0 x I = {sr*1e-9}*tanh((V(p)-V(n)+{vos})*{6.2832*gbw/sr})
Rx x 0 {2e5/(6.2832*gbw*1e-9)}
Cx x 0 1n
Bc x 0 I = 0.05*(max(V(x)-V(vcc)+{vh},0)-max(V(vee)+{vl}-V(x),0))
Bo o 0 V = V(x)
Ro o out {ro}
Rp p 0 1e12
Rn n 0 1e12
.ends
* TLV2374: rail to rail in and out, 3 MHz, 2.4 V/us
.subckt OPA_RRIO p n vcc vee out vos=0
X1 p n vcc vee out OPAMP gbw=3e6 sr=2.4e6 vh=0.05 vl=0.05 vos={vos}
.ends
* TL074: 3 MHz, 13 V/us, output stops 1.5 V from each rail
.subckt OPA_FET p n vcc vee out vos=0
X1 p n vcc vee out OPAMP gbw=3e6 sr=13e6 vh=1.5 vl=1.5 vos={vos} ro=100
.ends
* NJM4556A: 8 MHz, 3 V/us, high output current
.subckt OPA_HP p n vcc vee out vos=0
X1 p n vcc vee out OPAMP gbw=8e6 sr=3e6 vh=1.5 vl=1.5 vos={vos} ro=5
.ends

* LM393 comparator, open collector, about 0.4 us delay
.subckt CMP_OC p n vcc vee out
Bs s 0 V = 0.5+0.5*tanh(2000*(V(n)-V(p)))
Rs s d 1k
Cs d 0 0.55n
Bo out vee I = (V(out)-V(vee))*(1e-10+0.02/(1+exp(-40*(V(d)-0.5))))
.ends

* one CD4053 path at 12 V supply: ctl > 0.5 closes it, about 100 ohm
.subckt SW4053 a b ctl
Bs a b I = (V(a)-V(b))*(1e-11+0.01/(1+exp(-40*(V(ctl)-0.5))))
Ca a 0 5p
Cb b 0 5p
.ends

* half an LM13700: transistor level (differential pair and Wilson mirrors), no linearising diodes
.model ON NPN(IS=1e-15 BF=200 VAF=100 CJC=0.5p CJE=0.5p TF=0.4n)
.model OP PNP(IS=1e-15 BF=100 VAF=60 CJC=1p CJE=0.5p TF=5n)
.subckt OTA p n iabc vcc vee out
Q1 t iabc e1 ON
Q2 e1 e1 vee ON
Q2b iabc e1 vee ON
Q4 c4 n t ON
Q5 c5 p t ON
Q6 b6 b6 vcc OP
Q7 c4 b6 vcc OP
Q8 m c4 b6 OP
Q9 b9 b9 vcc OP
Q10 c5 b9 vcc OP
Q11 out c5 b9 OP
Q12 m b12 g12 ON
Q12b b12 m vcx ON
Q13 g12 g12 vee ON
Q14 out b12 g14 ON
Q15 g14 g12 vee ON
Rb12 b12 0 1e9
Vcx vcc vcx 0
.ends
"""
