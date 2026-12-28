# paraSynth One

An analog bass synth after the Roland TB-303, with its keyboard and a modern 16-step sequencer. One oscillator, a four-stage diode ladder filter,
the original's accent circuit, and extra controls. Runs from USB-C. Two boards you can solder yourself, and a printed case.

![paraSynth One, 3D render](docs/images/case_case.png)

**State:** main board rev 1.0 and control board rev 1.1 are designed and ready to order, but **nobody has built one yet**. The circuit is simulated, the boards pass KiCad's checks, the case
is checked against the 3D boards, and the firmware is tested in an emulator. How it sounds and how quiet it is are unknown until the first one is measured.

## Get the plugin

The same synth, free, for your DAW:

| | |
|---|---|
| **[Download for Windows](https://github.com/Micr0wave3/paraSynthOne/releases/latest/download/paraSynth-One-Windows-VST3.zip)** | VST3, 64-bit |
| **[Download for Mac](https://github.com/Micr0wave3/paraSynthOne/releases/latest/download/paraSynth-One-Mac-AU-VST3.zip)** | Audio Unit and VST3, macOS 11 or later, Apple silicon and Intel |

Installing takes a few steps, more on a Mac: they are in the zip and in the [manual](docs/plugin.md#1-install).

![The plugin's panel](docs/images/plugin_panel.png)

It is the circuit modelled from its part values, with the synth's real firmware inside. [More about it](plugin/README.md).

## What it does

- **Sound.** Saw or square, diode ladder filter, accent that builds up over repeated accents, slide. All analog; the controller only sets pitch and timing.
- **Extra knobs.** Drive, filter FM, slide time, separate decay for accented notes, and resonance up to self-oscillation.
- **Keyboard.** C to C with black keys between the white ones, over five octaves in all. Keys light with the notes a pattern plays.
- **Sequencer.** Sixteen step buttons in a row of their own. 64 patterns of up to 16 steps, chains, live and step recording. Patterns are saved by themselves. The keys can play a second synth while the pattern runs.
- **Connections.** USB MIDI, MIDI in and out on 3.5 mm TRS (type A), CV and gate in and out at 1 V per octave, line out, headphones.
- **Tunes itself** at power-up, in about two seconds.

## Build one

| | |
|---|---|
| [Build guide](docs/build.md) | ordering, soldering, testing section by section, loading the firmware, calibration |
| [User guide](docs/user.md) | playing it |
| [Case](hardware/case/README.md) | what to print and how |
| [Schematics](docs/schematics) | PDF, both boards |
| `hardware/fab`, `hardware/parts` | gerbers, stencils, priced parts lists |
| `hardware/step/parasynth_boards.step` | both boards with every part, for CAD |

![Exploded view](docs/images/case_exploded.png)

## Numbers

| | |
|---|---|
| Size | 241 x 148 x 29.5 mm, plus 5 mm over the jacks; knobs add about 12 mm |
| Boards | main 100 x 100 mm, four layers; control 235 x 142 mm, two layers |
| Power | 5 V over USB-C, about 390 mA with everything on (calculated) |
| Parts | about USD 71 for the first order, without boards and shipping, if the [leftover parts](hardware/parts/leftovers_to_count.csv) are on hand |
| Pitch | within 1 cent after tuning (in the emulator, with a detuned oscillator) |
| Smallest part | 0603. No hidden pads |

## How it is made

Python generators in `hardware/gen` write the schematics, boards, 3D models, parts lists and case. Circuit values live in one file, which the
simulations in `hardware/sim` read too. Firmware is plain C in `firmware/`. To check everything again:

| Check | Command | Runs with |
|---|---|---|
| Simulations | `hardware/sim/run_all.py` | KiCad 10's Python |
| Boards | `hardware/gen/check_pcb.py main`, then `control` | KiCad 10's Python |
| Boards against each other | `hardware/gen/check_fit.py` | KiCad 10's Python |
| Shared stencil against boards | `hardware/gen/check_stencil.py` | KiCad 10's Python |
| Case against boards | `hardware/gen/gen_case.py` | Python with CadQuery |
| Firmware | `firmware/build.py` | Python, gcc and arm-none-eabi-gcc |
| Plugin | `plugin/build.py test` | Python, and MinGW-w64 GCC or Xcode's command line tools |
| Plugin's sound against the circuit | `plugin/test/compare_circuit.py` | KiCad 10's Python, MinGW-w64 GCC |

MIT licence. The circuit is drawn fresh; published TB-303 and x0xb0x schematics were references only. Not connected with Roland.
