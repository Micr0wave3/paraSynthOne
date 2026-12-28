# Case, knobs and button caps

Written by `hardware/gen/gen_case.py` (CadQuery). 241 x 148 mm, 29.5 mm thick at the playing surface, 34 mm at the raised strip over the jacks.
Styled after early-1980s silver boxes: silver body, black print, slim keys with a round light above each.
The STL files already lie the way they print, with no supports. The STEP files are in the assembled position and line up with
`hardware/step/parasynth_boards.step`.

| File | Print | Material | Notes |
|---|---|---|---|
| `tray` | 1 | silver PETG or PLA | floor down |
| `lid` | 1 | same | face down |
| `bar` | 1 | same | cover over the jacks, face down |
| `lid_labels`, `bar_labels`, `knob_..._labels` | with their part | black | optional: all the black print, for a two-colour printer |
| `buttons_1` to `buttons_4` | 1 each | clear or natural PETG | upright. White keys and steps. 3 and 4 have only one row. PLA springs crack sooner |
| `buttons_black` | 1 | clear PETG, black on top | upright. The black keys: see below |
| `buttons_right` | 1 | clear or natural PETG | upright. OCT, PLAY to LENGTH, SHIFT to REST |
| `knob_pot` | 9 | silver | face down |
| `knob_dual` | 1 | silver | only for RESONANCE, whose shaft is 5 mm longer |
| `knob_encoder` | 1 | silver | TEMPO |
| `switch_cap` | 1 | silver | SAW / SQUARE |

0.2 mm layers, 3 walls, 20% infill. Every piece fits a 256 x 256 mm bed.

**Black print.** Lettering, dials, boxes and lines are 0.5 mm deep. With two colours, load the part and its `_labels` file together as one
object and give the labels black. With one colour, fill the recesses with black acrylic paint and wipe the surface clean.

**Keys.** For solid keys with clear lights, set a filament change at 4.2 mm on the `buttons` strips: clear PETG below, light grey or beige PETG above,
and **black PETG** above on `buttons_black`. Without it the keys glow too.

**Also needed:** 4 M3 heat-set inserts (4 mm long, for a 4.0 mm hole), 4 M3 x 12 mm countersunk screws, 4 stick-on feet up to 10 mm across.

## Checks

`gen_case.py` compares 278 pairs of pieces: every printed part against both boards and every other part, buttons and encoder pressed,
the switch at both ends, and the boards on their way into the tray and into the lid. None touch. `check_stl.py` confirms every file is a closed solid that fits the bed.

Nothing has been printed yet. The gaps (0.3 mm around buttons, 0.15 mm in knob bores) suit a tuned printer. **Print one `knob_pot` and
`buttons_3` first** and see that they fit before printing the rest.
