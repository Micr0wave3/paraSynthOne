"""Assembly drawings (every part number, both sides, nearly twice life size) and pictures of the main board, into docs/."""
import os, subprocess
from concurrent.futures import ThreadPoolExecutor
from paths import HW, KICAD_CLI, PCB

DOCS = os.path.join(HW, "..", "docs")
out = lambda *p: os.path.join(DOCS, *p)
JOBS = [["export", "pdf", "--layers", f"{s}.Fab,{s}.CrtYd,Edge.Cuts", "--sketch-pads-on-fab-layers", "--mode-single", "--black-and-white", "--scale", "1.9",
         *(["--mirror"] if s == "B" else []), "-o", out("assembly", f"main_{n}.pdf"), PCB] for s, n in (("F", "top"), ("B", "underside"))]
JOBS += [["render", "--side", s, "-w", "1500", "--height", "1500", "-o", out("images", f"main_{n}.png"), PCB] for s, n in (("top", "top"), ("bottom", "underside"))]


def run(a):
    r = subprocess.run([KICAD_CLI, "pcb", *a], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout+r.stderr


if __name__ == "__main__":
    for d in ("assembly", "images"):
        os.makedirs(out(d), exist_ok=True)
    with ThreadPoolExecutor(4) as ex:
        list(ex.map(run, JOBS))
    print("drawings and pictures written")
