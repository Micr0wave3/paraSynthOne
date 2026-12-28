# paraSynth One: design

*28 December 2026. Agreed in conversation: TB-303 clone on two stacked boards, a 100 x 100 mm
four-layer main board under a two-layer control board, in a case about 30 mm thick.
Items marked **(my call)** were chosen by Claude and not discussed. Change any of them.*

![Panel, to scale](assets/panel_sketch.svg)

## What it is and why

An analog bassline synth that recreates the Roland TB-303 (1981, long discontinued, expensive
used). The sound path is analog throughout: oscillator, diode ladder filter, envelopes, VCA and
overdrive. A microcontroller runs the sequencer, MIDI and tuning, and no audio passes through it.

It is first of all a **playable instrument**. Where authenticity conflicts with stable tuning,
easy use or buyable parts, playability wins, as long as the filter, accent and slide still behave
like a 303.

**Success:** plug in one USB-C cable and headphones, press PLAY, program a line with slides and
accents without stopping the pattern, and hear a 303. In a DAW it plays in tune from USB MIDI,
follows the DAW's clock, and adds no audible computer noise.

## Goals

- All original sound controls: tune, waveform, cutoff, resonance, env mod, decay, accent, volume.
- Extended acid controls: filter FM, accent decay, slide time, wider resonance range.
- Built-in analog overdrive with a drive knob.
- Modern 16-step sequencer with lit buttons, edited while running.
- USB MIDI, MIDI in/out jacks, CV and gate in/out, line out, headphone out.
- USB-C is the only power input.
- Hand-solderable: nothing smaller than 0603, no chips with hidden pads.
- Parts for one unit within USD 80 to 150, including the boards, excluding filament and shipping.
- Case prints on a 256 x 256 mm bed, in one piece per shell.

## Non-goals

- Roland branding or a copy of the original's appearance.
- Sub-oscillator, external audio input, batteries, TB-303 style pitch/time pattern entry.
- Storing knob positions. Patterns are saved, but knobs are live analog controls, as on the original.
- Modular-grade CV processing. The CV jacks are for basic interfacing.

## Anti-goals

- USB whine or button-light ticking in the audio.
- A board that can only be tested once everything is soldered.
- Parts that are obsolete or only sold as old stock.

## Approaches considered

| | Trade-off |
|---|---|
| A. One four-layer board, 235 x 120 mm | Slimmest (about 22 mm) with no wiring between boards. A serious mistake means reordering the whole board, USD 48. |
| **B. Control board over main board (picked)** | A sound-circuit fix reorders only the USD 13 main board, and the first order is about USD 11 cheaper. The case is 8 to 10 mm thicker, and signals cross connectors. |
| C. Sound board plus controller module | Least fine soldering, but the module's USB socket dictates the case and USB noise is harder to contain. |

A was picked first for slimness. B replaced it once quotes showed JLCPCB's special price for
four-layer boards up to 100 x 100 mm, which removed A's cost advantage.

## How it works

```
USB-C 5 V ─ protection ─┬─ low-noise 3.3 V ─ controller, display
                        ├─ 5 V ─ button lights
                        └─ boost 14.5 V ─ filter ─ linear 12 V ─ analog rails (12 / 6 / 5.33 V)

controller ─ 12-bit DAC A ─ SLIDE ─ VCO (saw/square) ─ diode ladder VCF ─ VCA ─ DRIVE ─ VOLUME ─┬ line
     │                                 └─ FILTER FM ───────▲  ▲          ▲                      └ phones
     ├─ gate, accent ─ filter envelope, accent circuit ───────┴─ amp envelope
     └─ 12-bit DAC B ─ matching slide ─ CV OUT
```

### Analog sections

- **Power.** The boost must not drop into audible pulse skipping at normal load. Linear regulation
  follows it. Total draw stays below 400 mA from USB 5 V.
- **Oscillator.** Exponential converter on a matched pair with a temperature-compensating
  resistor, 303-style saw core and square shaper. At least 4 octaves, 1 V/octave.
- **Slide.** An analog resistor-capacitor glide switched in per step. The knob covers the
  original's fixed time (about 60 ms) and extends to about 0.5 s. A two-section pot drives an identical
  second circuit so CV OUT glides the same way.
- **Filter.** Four-stage diode ladder with the original's smaller first capacitor, built from
  matched pairs. The top quarter of RESONANCE goes beyond the original, up to or just past
  self-oscillation. A trimmer sets that limit. Part of the input is subtracted from the resonance feedback,
  so turning resonance up costs about 9 dB of volume instead of the 17 dB it cost without this.
