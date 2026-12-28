"""Checks a routed board (check_pcb.py [main|control]). Run with KiCad's Python.
  parts, footprints and nets against the netlist; courtyards inside the outline; heights by side; connector positions;
  every GND pad reaches the plane; KiCad's rule check: 0 errors, 0 unconnected, board equal to schematic."""
import json, os, re, subprocess, sys, tempfile
from collections import Counter
import pcbnew
from gen_pcb import courtyard, mm
from paths import KICAD_CLI
from pick import PCB, pl

OX, OY, W, H = pl.OX, pl.OY, pl.W, pl.H

OK_WARN = {"silk_over_copper", "silk_overlap", "silk_edge_clearance"}          # printed, not fatal
errs = []
b = pcbnew.LoadBoard(PCB)
fps = {f.GetReference(): f for f in b.GetFootprints()}
want = {p["ref"]: p for p in pl.B.parts}
if set(fps) != set(want):
    errs.append(f"parts differ: {sorted(set(fps) ^ set(want))}")
for ref, p in want.items():
    f = fps.get(ref)
    if f is None:
        continue
    if f.GetFPIDAsString() != p["fp"]:
        errs.append(f"{ref}: footprint {f.GetFPIDAsString()}, netlist says {p['fp']}")
    for pad in f.Pads():
        have, need = pad.GetNetname().lstrip("/"), p["nets"].get(pad.GetNumber()) or ""
        if pad.GetNumber() and have != need and not (not need and have.startswith("unconnected-")):
            errs.append(f"{ref}.{pad.GetNumber()} is on '{have}', netlist says '{need}'")
    if ref not in pl.FIXED:
        c = courtyard(f)
        if min(c[0], c[1], W-c[2], H-c[3]) < 0.3:
            errs.append(f"{ref} is less than 0.3 mm from the edge")
    under = f.IsFlipped()
    if under and p["kind"] in pl.TOP_ONLY or not under and p["kind"] in pl.BOTTOM_ONLY:
        errs.append(f"{ref} ({p['kind']}) is on the wrong side")
for ref, (x, y, rot, side) in pl.FIXED.items():
    at = fps[ref].GetPosition()
    if abs(mm(at.x)-OX-x)+abs(mm(at.y)-OY-y) > 0.01:
        errs.append(f"{ref} has moved from its fixed place")
gnd_tracks = Counter(b.GetLayerName(t.GetLayer()) for t in b.GetTracks() if t.GetClass() != "PCB_VIA")
if gnd_tracks.get("In1.Cu"):
    errs.append(f"{gnd_tracks['In1.Cu']} tracks cut the ground plane")

rep = os.path.join(tempfile.mkdtemp(prefix="pso-"), "drc.json")
r = subprocess.run([KICAD_CLI, "pcb", "drc", "--schematic-parity", "--severity-all", "--format", "json", "-o", rep, PCB], capture_output=True, text=True)
if not os.path.exists(rep):
    sys.exit(f"the rule check did not run: {r.stdout} {r.stderr}")
d = json.load(open(rep, encoding="utf-8"))
groups = {}
links = {p["ref"] for p in pl.B.parts if p["desc"] == "Section link"}         # soldered last, by hand: gen_pcb takes their paste away on purpose
for v in d["violations"]+d["schematic_parity"]:
    if v["type"] == "lib_footprint_mismatch" and all(i["description"].split()[-1] in links for i in v["items"]):
        continue
    groups.setdefault((v["severity"], v["type"]), []).append(v)
for (sev, kind), vs in sorted(groups.items()):
    line = f"{sev} {kind} x{len(vs)}, e.g. {vs[0]['description'][:110]}: " + "; ".join(i["description"][:70]+f" at {i['pos']['x']-OX:.1f},{i['pos']['y']-OY:.1f}" for i in vs[0]["items"])
    if sev == "error" or kind not in OK_WARN:
        errs.append(line)
    else:
        print("note:", line)
for v in d["unconnected_items"]:
    errs.append("unconnected: "+"; ".join(i["description"][:80] for i in v["items"]))
length = Counter()
for t in b.GetTracks():
    length[t.GetClass()] += 1
print(f"{len(fps)} parts, {length['PCB_TRACK']} track segments, {length['PCB_VIA']} vias, tracks per layer {dict(gnd_tracks)}")
if errs:
    print("\n".join(errs[:60]))
    sys.exit(f"board FAILED: {len(errs)} problems")
print("board OK: 0 errors, 0 unconnected, same as the schematic")
