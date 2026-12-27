# TB-303 reference figures

What the simulations aim at, and where each figure comes from. Most published figures are one person's
measurements or analysis, not Roland specifications.

| Figure | Value | Source | How it is checked here |
|---|---|---|---|
| Slide time | 60 ms (Devil Fish: 60 to 360 ms), through 100k | [Devil Fish manual](http://www.firstpr.com.au/rwi/dfish/Devil-Fish-Manual.pdf), R. Whittle | time to 95% of the step (our reading; the manual doesn't define it) |
| Filter envelope decay | 200 ms to 2 s; fixed 200 ms on accents | same | time to 10% of the peak (our definition) |
| Attack | about 3 ms | same | time to 90% |
| End of an unaccented note | about 16 ms, half of it at full level | same | 8 to 16 ms to 10% |
| Highest cutoff | about 2.5 kHz | same: 5 kHz is "an octave above the typical maximum" | resonant frequency, knob at maximum |
| Ladder response | 1/(s^4 + 2^(11/4) s^3 + 10 sqrt(2) s^2 + 2^(13/4) s + 1) | [T. Stinchcombe](http://www.timstinchcombe.co.uk/index.php?pge=diode2) | AC response, within 1 dB |
| Slope | 24 dB/octave | same | AC response |
| Smaller capacitor | half value, at the input end | same; confirmed by deriving the polynomial | value table |
| Oscillation | feedback of 17 | derived: w^2 = 9.514/6.727, k = 14.142 w^2 - w^4 - 1 | loop gain and free ringing |
| Accent sweep | diode and 47k into a 100k pot (second RESONANCE section), 1 uF, 100k to the mix; builds up over successive accents | [Whittle](http://www.firstpr.com.au/rwi/dfish/303-unique.html) | peaks of four accented 16ths |

Not found in these sources, so chosen by ear-free judgement: absolute ladder capacitor values, input
level into the filter, accent loudness in dB, square wave duty cycle.
