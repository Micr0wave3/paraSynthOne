# User guide

Plug USB-C into a computer or a phone charger that gives at least 500 mA. The display says TUNING for about two seconds while the
sound is muted, then shows the pattern and the tempo. Press **PLAY**: pattern A1 holds a demo.

## Keyboard

The keys play from C to C, live, whether a pattern runs or not. A held key takes over from the pattern until you let go.

- **OCT-** and **OCT+** move the keyboard, from C1 to C5. The display shows where it is, and the light stays on away from the middle.
- Hold **ACCENT** and play for an accented note. Overlapping keys slide.
- Keys light with whatever sounds, so a running pattern shows its notes. Notes outside the keyboard's octave light the key of the same name.
- Keys go out over USB and MIDI OUT too.

### Play a melody on another synth

This synth plays one note at a time. To play a melody over its pattern, let the keys play a second synth:

1. Connect the second synth to MIDI OUT, to CV OUT and GATE OUT, or through a computer on USB. For MIDI, set it to the channel under MIDI CHANNEL, or to channel 1 if that says ALL.
2. Press the big knob until the display says KEYS PLAY, and turn it to **OUTPUTS**.
3. Press PLAY. The settings close, the pattern starts, and the display shows KEYS OUT. Play the keys.

- The pattern plays only in this synth. Its notes no longer go out; the clock still does.
- The keys are silent here, also while the pattern is stopped. Nothing you play is recorded.
- While REC is lit, or while you hold a step to choose its note, the keys play this synth instead, and nothing goes out.
- Over CV, the newest key plays, and overlapping keys keep the gate up. SLIDE TIME and TUNE don't reach the other synth. Over MIDI, every key is sent, so chords work.
- MIDI IN, USB and CV IN still play this synth and take over from the pattern.

## Sound

| Knob | Does |
|---|---|
| TUNE | One octave down to one octave up. The middle has a small dead spot, so it's easy to find |
| CUTOFF, RESONANCE, ENV MOD, DECAY, ACCENT | As on the original. RESONANCE reaches self-oscillation in about the last tenth of its travel, and does most of its work in the upper half |
| SLIDE TIME | 60 ms, like the original, up to about 0.5 s |
| FILTER FM | The oscillator moves the filter's cutoff |
| ACC DECAY | Decay of accented notes. Fully down is the original's behaviour |
| DRIVE | Clean when fully down |
| WAVEFORM | Saw on the left, square on the right |
| VOLUME | Line and headphones together |

## Patterns

Tap a step to switch it on or off. Everything can be changed while it plays.

| To | Do this |
|---|---|
| Choose a note | hold a step and press a key, or turn the big knob. OCT- and OCT+ jump an octave. The step's note lights on the keyboard. Several steps can be held at once |
| Accent, slide, tie or rest | hold a step and press ACCENT, SLIDE, TIE or REST |
| ...on many steps | hold ACCENT, SLIDE, TIE or REST and tap steps. The step lights show where it is set |
| Set the length | hold LENGTH, press the last step |
| Choose a pattern | hold PATTERN, press a step. OCT- and OCT+ change the bank, A to D. While playing, the change waits for the end of the pattern |
| Chain patterns | hold PATTERN and press several steps in order. They repeat until you choose a single pattern |
| Copy | hold COPY, press the place to copy this pattern to |
| Clear | SHIFT + COPY. The same again brings it back |
| Transpose what plays | hold SHIFT, press OCT- or OCT+. The light blinks while a pattern is transposed |

**Slide** is set on the note that slides *away*, as on the original: that note runs into the next one without a new attack.
**Tie** makes the note before last through this step.

## Tempo and tuning

- Turn the big knob: whole beats per minute. With SHIFT held: tenths.
- SHIFT + PLAY tunes again. Worth doing after ten minutes of warming up.

## Recording

Press REC, then play on the keys, from a MIDI keyboard or from CV and gate.

- **While it plays:** notes land on the nearest step. Notes that overlap get a slide, loud ones (velocity 100 and up) an accent, and held ones ties.
- **While stopped:** each note fills one step and moves on. TIE and REST fill a step too. The display shows which step is next. Hold ACCENT or SLIDE while pressing a key to give
  that step an accent or a slide.

## MIDI, CV and gate

- A held MIDI key takes over from the sequencer. Overlapping keys slide; velocity 100 and up accents.
- Notes C1 to C5 (MIDI 24 to 72) play as they are; others are moved by octaves until they fit.
- The sequencer and the keys send their notes, and the clock goes out, over USB and MIDI OUT. With KEYS PLAY set to OUTPUTS, only the keys do, and CV OUT and GATE OUT are theirs too.
- With clock set to AUTO, a start message or a running clock on USB or MIDI IN takes over the tempo.
- CV IN and CV OUT: 1 V per octave, 0 V is C1. CV OUT ends at 4 V, C5. GATE OUT is 5 V, GATE IN switches at about 2 V.
- MIDI jacks are TRS type A. For a 5-pin plug, use a type A adapter.
- LINE takes a normal mono or a balanced cable. **Don't** plug headphones into LINE.

## Settings

Press the big knob to step through these, and turn it to change one. Pressing past the last one leaves.

| Setting | |
|---|---|
| CLOCK FROM | auto, internal, USB, MIDI in |
| MIDI CHANNEL | all, or 1 to 16. Notes go out on channel 1 when set to all |
| KEYS PLAY | this synth, or the outputs: [another synth](#play-a-melody-on-another-synth), while the pattern plays here |
| SEND CLOCK | on, off |
| CV AND GATE IN | on, off |
| DISPLAY | normal, or upside down |
| TEMPO KNOB | normal, or reversed |
| SET CV OUT, CV IN CAL | see the [build guide](build.md#calibration) |
| UPDATE | PLAY restarts into the USB loader for new firmware |

Patterns and settings are saved about a second after the last change. After many changes, one save waits until the sequencer stops, so it can't disturb the timing.
