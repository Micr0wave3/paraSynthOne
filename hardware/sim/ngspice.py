"""Runs netlists in KiCad's bundled ngspice. Every run gets its own process, so runs can go in parallel
and a crash or leftover state in one can't affect another.

    data = run(netlist, "tran 1u 10m")      ->  {"time": array, "out": array, ...}
"""
import ctypes, os, pickle, subprocess, sys
import numpy as np

KICAD_BIN = os.path.join(os.environ.get("KICAD_DIR", r"C:\Program Files\KiCad\10.0"), "bin")
OPTIONS = ".options reltol=1e-4 abstol=1e-13 vntol=1e-7 gmin=1e-14 method=gear itl1=500 itl4=100"


class SimError(RuntimeError):
    pass


def run(netlist, *commands, timeout=110, reltol=1e-4):
    from models import LIB
    text = "\n".join(["* paraSynth One", OPTIONS.replace("reltol=1e-4", f"reltol={reltol}"), LIB, netlist, ".end"])
    p = subprocess.run([sys.executable, os.path.abspath(__file__)], input=pickle.dumps((text, commands)),
                       capture_output=True, timeout=timeout)
    if p.returncode or not p.stdout:
        raise SimError(p.stderr.decode("utf-8", "replace")[-3000:])
    return pickle.loads(p.stdout)


class _Vec(ctypes.Structure):
    _fields_ = [("name", ctypes.c_char_p), ("type", ctypes.c_int), ("flags", ctypes.c_short),
                ("real", ctypes.POINTER(ctypes.c_double)), ("comp", ctypes.POINTER(ctypes.c_double)),
                ("length", ctypes.c_int)]


def _child():
    text, commands = pickle.loads(sys.stdin.buffer.read())
    os.add_dll_directory(KICAD_BIN)
    ng = ctypes.CDLL(os.path.join(KICAD_BIN, "ngspice.dll"))
    log = []
    SEND = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_void_p)
    EXIT = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_int, ctypes.c_bool, ctypes.c_bool, ctypes.c_int, ctypes.c_void_p)
    send = SEND(lambda s, i, u: log.append(s.decode("utf-8", "replace")) or 0)
    stat = SEND(lambda s, i, u: 0)
    stop = EXIT(lambda code, now, quit_, i, u: os._exit(3))
    ng.ngSpice_Init(send, stat, stop, None, None, None, None)

    def fail(why):
        sys.stderr.write(why + "\n" + "\n".join(x for x in log if "spinit" not in x))
        sys.stderr.flush()
        os._exit(1)

    lines = [x.encode() for x in text.split("\n")]
    if ng.ngSpice_Circ((ctypes.c_char_p * (len(lines) + 1))(*lines, None)):
        fail("netlist rejected")
    for c in commands:
        if ng.ngSpice_Command(c.encode()):
            fail("command failed: " + c)
    bad = [x for x in log if any(w in x.lower() for w in ("error", "aborted", "singular matrix", "timestep too small"))]
    ng.ngSpice_CurPlot.restype = ctypes.c_char_p
    ng.ngSpice_AllVecs.restype = ctypes.POINTER(ctypes.c_char_p)
    ng.ngGet_Vec_Info.restype = ctypes.POINTER(_Vec)
    plot = ng.ngSpice_CurPlot()
    if plot == b"const" or bad:
        fail("no result")
    out, names, i = {}, ng.ngSpice_AllVecs(plot), 0
    while names[i]:
        v = ng.ngGet_Vec_Info(plot + b"." + names[i]).contents
        if v.real:
            a = np.ctypeslib.as_array(v.real, (v.length,)).copy()
        else:
            a = np.ctypeslib.as_array(v.comp, (v.length * 2,)).copy().view(complex)
        out[names[i].decode().lower()] = a
        i += 1
    sys.stdout.buffer.write(pickle.dumps(out))
    sys.stdout.flush()
    os._exit(0)


if __name__ == "__main__":
    _child()
