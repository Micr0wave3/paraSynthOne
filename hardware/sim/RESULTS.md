# Simulation results

Written by `run_all.py`. Targets and sources: [references.md](references.md).

These are simulations with typical device values. Op-amps, the comparator and analog switches are
simplified models: noise, input range limits and part-to-part spread are not covered. The power
figures use typical datasheet currents. Nothing here has been measured on a real board.

## Simulator and models

| Check | Result | Measured |
|---|---|---|
| broken netlist raises | pass |  |
| matched pair octave | pass |  |
| ota transconductance | pass |  |
| rc corner | pass |  |
| rrio follower near ground | pass |  |

## Slide and oscillator

| Check | Result | Measured |
|---|---|---|
| leakage | pass | lowest note with 15 nA leakage: 27.31 Hz |
| span | pass | oscillator Hz: {0.0: 24.39, 1.0: 55.28, 2.0: 125.25, 3.0: 283.71, 4.0: 642.26, 4.096: 694.63} |
| square duty | pass | square at 0.0 V: duty 0.51, -0.00 to 3.44 V<br>square at 2.0 V: duty 0.42, -0.00 to 3.26 V<br>square at 4.0 V: duty 0.40, -0.00 to 3.22 V |
| temperature drift | pass | drift from 25 C, cents: {(0.0, 15.0): -2.3, (0.0, 35.0): 2.3, (2.0, 15.0): -0.5, (2.0, 35.0): 0.5, (4.0, 15.0): 1.2, (4.0, 35.0): -1.2} |
| tuned accuracy | pass | error between tuning points, cents: [0.01 0.01 0.01 0.04 0.09 0.13 0.2  0.15] |
| no slide is fast at any knob setting | pass |  |
| range | pass | slide to 95%: 66 ms to 506 ms |
| unfinished slide then normal note | pass |  |

## Filter

| Check | Result | Measured |
|---|---|---|
| final slope | pass |  |
| matches published response | pass | tail 5 uA: worst error 0.42 dB, slope -22.8 dB/oct at 3326 Hz<br>tail 40 uA: worst error 0.43 dB, slope -22.8 dB/oct at 26609 Hz<br>tail 200 uA: worst error 0.50 dB, slope -22.8 dB/oct at 133047 Hz |
| knob range | pass | resonant frequency at cutoff 0, 50, 100%: [ 231.  996. 3495.] |
| loop gain reaches 17 near the top | pass | oscillation expected from 87% of RESONANCE |
| oscillates only at the top | pass | output after 0.35 s: 0.134 Vpp at 100%, 0.00146 Vpp at 70%; 996 Hz |

## Envelopes and accent

| Check | Result | Measured |
|---|---|---|
| build up | pass | cutoff control at successive accents, V: [5.5   6.083 6.119 6.121] |
| settles | pass |  |
| unaccented note has no sweep | pass |  |
| amp envelope | pass | release 10.9 ms, hold over 4 s |
| attack | pass | attack to 90%: 1.7 ms, peak 5.85 V |
| decay range | pass | DECAY 192 ms to 2.21 s; ACC DECAY on accents 192 ms to 2.21 s |

## VCA, drive and outputs

| Check | Result | Measured |
|---|---|---|
| clean to dirty | pass | drive 0: 0.30 V, 0.01%; drive 100%: 1.59 V, 41% |
| ground noise rejection | pass | ground noise at 100 Hz: -34 dB |
| headphones | pass | headphones, clean signal, full volume: 1.33 V rms into 32 ohm at 0.00% |
| line level | pass | line output, clean signal, full volume: 0.81 V peak at 0.00% |
| control feedthrough | pass | control feedthrough -58 dB, trimmed at -0.35 mV |
| level distortion and accent | pass | VCA 0.258 V peak at 1.4% distortion; accent 0.415 V (+4.1 dB) at 1.3%; closed -133 dB |

## Power

| Check | Result | Measured |
|---|---|---|
| boost switches continuously | pass | inductor: 173 mA average with no headphones, 126 mA ripple |
| feedback sets the voltage and headroom | pass | boost 14.49 V, regulator headroom at least 2.16 V |
| ripple | pass | boost ripple left on 12 V: 0.8 uV |
| usb budget | pass | USB current, everything on: 379 mA |

## Whole voice

| Check | Result | Measured |
|---|---|---|
| accent is louder and slide glides | pass | accent +2.8 dB; slide: 21.0 to 13.8 to 9.1 semitones |
| everything at maximum | pass |  |
| level across resonance and waveform | pass | filter output level against resonance 0, dB: {(0.0, 'saw'): 0.0, (0.4, 'saw'): -7.6, (0.75, 'saw'): -8.5, (0.0, 'sq'): 2.5} |

## The drawn schematics

| Check | Result | Measured |
|---|---|---|
| cv out glides with the oscillator | pass | half way after 46 ms on the oscillator, 46 ms on CV OUT; largest difference 0.0 mV |
| everything at maximum | pass |  |
| plays like the model | pass | pitch against the model, cents: [9.0, 10.2, 9.7]<br>pitch: largest difference 0 mV of 0.86 V<br>env: largest difference 1 mV of 5.82 V<br>veg: largest difference 1 mV of 5.84 V<br>vctl: largest difference 4 mV of 3.65 V<br>vf level against the model, dB: [0.1, -0.15, 0.0, 0.0]<br>vca level against the model, dB: [0.14, -0.25, 0.02, 0.01]<br>drv level against the model, dB: [0.12, -0.49, -0.01, -0.08]<br>tip level against the model, dB: [0.12, -0.51, -0.02, -0.08]<br>hp level against the model, dB: [-0.13, -0.56, -0.11, -0.02] |
| square and mute | pass | square selected: 2.67 V, 91% of the time near its two levels<br>line output muted: -102 dB |
