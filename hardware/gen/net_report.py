"""Prints the spread (box around the pads) of the nets that must stay short, longest first."""
import pcbnew
import placement as pl
from paths import PCB

b = pcbnew.LoadBoard(PCB)
pads = {}
for f in b.GetFootprints():
    for p in f.Pads():
        pads.setdefault(p.GetNetname().lstrip("/"), []).append((f.GetReference()+("b" if f.IsFlipped() else ""), pcbnew.ToMM(p.GetPosition().x), pcbnew.ToMM(p.GetPosition().y)))
rows = []
for n in pl.TIGHT:
    q = [p for p in pads.get(n, []) if p[0][0] != "T" or p[0].startswith("TR")]
    if q:
        xs, ys = [p[1] for p in q], [p[2] for p in q]
        rows.append((round(max(xs)-min(xs)+max(ys)-min(ys), 1), n, " ".join(sorted({p[0] for p in q}))))
    else:
        rows.append((0, n, "NOT ON THE BOARD"))
for r in sorted(rows, reverse=True)[:32]:
    print(*r)