- **Envelopes and accent.** Original topology, including the accent circuit's build-up when accents
  follow each other. DECAY sets normal notes and ACC DECAY sets accented notes.
- **VCA.** The original BA662 is rare, so this uses half an LM13700 (in production). The
  swap is an engineering judgement: it is simulated before layout, and level and offset get trimmers.
- **Drive.** Op-amp gain into diode clipping, after the VCA. Fully down is clean.
- **Outputs (my call).** Line out is ground-sensing on a TRS jack to reduce computer hum. Headphones
  have their own driver. VOLUME controls both.

### Controller

- **STM32F072CB, 48-pin LQFP (my call).** Has USB without a crystal and a built-in USB bootloader,
  so firmware loads over USB-C with no programmer. A debug header is also fitted. Chosen over the
  STM32G0B1, which costs about twice as much.
- **Automatic tuning.** The controller measures the oscillator across its range at power-up, and on
  SHIFT + PLAY, then stores a correction table. Audio is muted while it runs.
- **CV IN** is read by the controller and quantised to semitones, so it benefits from tuning and
  slide. **CV OUT** is 0 to 4 V, 1 V/octave. Gate out is 5 V.
- **Lights** are driven steadily from shift registers, not scanned, so they can't tick in the audio.
  Buttons are read through shift registers too, which keeps the board connectors small.
- **TUNE** is read by the controller (±1 octave). Every other sound knob acts directly on the analog
  circuit; SLIDE TIME, DECAY and the rest never pass through software.

### Sequencer behaviour (my call)

- 64 patterns, 1 to 16 steps each, kept in internal flash. Chains by holding PATTERN and pressing
  several steps.
- Tap a step to turn it on or off. Hold it and turn the encoder to set the note, or press ACCENT,
  SLIDE, TIE, REST or OCT to change it. The pattern keeps running.
- REC records notes from MIDI or CV into the running pattern.
- Encoder: tempo when nothing is held; push for settings.
- MIDI notes play live. Overlapping notes slide and high velocity accents.
- Clock source: internal, USB or MIDI jack, chosen automatically with a manual override.

## Physical

- **Control board:** 235 x 120 mm, two layers. Carries the pots, encoder, waveform switch, buttons, lights
  and their shift registers, screen, every jack, the USB-C socket, and the protection parts and MIDI
  isolator next to their jacks.
- **Main board:** at most 100 x 100 mm, four layers with an unbroken ground plane. Carries the power
  supply, controller, DAC, all sound circuits and the headphone driver, on both sides. Main parts are
  estimated to cover about 30% of its two-sided area. Exceeding 100 mm on either side triples its price, so
  if placement fails, circuits move to the control board before the main board grows.
- **Between them (my call):** three 40-pin connectors and screw spacers, about 11 mm apart. One connector is
  digital and two are analog. Every audio and control-voltage line has a ground pin beside it, USB data runs
  as a pair with ground on both sides, and connectors are placed so the boards can't be joined the wrong way round.
- Both boards are green, hidden inside the case **(my call)**. Tall parts on the main board stay under 9 mm.
  Trimmers are reached through holes in the case base.
- **Case:** 241 x 126 mm, about 30 mm thick without knobs (target). Printed top shell, bottom shell, knobs and
  translucent button caps. Screwed into heat-set inserts. No supports needed on visible faces.
- **Jacks (my call):** all 3.5 mm, because full-size DIN and 6.35 mm sockets would make the
  case much thicker still. MIDI uses the standard TRS type A pinout, so 5-pin DIN gear needs a cheap adapter.
- **Colours (my call):** dark case, blue lights, chosen because about 99 blue LEDs should be left over.

## Parts already on hand

From the microDAC order lists, assuming one board was built. **Count them before ordering.**
"Use" means these exact LCSC parts go in the BOM, marked as on hand.

| Use | Parts |
|---|---|
| Resistors, 0603 1% | 470, 680, 1.5k, 2.2k, 4.7k, 5.1k, 10k, 15k, 22k, 33k, 47k, 82k, 100k, 200k, 1M (89 to 99 each); 2.2R, plus 22R and 33R at 5% |
| Oscillator timing | 5 x 330 pF C0G in parallel (1.65 nF, which reaches below the lowest C at 32.7 Hz) |
| Decoupling and supplies | 100 nF, 1 uF (7 left), 2.2 uF, 10 uF, 22 uF (25 V types on the 12 V rail) |
| Power and protection | B5819W Schottky, USBLC6-2SC6, SMF5.0A, PESD5V0S1BA, TPS7A2033 3.3 V regulator, 600R ferrites |
| Lights | Blue 0603 LED for all 28 buttons |

