"""Which board a script works on: 'main' (default) or 'control' among its arguments. pl is that board's floor plan."""
import importlib, os, sys
from paths import HW

NAME = "control" if "control" in sys.argv[1:] else "main"
pl = importlib.import_module("placement_"+NAME)
PCB = os.path.join(HW, NAME, f"parasynth_{NAME}.kicad_pcb")
