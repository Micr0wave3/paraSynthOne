"""Assembly drawings (every part number, both sides, nearly twice life size) and pictures of each routed board, into docs/."""
import os, subprocess
from concurrent.futures import ThreadPoolExecutor
from paths import HW, KICAD_CLI

DOCS = os.path.join(HW, "..", "docs")
out = lambda *p: os.path.join(DOCS, *p)
JOBS = []
for board, scale in (("main", "1.9"), ("control", "1.15")):
    pcb = os.path.join(HW, board, f"parasynth_{board}.kicad_pcb")
    w, h = ("1500", "1500") if board == "main" else ("2350", "1250")  # the renderer fits the height
    if os.path.exists(pcb):
        JOBS += [["export", "pdf", "--layers", f"{s}.Fab,{s}.CrtYd,Edge.Cuts", "--sketch-pads-on-fab-layers", "--mode-single", "--black-and-white", "--scale", scale,
                  *(["--mirror"] if s == "B" else []), "-o", out("assembly", f"{board}_{n}.pdf"), pcb] for s, n in (("F", "top"), ("B", "underside"))]
        JOBS += [["render", "--side", s, "--zoom", "1" if board == "main" else "1.85", "-w", w, "--height", h, "-o", out("images", f"{board}_{n}.png"), pcb] for s, n in (("top", "top"), ("bottom", "underside"))]


def run(a):
    r = subprocess.run([KICAD_CLI, "pcb", *a], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout+r.stderr


if __name__ == "__main__":
    for d in ("assembly", "images"):
        os.makedirs(out(d), exist_ok=True)
    with ThreadPoolExecutor(4) as ex:
        list(ex.map(run, JOBS))
    print("drawings and pictures written")
