"""Routes a board with Freerouting (Java 25, freerouting-2.6.0.jar from github.com/freerouting/freerouting).
    set FREEROUTING_JAR=C:/tools/freerouting/freerouting-2.6.0.jar
    freeroute.py [main|control] [--passes 40] [--import board.ses]
Run with KiCad's Python after gen_pcb.py. Freerouting reads a pour as a plane, so the pours on the signal layers come out
for the export and go back afterwards; on four layers In1 stays the
solid GND plane and carries no tracks. On two layers GND is routed as tracks first, so no pad depends on the pour alone. GND pads reach it through vias,
many of them added by stitch.py once the routes are in."""
import json, os, re, shutil, subprocess, sys, time
import pcbnew
import gen_pcb, stitch
from paths import GEN, KICAD_CLI
from pick import NAME, PCB, pl

WORK = os.path.join(GEN, "_freerouting")
EDGE_UM, NECK_UM = 350, 150


def faults(kind):
    rep = os.path.join(WORK, NAME+"-drc.json")
    subprocess.run([KICAD_CLI, "pcb", "drc", "--severity-all", "--format", "json", "-o", rep, PCB], capture_output=True)
    with open(rep, encoding="utf-8") as f:
        return [v for v in json.load(f)["violations"] if v["type"] == kind]


def starved():
    return [(i["pos"]["x"], i["pos"]["y"], re.search(r"layer (\S+?);", v["description"])[1]) for v in faults("starved_thermal") for i in v["items"] if "pad" in i["description"].lower()]


def loose(b):
    """Ground vias that a released pour has left without a use: taken out."""
    at = {(i["pos"]["x"], i["pos"]["y"]) for v in faults("via_dangling") for i in v["items"]}
    vias = [t for t in b.GetTracks() if t.GetClass() == "PCB_VIA" and t.GetNetname() == "GND" and any(abs(gen_pcb.mm(t.GetPosition().x)-x)+abs(gen_pcb.mm(t.GetPosition().y)-y) < 0.01 for x, y in at)]
    for t in vias:
        b.Delete(t)
    return len(vias)


def release(b, x, y, layer, half=1.0):
    z = pcbnew.ZONE(b)
    z.SetIsRuleArea(True); z.SetLayer(b.GetLayerID(layer)); z.SetZoneName("no pour")
    z.SetDoNotAllowZoneFills(True)
    for f in (z.SetDoNotAllowTracks, z.SetDoNotAllowVias, z.SetDoNotAllowPads, z.SetDoNotAllowFootprints):
        f(False)
    ol = z.Outline(); ol.NewOutline()
    for dx, dy in ((-half, -half), (half, -half), (half, half), (-half, half)):
        ol.Append(pcbnew.VECTOR2I(pcbnew.FromMM(x+dx), pcbnew.FromMM(y+dy)))
    b.Add(z)


def main():
    arg = lambda k, d: sys.argv[sys.argv.index(k)+1] if k in sys.argv else d
    os.makedirs(WORK, exist_ok=True)
    dsn, ses = os.path.join(WORK, NAME+".dsn"), os.path.join(WORK, NAME+".ses")
    b = pcbnew.LoadBoard(PCB)
    for t in list(b.GetTracks()):
        b.Delete(t)
    for z in list(b.Zones()):
        if z.GetZoneName() in gen_pcb.POURS or z.GetZoneName() == "no pour":
            b.Delete(z)
    if pl.LAYERS == 4:
        b.SetLayerType(pcbnew.In1_Cu, pcbnew.LT_POWER)
    if not pcbnew.ExportSpecctraDSN(b, dsn):
        raise SystemExit("DSN export failed")
    given = arg("--import", None)
    if given:
        if os.path.abspath(given) != os.path.abspath(ses):
            shutil.copyfile(given, ses)
    else:
        jar = os.environ.get("FREEROUTING_JAR")
        if not jar or not os.path.exists(jar):
            raise SystemExit("set FREEROUTING_JAR to freerouting-2.6.0.jar")
        if os.path.exists(ses):
            os.remove(ses)
        t0 = time.time()
        r = subprocess.run([os.environ.get("JAVA") or "java", "-jar", jar, "-de", dsn, "-do", ses, f"--router.autorouter.max_passes={arg('--passes', '40')}",
                            "--gui.enabled=false", "--usage_and_diagnostic_data.disable_analytics=true",
                            f"--router.copper_to_edge_clearance_um={EDGE_UM}", f"--router.neck_width_um={NECK_UM}"], cwd=WORK)
        if r.returncode or not os.path.exists(ses):
            raise SystemExit(f"Freerouting failed (exit {r.returncode})")
        print(f"Freerouting done in {time.time()-t0:.0f} s", flush=True)
    if not pcbnew.ImportSpecctraSES(b, ses):
        raise SystemExit("SES import failed")
    b.BuildConnectivity()
    stitch.stitch(b)
    gen_pcb.pours(b)
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    gen_pcb.save(b)
    for _ in range(10):                           # a pour that grips a ground pin by one spoke is let go of; the pin has other ground
        weak, gone = starved(), loose(b)
        if not weak and not gone:
            break
        for x, y, layer in weak:
            release(b, x, y, layer)
        pcbnew.ZONE_FILLER(b).Fill(b.Zones())
        gen_pcb.save(b)
        print(f"{len(weak)} weak ground-pour connections released, {gone} idle ground vias taken out", flush=True)
    kinds = [t.GetClass() for t in b.GetTracks()]
    print(f"board saved: {kinds.count('PCB_TRACK')} track segments, {kinds.count('PCB_VIA')} vias")


if __name__ == "__main__":
    main()
