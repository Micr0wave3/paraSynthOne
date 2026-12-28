"""Pins of KiCad symbols and pads of KiCad footprints."""
import functools, os, re
import sexp
from sexp import find, find1
from paths import SYMBOLS, FOOTPRINTS, PRETTY


@functools.lru_cache(None)
def _symlib(name):
    t = sexp.parse(open(os.path.join(SYMBOLS, name + ".kicad_sym"), encoding="utf-8").read())
    return {s[1]: s for s in find(t, "symbol")}


@functools.lru_cache(None)
def symbol_pins(lib_id):
    """{pin number: (unit, name, type)}. Unit 0 means common to every unit."""
    lib, name = lib_id.split(":")
    s = _symlib(lib)[name]
    ext = find1(s, "extends")
    if ext:
        s = _symlib(lib)[ext[1]]
    return {find1(p, "number")[1]: (int(re.search(r"_(\d+)_\d+$", u[1])[1]), find1(p, "name")[1], str(p[1]))
            for u in find(s, "symbol") for p in find(u, "pin")}


def fp_dir(lib):
    return PRETTY if lib == "parasynth" else os.path.join(FOOTPRINTS, lib + ".pretty")


@functools.lru_cache(None)
def footprint_pads(fp_id):
    """{pad name: [(x, y), ...]}"""
    lib, name = fp_id.split(":")
    t = sexp.parse(open(os.path.join(fp_dir(lib), name + ".kicad_mod"), encoding="utf-8").read())
    out = {}
    for p in find(t, "pad"):
        if p[1]:
            at = find1(p, "at")
            out.setdefault(p[1], []).append((float(at[1]), float(at[2])))
    return out
