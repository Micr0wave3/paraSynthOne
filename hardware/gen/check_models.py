"""Lists every footprint on both boards whose 3D model is missing. Run with KiCad's Python."""
import os, sys
import pcbnew
from paths import HW, KICAD

bad, seen = {}, set()
for n in ("main", "control"):
    b = pcbnew.LoadBoard(os.path.join(HW, n, f"parasynth_{n}.kicad_pcb"))
    for f in b.GetFootprints():
        name = f.GetFPIDAsString()
        if name.startswith(("TestPoint", "MountingHole")):
            continue
        files = [m.m_Filename.replace("${KICAD10_3DMODEL_DIR}", os.path.join(KICAD, "share", "kicad", "3dmodels")).replace("${KIPRJMOD}", os.path.join(HW, n)) for m in f.Models()]
        seen.add(name)
        if not files or not all(os.path.exists(x) for x in files):
            bad.setdefault(name, []).append(f.GetReference())
for k, v in sorted(bad.items()):
    print("no model:", k, len(v), v[:4])
print(f"{len(seen)-len(bad)} of {len(seen)} part shapes have a 3D model")
sys.exit(bool(bad))
