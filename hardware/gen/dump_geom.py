"""Reads every footprint's courtyard and pads for the placer. Run with KiCad's Python: dump_geom.dump(board) -> dict."""
import os
import pcbnew
from kilib import fp_dir

mm = pcbnew.ToMM


def dump(board):
    out, cache = {}, {}
    for p in board.parts:
        if p["fp"] not in cache:
            lib, name = p["fp"].split(":")
            fp = pcbnew.FootprintLoad(fp_dir(lib), name)
            cy = fp.GetCourtyard(pcbnew.F_CrtYd)
            bb = cy.BBox() if cy.OutlineCount() else fp.GetBoundingBox(False)
            pads = [(q.GetNumber(), mm(q.GetPosition().x), mm(q.GetPosition().y), mm(q.GetBoundingBox().GetWidth()), mm(q.GetBoundingBox().GetHeight()),
                     q.GetAttribute() in (pcbnew.PAD_ATTRIB_PTH, pcbnew.PAD_ATTRIB_NPTH)) for q in fp.Pads()]
            cache[p["fp"]] = (tuple(map(mm, (bb.GetLeft(), bb.GetTop(), bb.GetRight(), bb.GetBottom()))), pads)
        out[p["ref"]] = cache[p["fp"]]
    return out


if __name__ == "__main__":
    from collections import Counter
    import main_board
    b = main_board.BOARD
    g = dump(b)
    area, count = Counter(), Counter()
    for p in b.parts:
        x1, y1, x2, y2 = g[p["ref"]][0]
        area[p["kind"]] += (x2-x1)*(y2-y1); count[p["kind"]] += 1
    for k, a in area.most_common():
        print(f"{k:10} {count[k]:4} {a:7.0f} mm2")
    print("total", round(sum(area.values())))
    rails = {n for n in b.netmap() if n.startswith("+") or n in ("R6O", "R6E")}
    prev = None
    for p in b.parts:
        if p["ref"][0] == "C" and p["nets"]["2"] == "GND" and p["nets"]["1"] in rails:
            print(p["ref"], p["value"], p["nets"]["1"], "|", next(iter(p["units"].values()))[:24], "| after", prev)
        elif p["ref"][0] in "U":
            prev = p["ref"]+" "+p["kind"]
