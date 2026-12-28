import os
GEN = os.path.dirname(os.path.abspath(__file__))
HW = os.path.dirname(GEN)
KICAD = os.environ.get("KICAD_DIR", r"C:\Program Files\KiCad\10.0")
SYMBOLS = os.path.join(KICAD, "share", "kicad", "symbols")
FOOTPRINTS = os.path.join(KICAD, "share", "kicad", "footprints")
PRETTY = os.path.join(HW, "parasynth.pretty")
PCB = os.path.join(HW, "main", "parasynth_main.kicad_pcb")
KICAD_CLI = os.path.join(KICAD, "bin", "kicad-cli.exe")
