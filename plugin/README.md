# paraSynth One as a plugin

A VST3 instrument for 64-bit Windows. The sound is a model of the synth's own circuit, worked out part by part from the values the boards are
built with. The sequencer, keys, lights and display are the synth's real firmware, compiled in.

![The panel](../docs/images/plugin_panel.png)

## Install

Copy the whole folder `paraSynth One.vst3` to one of these, then have your DAW scan for plugins:

- `%LOCALAPPDATA%\Programs\Common\VST3`, for you only. Make the folder if it isn't there.
- `C:\Program Files\Common Files\VST3`, for everyone. Windows asks for administrator rights.

The file isn't signed. It needs no installer and nothing else on the computer.

## Play

- **Pattern.** Press play in the DAW and pattern A1 runs, locked to the song's position and tempo. With the DAW stopped, PLAY runs it at the synth's own tempo.
- **Notes from the DAW.** The first note on the track stops the pattern, and the track plays the synth from then on. Press PLAY to give the song back to the pattern. The project remembers which.
  Velocity 100 and up is an accent. Overlapping notes slide.
- **Recording into a pattern.** With REC lit, notes from the DAW go into the running pattern instead.
- **MIDI out.** The notes of the pattern and of the panel's keyboard come out of the plugin, to record or to play something else.

| On the panel | |
|---|---|
| Knob | drag up or down, Shift for fine, double-click for the starting value, or use the wheel |
| Keyboard | click to play. With a step held, a key sets that step's note |
| Step button | click switches the step on or off; the wheel over it changes its note |
| Holding a key | right-click holds a key down, right-click again lets go. PATTERN held, then a step, picks a pattern |
| TEMPO | drag or wheel to turn, click to press: clock source, MIDI channel, version |
| Size | drag the window's edge |

Everything else works as in the [user guide](../docs/user.md). Every knob, the waveform and the pattern can be automated. MIDI controllers: 74 cutoff,
71 resonance, 75 decay, 7 volume, 5 slide time. Patterns are saved in the DAW's project.

Different from the hardware: the settings for its jacks, display and tempo knob are left out, SHIFT + PLAY has nothing to tune, and RESONANCE is spread evenly over the
knob's travel. As on the hardware, pitch bend does nothing.

## How close is it?

It is checked against the circuit simulation, not against a real unit, because nobody has built one yet. Nine passages with saw, square, accents, slides, FM, drive and
self-oscillation:

| | |
|---|---|
| Level at the line output | within 0.2 dB |
| Difference in the waveform | 25 dB or more below the signal; self-oscillation is compared by level and pitch only |
| Pitch | within 1 cent, C1 to C5, at 44.1 to 192 kHz |
| False tones on a high, bright note | 62 dB below the note |
| Processor | about 5% of one core at 48 kHz on the computer it was made on |

Parts tolerance, noise and temperature are not modelled. Tested in REAPER 7 and in the small host in `test/`. No other DAW has been tried.

## Build

Needs Python and 64-bit MinGW-w64 GCC (MSYS2's UCRT64 is found by itself).

| | |
|---|---|
| `python build.py` | builds `paraSynth One.vst3` |
| `python build.py test` | also runs the instrument tests and loads the plugin in the test host |
| `test/compare_circuit.py` | compares the model with ngspice; run with KiCad 10's Python |
| `art/make_art.py` | repaints the panel from the case's measurements; run with KiCad 10's Python |

`src/voice.cpp` is the circuit, `src/synth.cpp` joins it to the firmware, `src/plugin.cpp` is the VST3 side and `src/editor.cpp` the panel.
`firmware_class.py` turns `firmware/src` into a class at every build, so the firmware has one source. `vst3sdk/pluginterfaces` is Steinberg's, under its own MIT licence.

VST is a registered trademark of Steinberg Media Technologies GmbH.
