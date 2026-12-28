# paraSynth One plugin: manual

For version 1.2.0: a VST3 instrument for 64-bit Windows, and an Audio Unit and VST3 instrument for the Mac. It is a bass synth with one oscillator, a resonant filter, accents and slides, and a sequencer with
64 patterns of up to 16 steps.

1. [Install](#1-install)
2. [First sound](#2-first-sound)
3. [The panel](#3-the-panel)
4. [Shaping the sound](#4-shaping-the-sound)
5. [Patterns](#5-patterns)
6. [In a song](#6-in-a-song)
7. [Settings](#7-settings)
8. [When something is wrong](#8-when-something-is-wrong)
9. [At a glance](#9-at-a-glance)

## 1. Install

### Windows

1. On the [project's page](https://github.com/Micr0wave3/paraSynthOne), choose **Code**, then **Download ZIP**, and unpack it.
2. In the unpacked `plugin` folder, find the folder `paraSynth One.vst3`. Copy **the whole folder** to one of these:

   | | |
   |---|---|
   | `%LOCALAPPDATA%\Programs\Common\VST3` | for you only. Make the `VST3` folder if it isn't there |
   | `C:\Program Files\Common Files\VST3` | for everyone on the computer. Windows asks for administrator rights |

3. Have your DAW scan for plugins. The synth is listed as an instrument, **paraSynth One**, by Micr0wave3.

It has been tried in REAPER 7 only. Other DAWs that load VST3 instruments should work, but nobody has checked.

### Mac

For macOS 11 or later, on Apple silicon and Intel.

1. Download [paraSynth-One-1.2.0-mac.zip](https://github.com/Micr0wave3/paraSynthOne/raw/main/plugin/mac/paraSynth-One-1.2.0-mac.zip) and unpack it. There are two plugins in it. You need one, and both together do no harm.
2. In the Finder, choose **Go**, then **Go to Folder**, type the folder below, and copy the plugin there. Make the folder if it isn't there.

   | Plugin | For | Folder |
   |---|---|---|
   | `paraSynth One.component` | Logic, GarageBand and other DAWs that load Audio Units | `~/Library/Audio/Plug-Ins/Components` |
   | `paraSynth One.vst3` | Cubase, Ableton Live, REAPER and others that load VST3 | `~/Library/Audio/Plug-Ins/VST3` |

3. The plugins aren't registered with Apple, so macOS blocks them after a download. To allow them, open **Terminal**, paste the line for the one you copied, and press Return:

   ```sh
   xattr -dr com.apple.quarantine ~/Library/Audio/Plug-Ins/Components/"paraSynth One.component"
   ```
   ```sh
   xattr -dr com.apple.quarantine ~/Library/Audio/Plug-Ins/VST3/"paraSynth One.vst3"
   ```

4. Start the DAW again. In Logic and GarageBand, the synth is under **AU Instruments**, then **Micr0wave3**.

The Audio Unit passes Apple's own validator, and both plugins pass this project's tests on a Mac. **Nobody has tried them in a DAW on a Mac yet**, Logic and GarageBand included.

### Updating and removing

There is no installer, and the files aren't signed. To update, close the DAW and replace the plugin. To uninstall, delete it.

## 2. First sound

1. Put paraSynth One on an instrument track and open its window.
2. Press play in the DAW. Pattern A1, a demo, runs in time with the song.
3. While it plays, drag **CUTOFF** up and down, then **RESONANCE** and **ENV MOD**.
4. Stop the DAW. Click a key on the panel's keyboard to play it by hand.

**PLAY** on the panel runs the pattern without the DAW, at the synth's own tempo. Click it again to stop.

## 3. The panel

![The panel with numbered parts](images/plugin_numbers.png)

| | |
|---|---|
| **1** | The main sound knobs |
| **2** | Extra sound knobs: SLIDE TIME, FILTER FM, ACC DECAY and DRIVE |
| **3** | WAVEFORM: saw or square |
| **4** | Display: pattern, tempo and clock. Shows a knob's value while you turn it |
| **5** | TEMPO: turns without end. A click opens the [settings](#7-settings) |
| **6** | VOLUME |
| **7** | Keyboard, C to C. The lights follow the notes that sound |
| **8** | OCT+ and OCT-: move the keyboard by an octave |
| **9** | PLAY, REC, PATTERN, COPY, LENGTH |
| **10** | SHIFT, ACCENT, SLIDE, TIE, REST |
| **11** | The 16 steps |

The jack names along the top belong to the hardware. They do nothing here.

### With the mouse

| | |
|---|---|
| **Knob** | Drag up or down. Hold Shift on the computer's keyboard for fine steps. Double-click for the starting value. The wheel works too |
| **WAVEFORM** | Click to switch |
| **TEMPO** | Drag, or use the wheel. Click to press it |
| **Button or key** | Click |
| **Hold a button down** | **Right-click** it. It stays down until you click it again, with either mouse button. On a Mac, a two-finger click or Control-click does the same |
| **Window size** | Drag the window's edge. The Audio Unit's panel has one size |

**Right-click is the one to remember.** On a knob it links a [MIDI controller](#knobs-on-a-midi-controller); on a button it holds. Many things need one button held while you press another, and a mouse can only press one at a time.
Where this manual says *hold*, right-click the button, do the rest, then right-click it again to let go.

SHIFT on the panel and the Shift key on the computer are different things.

## 4. Shaping the sound

| Knob | What it does | Start |
|---|---|---|
| **TUNE** | An octave down to an octave up, in semitones. The oscillator covers G0 to E5. A note that TUNE moves outside that jumps back by an octave | 0 |
| **CUTOFF** | How bright the sound is | 35 |
| **RESONANCE** | Makes the filter ring at the cutoff. Somewhere above 90 it whistles by itself | 70 |
| **ENV MOD** | How far each note opens the filter | 50 |
| **DECAY** | How fast the filter closes again: from 0.2 to 2 seconds | 35 |
| **ACCENT** | How much louder and brighter accented notes are. Accents close together build up | 60 |
| **SLIDE TIME** | How long a slide takes: from 60 ms to half a second | 0 |
| **FILTER FM** | Lets the oscillator shake the filter's cutoff, for a rougher sound | 0 |
| **ACC DECAY** | DECAY for accented notes. At 0 they are always short | 0 |
| **DRIVE** | Overdrive. Clean at 0 | 15 |
| **WAVEFORM** | Saw on the left, square on the right | saw |
| **VOLUME** | Output level. With a lot of DRIVE or ACCENT, turn it down if the track's meter goes over 0 dB | 50 |

### Settings to start from

Leave TUNE at 0. These were checked for level, so none of them should surprise your ears. Tweak from there.

| | CUTOFF | RES | ENV MOD | DECAY | ACCENT | SLIDE TIME | FILTER FM | ACC DECAY | DRIVE | WAVE | VOLUME |
|---|---|---|---|---|---|---|---|---|---|---|---|
| **Square bass** | 25 | 60 | 50 | 50 | 50 | 0 | 0 | 0 | 15 | square | 50 |
| **Soft bass** | 55 | 20 | 35 | 70 | 40 | 0 | 0 | 60 | 0 | saw | 80 |
| **Driven lead** | 35 | 86 | 70 | 45 | 90 | 0 | 0 | 0 | 70 | saw | 40 |
| **Rough** | 45 | 75 | 40 | 30 | 70 | 30 | 60 | 20 | 30 | saw | 50 |
| **Long sweeps** | 20 | 80 | 80 | 90 | 80 | 50 | 0 | 80 | 40 | saw | 40 |

To set an exact number, type it into the DAW's own list of the plugin's controls, if it has one.

## 5. Patterns

There are 64 patterns: banks A to D, 16 in each. A1 holds the demo, the rest are empty.

### Your first pattern

This one goes into A2. Leave the DAW stopped, so the keys you click can be heard.

1. **Choose the pattern.** Right-click PATTERN, click step 2, right-click PATTERN. The display shows A2.
2. **Switch steps on.** Click steps 1, 3, 4, 5, 7, 8, 9, 11, 12, 14 and 15. All of them play C2 for now.
3. **Raise three of them.** Right-click steps 4, 11 and 15, so all three are down. Click the upper **C** on the keyboard. Right-click the three steps again.

   ![Three steps held, the display showing step 4 and its note](images/plugin_hold.png)

4. **Set one note.** Right-click step 14, click **A#**, right-click step 14.
5. **Try the wheel.** Point at step 7 and turn the mouse wheel up three notches: D#2. No holding needed.
6. **Add accents.** Right-click ACCENT. The step lights now show where the accents are: nowhere. Click steps 4, 11 and 15, then right-click ACCENT.

   ![ACCENT held: the lights show the accents on steps 4, 11 and 15](images/plugin_accents.png)

7. **Add slides.** Right-click SLIDE, click steps 4 and 14, right-click SLIDE.
8. **Make the last note longer.** Right-click TIE, click step 16, right-click TIE.
9. Click **PLAY**.

The result:

| 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 | 12 | 13 | 14 | 15 | 16 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| C2 | | C2 | C3 | C2 | | D#2 | C2 | C2 | | C3 | C2 | | A#2 | C3 | tie |
| | | | accent, slide | | | | | | | accent | | | slide | accent | |

### What a step can hold

- **Note.** C1 to C5.
- **Accent.** Louder and brighter.
- **Slide.** Set it on the note that slides *away*. That note runs into the next one without a new attack.
- **Tie.** The note before carries on through this step.
- **Rest.** Silence.

### Changing steps

Everything can be changed while the pattern plays.

| To | Do this |
|---|---|
| Switch a step on or off | click it |
| Change its note | turn the wheel over it. Or hold it and click a key, or turn TEMPO |
| Move it by an octave | hold it, click OCT+ or OCT- |
| Give it an accent, slide, tie or rest | hold it, click ACCENT, SLIDE, TIE or REST. The same again takes the first three away |
| Do that to many steps | hold ACCENT, SLIDE, TIE or REST and click the steps. The step lights show where it is set |
| Change several steps at once | hold them all, then do any of the above |
| Set the pattern's length | hold LENGTH, click the last step |

While you hold a step, the display shows its note, accent and slide.

### Whole patterns

| To | Do this |
|---|---|
| Choose a pattern | hold PATTERN, click a step, let go. OCT+ and OCT- change the bank meanwhile |
| Chain up to 16 patterns | hold PATTERN, click several steps in order, let go. The chain repeats until you choose a single pattern |
| Copy the current pattern | hold COPY, click where to. OCT+ and OCT- change the bank. What was there is gone |
| Clear it | hold SHIFT, click COPY. The same again brings it back, until you clear or copy something else |
| Transpose what plays | hold SHIFT, click OCT+ or OCT-, up to two octaves each way. That button's light blinks while it is on |

While a pattern plays, a new choice waits for its end. The display shows what is NEXT.

### Recording a pattern

Click REC. Its light is on while it records. Notes can come from the panel's keys, from a MIDI keyboard through the DAW, or from notes on the track. Click REC again when you're done.

- **While the pattern runs,** each note goes to the nearest step. A long note becomes ties, overlapping notes get a slide, and velocity 100 and up an accent.
- **While it is stopped,** each note fills one step and moves on. The display shows the next one: REC AT 5. Click TIE or REST to fill a step with that. Hold ACCENT or SLIDE while
  you click a key to add it.

## 6. In a song

### Pattern or notes

The synth plays either its pattern or the notes on the track. It changes over by itself:

| | |
|---|---|
| **Pattern** | Runs whenever the song runs, locked to its tempo. It is counted from bar 1, so wherever you start, you hear the steps that belong there |
| **Notes on the track** | The first one that arrives while the song runs stops the pattern. The display says NOTES FROM HOST. From then on only the track plays |

**PLAY gives the song back to the pattern.** While the song runs, PLAY switches the pattern on and off for the song, and the project remembers that. While the song is
stopped, you can start and stop the pattern with PLAY to try it, and the song stays as it was. If PLAY is lit when the song starts, the pattern plays in the song.

To play over a running pattern, click keys on the panel. A held key takes over, and the pattern comes back when you let go. A MIDI keyboard counts as notes on the track,
so it stops the pattern, unless REC is lit.

**To play a second melody over the pattern,** put the synth on a second track as well: the first copy plays its pattern, and you play the second from your MIDI keyboard.
On the second copy, click PLAY once while the song runs, to switch its own pattern off. Then turn on that track's input monitoring; in REAPER, arm the track too. Nothing is recorded
unless you press record.

### Writing notes for it

- It plays one note at a time.
- **Accent:** velocity 100 or more. Many DAWs draw notes at 100, so if everything sounds accented, lower them.
- **Slide:** let a note overlap the next one.
- C1 to C5 are MIDI notes 24 to 72. Others are moved by octaves until they fit. Some DAWs call the same notes C0 to C4.
- Pitch bend does nothing.

### Automation

Every sound knob, WAVEFORM and VOLUME can be automated, and so can the pattern, from A1 to D16. A pattern change waits for the end of the one that plays. TEMPO follows the DAW, so it
isn't in the list.

### Knobs on a MIDI controller

![RESONANCE waiting for a controller, and the display after one moved](images/plugin_learn.png)

1. Send the controller's MIDI to the synth's track, as you would to play notes.
2. **Right-click a knob** on the panel, or the WAVEFORM switch. It blinks blue, and the display says LEARN and its name.
3. **Move a knob or slider on your controller.** The display shows the link, such as RESONANCE = CC 21, and the two move together from then on.

| | |
|---|---|
| **Give up** | Click anything on the panel. After half a minute it gives up by itself |
| **Remove a link** | Right-click the knob twice. The display says NO CC |
| **See a knob's link** | Right-click it. The display alternates between LEARN and NOW CC with the number. Click to leave it as it is |

A controller moves one knob: link it to another and the first one lets go. A linked knob jumps to where the controller is as soon as you move that. On controllers with endless
knobs, set them to send absolute values. TEMPO and the buttons can't be linked.

The links are saved with the project. To have yours in every project, save them in a preset in your DAW and make that the default.

Until you change them, these are linked:

| CC | 74 | 71 | 75 | 7 | 5 |
|---|---|---|---|---|---|
| | CUTOFF | RESONANCE | DECAY | VOLUME | SLIDE TIME |

In the DAW's list of parameters you may see 120 named MIDI CC. They carry the controllers to the synth. Automate the knobs instead.

### Getting the notes out

The plugin sends the pattern's notes, and those you click on the panel's keyboard, to its MIDI output. Record them to a track to edit them there, or play another instrument with them.
Accents go out at velocity 120, other notes at 80, and slides as overlapping notes. That is what the synth itself understands, so a recorded pattern plays back the same way.

### What the project saves

| Saved | Not saved |
|---|---|
| All knobs, all 64 patterns, the chosen pattern, the synth's tempo, both settings, the links to MIDI controllers, and whether the pattern runs with the song | Chains, the transposition, the keyboard's octave |

Each copy of the plugin has its own patterns. A preset saved in the DAW holds them too, so that is a way to carry patterns to another project. Loading one replaces all 64.

## 7. Settings

Click TEMPO to open the settings, turn it to change one, click again for the next. After the last one the display goes back to normal.

| | |
|---|---|
| **CLOCK FROM** | AUTO: the song's tempo while the song runs, the synth's own when it is stopped. This is the one to use<br>INTERNAL: always the synth's own tempo. The pattern doesn't start with the song, only with PLAY<br>HOST: only ever runs with the song. After PLAY it waits for the song to start<br>MIDI IN: for the hardware's jack. In the plugin the pattern never runs |
| **MIDI CHANNEL** | ALL, or 1 to 16. Notes on other channels are ignored. Notes go out on this channel, or on channel 1 when set to ALL |
| **PLUGIN 1.1** | The version |

**The synth's own tempo:** turn TEMPO while no settings are open, from 20 to 300 beats per minute. With SHIFT held on the panel it moves in tenths. While the display says EXT, the
tempo comes from the DAW.

## 8. When something is wrong

| | |
|---|---|
| **The DAW doesn't list it** | Check that you copied the folder `paraSynth One.vst3`, not only the file inside, and scan again. It needs a 64-bit DAW that loads VST3 |
| **The Mac DAW doesn't list it, or says it can't be opened** | Do step 3 of the [Mac install](#mac) and start the DAW again. If Logic still leaves it out, restart the Mac |
| **The song runs, the pattern doesn't** | Click PLAY while the song runs. If that doesn't help, set CLOCK FROM to AUTO, and check that the pattern on the display isn't empty |
| **PLAY is lit but nothing plays** | CLOCK FROM is set to HOST and the song is stopped, or it is set to MIDI IN |
| **The pattern stopped when I played my keyboard** | The notes took over. Click PLAY. To record into the pattern instead, click REC first |
| **Notes on the track are silent** | MIDI CHANNEL is set to another channel. Set it to ALL |
| **A knob on the controller does nothing** | Link it: right-click the knob on the panel, then move the one on the controller. If the display keeps saying LEARN, the controller's MIDI isn't reaching the track |
| **Every note is accented** | Velocities are 100 or more. Lower them |
| **The buttons act strangely, or a note hangs** | Something is still held by a right-click: look for a button drawn pressed, and click it. Closing the window also lets go of everything |
| **The pattern plays in the wrong octave** | It is transposed: the light over OCT+ or OCT- blinks. Hold SHIFT and click the other one |
| **High or low notes jump an octave** | TUNE pushes them past the oscillator's range. Turn TUNE back and move the notes instead |

## 9. At a glance

Hold = right-click, and right-click again to let go.

| | |
|---|---|
| Fine knob, starting value | Shift + drag, double-click |
| Step on or off | click |
| Step's note | wheel over it, or hold it + key |
| Accents, slides, ties, rests | hold the button + click steps |
| Choose a pattern | hold PATTERN + step |
| Chain | hold PATTERN + several steps |
| Bank | OCT+ and OCT- while PATTERN or COPY is held |
| Copy | hold COPY + step |
| Clear, and undo it | hold SHIFT + COPY |
| Length | hold LENGTH + last step |
| Transpose | hold SHIFT + OCT+ or OCT- |
| Tempo in tenths | hold SHIFT + TEMPO |
| Settings | click TEMPO |
| Give the song back to the pattern | PLAY |
| Link a knob to a controller | right-click the knob, move the controller |

How the sound is made, how close it is to the circuit, and how to build the plugin: [plugin/README.md](../plugin/README.md).

VST is a registered trademark of Steinberg Media Technologies GmbH.
