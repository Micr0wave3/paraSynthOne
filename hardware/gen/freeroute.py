"""Routes the main board with Freerouting (Java 25, freerouting-2.6.0.jar from github.com/freerouting/freerouting).
    set FREEROUTING_JAR=C:/tools/freerouting/freerouting-2.6.0.jar
    freeroute.py [--passes 40] [--import board.ses]
Run with KiCad's Python after gen_pcb.py. Freerouting reads a pour as a plane, so the pours on the signal layers come out
for the export and go back afterwards; In1 stays the solid GND plane and carries no tracks. GND pads reach it through vias,
many of them added by stitch.py once the routes are in."""
import os, shutil, subprocess, sys, time
import pcbnew
import gen_pcb, stitch
from paths import GEN, PCB

WORK = os.path.join(GEN, "_freerouting")
EDGE_UM, NECK_UM = 350, 150


def main():
    arg = lambda k, d: sys.argv[sys.argv.index(k)+1] if k in sys.argv else d
    os.makedirs(WORK, exist_ok=True)
    dsn, ses = os.path.join(WORK, "board.dsn"), os.path.join(WORK, "board.ses")
    b = pcbnew.LoadBoard(PCB)
    for t in list(b.GetTracks()):
        b.Delete(t)
    for z in list(b.Zones()):
        if z.GetZoneName() in gen_pcb.POURS:
            b.Delete(z)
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
    kinds = [t.GetClass() for t in b.GetTracks()]
    print(f"board saved: {kinds.count('PCB_TRACK')} track segments, {kinds.count('PCB_VIA')} vias")


if __name__ == "__main__":
    main()
