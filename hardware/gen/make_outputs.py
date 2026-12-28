"""Everything to order and to open elsewhere, from the routed boards:
  hardware/fab/<board>_gerbers.zip     gerbers and drills; the paste layer in it is the stencil
  hardware/fab/stencil_both_boards.zip one stencil for both boards (make_stencil.py)
  hardware/step/parasynth_<board>.step the board with all its parts
Run with KiCad's Python after check_pcb.py. join_boards.py then puts both boards together."""
import importlib, os, re, shutil, subprocess, tempfile, zipfile
import make_stencil
from concurrent.futures import ThreadPoolExecutor
from paths import HW, KICAD_CLI

LAYERS = {"main": ["F.Cu", "In1.Cu", "In2.Cu", "B.Cu"], "control": ["F.Cu", "B.Cu"]}
SIDES = ["F.Paste", "B.Paste", "F.SilkS", "B.SilkS", "F.Mask", "B.Mask", "Edge.Cuts"]


def cli(*a):
    with tempfile.TemporaryDirectory() as own:                       # KiCad gives every STEP export the same temporary name in the current folder
        r = subprocess.run([KICAD_CLI, "pcb", "export", *a], capture_output=True, text=True, cwd=own)
    if r.returncode:
        raise SystemExit(" ".join(a[:2])+":\n"+r.stdout+r.stderr)
    return r.stdout+r.stderr


def gerbers(board):
    pcb = os.path.join(HW, board, f"parasynth_{board}.kicad_pcb")
    with tempfile.TemporaryDirectory() as t:
        cli("gerbers", "-l", ",".join(LAYERS[board]+SIDES), "--subtract-soldermask", "--no-x2", "--no-netlist", "-o", t+"/", pcb)
        cli("drill", "--format", "excellon", "--excellon-units", "mm", "--excellon-zeros-format", "decimal", "--excellon-oval-format", "alternate",
            "--excellon-separate-th", "-o", t+"/", pcb)
        files = sorted(f for f in os.listdir(t) if not f.endswith(".gbrjob"))
        for l in LAYERS[board]+SIDES:
            assert any("-"+l.replace(".SilkS", ".Silkscreen").replace(".", "_")+"." in f for f in files), (l, files)
        assert sum(f.endswith(".drl") for f in files) == 2, files
        with zipfile.ZipFile(os.path.join(HW, "fab", board+"_gerbers.zip"), "w", zipfile.ZIP_DEFLATED) as z:
            for f in files:
                info = zipfile.ZipInfo(f, (2026, 1, 1, 0, 0, 0)); info.compress_type = zipfile.ZIP_DEFLATED
                z.writestr(info, open(os.path.join(t, f), "rb").read())
        paste = {s: len(re.findall(r"^X.*D03\*|^G37\*", open(next(os.path.join(t, f) for f in files if f"-{s}_Paste." in f)).read(), re.M)) for s in "FB"}
    return f"{board}: {len(files)} files, paste openings front {paste['F']}, underside {paste['B']}"


def step(board):
    out = os.path.join(HW, "step", f"parasynth_{board}.step")
    pl = importlib.import_module("placement_"+board)
    log = cli("step", "--subst-models", "--force", "--user-origin", f"{pl.OX}x{pl.OY}mm", "-o", out, os.path.join(HW, board, f"parasynth_{board}.kicad_pcb"))
    bad = [l for l in log.splitlines() if re.search(r"could not|not found|failed|no model|cannot", l, re.I)]
    if bad:
        raise SystemExit("\n".join(bad))
    return f"{board}: STEP {os.path.getsize(out)/1e6:.1f} MB"


if __name__ == "__main__":
    for d in ("fab", "step"):
        os.makedirs(os.path.join(HW, d), exist_ok=True)
    with ThreadPoolExecutor(4) as ex:
        for r in [ex.submit(f, b) for f in (gerbers, step) for b in LAYERS]:
            print(r.result())
    make_stencil.main()
