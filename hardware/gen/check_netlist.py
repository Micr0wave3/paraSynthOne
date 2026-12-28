"""KiCad reads each drawing back: its netlist must equal the design pin for pin, and the electrical rule check
must be clean. Exit code 0 = OK."""
import json, os, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
import control_board, main_board, sexp
from paths import HW, KICAD_CLI
from sexp import find, find1


# reviewed warnings: (type, text) -> why it is fine
EXPECTED = {("pin_to_pin", f"Symbol {pin}"): why for why, pins in {
    "the accent switch's off position is grounded on purpose": ["U16 Pin 1 [B1, Bidirectional, Line]"],
    "the spare switch section is grounded": ["U11 Pin 1 [B1, Bidirectional, Line]", "U11 Pin 2 [B0, Bidirectional, Line]",
                                              "U11 Pin 15 [B, Bidirectional, Line]"]}.items() for pin in pins}


def sch_path(board):
    return os.path.join(HW, board.name.split("_")[1], board.name+".kicad_sch")


def cli(*args):
    r = subprocess.run([KICAD_CLI, *args], capture_output=True, text=True)
    if r.returncode not in (0, 5):                      # 5: violations found, reported below
        raise RuntimeError(r.stdout+r.stderr)


def export(board):
    """{net: {(ref, pin)}} and {ref: (value, symbol)} as KiCad reads them from the drawing."""
    with tempfile.TemporaryDirectory() as d:
        out = os.path.join(d, "n.net")
        cli("sch", "export", "netlist", "--format", "kicadsexpr", "-o", out, sch_path(board))
        t = sexp.parse(open(out, encoding="utf-8").read())
    nets = {}
    for n in find(find1(t, "nets"), "net"):
        nodes = {(find1(x, "ref")[1], find1(x, "pin")[1]) for x in find(n, "node") if not find1(x, "ref")[1].startswith("#")}
        name = find1(n, "name")[1].lstrip("/")
        if nodes and not name.startswith("unconnected-"):
            nets[name] = nodes
    return nets, {find1(c, "ref")[1]: (find1(c, "value")[1], find1(find1(c, "libsource"), "part")[1]) for c in find(find1(t, "components"), "comp")}


def erc(board):
    with tempfile.TemporaryDirectory() as d:
        out = os.path.join(d, "erc.json")
        cli("sch", "erc", "--format", "json", "--severity-all", "-o", out, sch_path(board))
        rep = json.load(open(out, encoding="utf-8"))
    return [(v["severity"], v["type"], "; ".join(i["description"] for i in v.get("items", [])))
            for s in rep.get("sheets", []) for v in s.get("violations", [])]


def main():
    bad = 0
    with ThreadPoolExecutor(4) as ex:
        jobs = [(b, ex.submit(export, b), ex.submit(erc, b)) for b in (main_board.BOARD, control_board.BOARD)]
        for b, n, e in jobs:
            got, values = n.result()
            want = {k: set(v) for k, v in b.netmap().items()}
            errs = [f"net {k}: missing {sorted(want.get(k, set())-got.get(k, set()))}, extra {sorted(got.get(k, set())-want.get(k, set()))}"
                    for k in sorted(want.keys() | got.keys()) if want.get(k) != got.get(k)]
            errs += [f"{p['ref']}: drawn as {values.get(p['ref'])}, designed as {p['value']}" for p in b.parts
                     if values.get(p["ref"], ("",))[0] != p["value"]]
            viol = [v for v in e.result() if not any(v[1] == t and x in v[2] for t, x in EXPECTED)]
            for v in errs[:20]+[" ".join(x) for x in viol[:40]]:
                print("  ", v)
            hard = [v for v in viol if v[0] == "error"]
            print(f"{b.name}: {len(got)} nets, {len(errs)} differences; ERC {len(hard)} errors, {len(viol)-len(hard)} unexpected warnings")
            bad += len(errs)+len(viol)
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