**Not used, and why.** The X7R and X5R capacitors change value with voltage, which would distort the
filter and bend the slide. Filter, slide and accent capacitors are film or C0G and must be bought.
Circuit values are nudged to on-hand values only where simulation shows no meaningful change.

## Cost estimate

Main parts at LCSC prices and minimum quantities, and JLCPCB quotes for five of each board
in green with lead-free finish, all read on 28 December 2026. Line items: [cost_estimate.csv](assets/cost_estimate.csv).

| | First order, USD |
|---|---|
| Main parts and board connectors, after using leftovers | 72 |
| Allowance for unlisted parts, screws, spacers and inserts | 10 |
| Five main boards, 100 x 100 mm, four layers | 13 |
| Five control boards, 235 x 120 mm, two layers | 19 |
| **Total before shipping and tax** | **115** |
| Board shipping, estimated from a quote of similar weight (UPS Express) | 31 |
| Parts shipping and any import tax | not priced |

One synth uses about USD 53 of the main parts; the rest is spares from minimum quantities. Counts
come from the schematics. Pot tapers and shafts and encoder mounting still need checking against datasheets. If the total must drop further, basic 3.5 mm jacks save about USD 13 but are less sturdy.

## Results of the simulation stage

Circuit values are in `hardware/gen/values.py`; measured results are in `hardware/sim/RESULTS.md`. What changed
from the first version of this design: five timing capacitors instead of three; volume compensation in the
filter; TLV2374 op-amps wherever a signal goes near 0 V, which the TL074 can't handle on a single supply;
button lights at 1 mA each, which keeps the total at about 380 mA from USB.

## Results of the schematic stage

Schematics: `hardware/main` and `hardware/control`, with PDFs in `docs/schematics`. KiCad's own export of both
drawings, joined through the connectors, was simulated and matches the voice model (`hardware/sim/RESULTS.md`).
Details settled while drawing:

- The waveform switch, mute, slide, accent and decay switching are done by two CD4053 chips. With the controller
  off or resetting, the outputs are muted.
- The DAC runs from its own 5 V regulator behind the 12 V supply, and a level shifter drives it, because it
  doesn't accept 3.3 V logic at that supply.
- DRIVE uses one half of the same dual 100k pot as RESONANCE and SLIDE TIME; no single 100k version was found in stock.
- The display is a ready-made 38 x 12 mm module with four pins.
- The controller measures pitch through a spare comparator, so tuning doesn't load the oscillator.
- Main-board parts are numbered from 1 and control-board parts from 201, so no reference exists twice.

## Testing by section

The main board has a 5 V test input, so its power supply and controller can be checked on the bench before
the control board is attached. The sound sections need the knobs, so they are tested with the boards joined;
their test points are on the main board's underside, reachable with the case base off. Every section has
its own 2.2 ohm supply link and labelled test points. The link is fitted when the section is built, and the
voltage across it shows the section's current (22 mV is 10 mA). The build guide gives an expected
voltage or waveform for each before moving on: power, controller, oscillator, slide, filter,
envelopes and accent, VCA, drive, outputs.

## Deliverables

Layout follows paraPortaGuitar: `hardware/` (KiCad 10 project, Python generators, gerbers, BOM,
renders, `sim/`, `case/` with STL and STEP), `firmware/`, `docs/` (build, calibration and user guides).
MIT licence, as on that project **(my call)**. The circuit is drawn fresh; published 303 and
x0xb0x schematics are references only, and none of their files are copied.

## Acceptance checks

| Check | Pass |
|---|---|
| Schematic and board rules | KiCad ERC and DRC: 0 errors, 0 unconnected, on both boards |
| Oscillator simulation | within ±5 cents over 4 octaves after the correction table |
| Filter simulation | cutoff sweep, resonance peak and accent behaviour match published 303 figures; each figure and its source is recorded in `sim/` before simulating |
| VCA simulation | no clipping at full accent; control feedthrough at least 40 dB below signal |
| Power budget | below 400 mA from USB, by calculation |
| Firmware | compiles; sequencer, MIDI and tuning logic pass tests on the PC |
| Board-to-board fit | connector pins match by net in an automated check; no collisions between the boards in 3D |
| Case | watertight meshes, fits the bed, no collisions with the exported 3D boards |
| Cost | priced BOM within budget, or the overrun is reported before ordering |

**What these can't prove:** how it sounds, real noise levels, and whether the first boards work. Rev
1.0 is a prototype until someone builds and measures it.

## Left to the builder

Exact part numbers for new parts, component placement, pin assignment, knob and cap geometry, display
layout, and firmware structure.
