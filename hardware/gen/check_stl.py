"""Checks the printable files: every edge shared by exactly two triangles, right way out, fits a 256 mm bed. Run with KiCad's Python (numpy)."""
import glob, os, sys
import numpy as np
from paths import HW
bad = 0
for f in sorted(glob.glob(os.path.join(HW, "case", "*.stl"))):
    raw = open(f, "rb").read()
    if raw[:5] == b"solid" and b"facet" in raw[:300]:
        v = np.array([l.split()[1:] for l in raw.decode().splitlines() if "vertex" in l], float).reshape(-1, 3, 3)
    else:
        v = np.frombuffer(raw[84:], np.dtype([("n", "<3f4"), ("v", "<9f4"), ("a", "<u2")]))["v"].reshape(-1, 3, 3).astype(float)
    _, idx = np.unique(np.round(v.reshape(-1, 3), 4), axis=0, return_inverse=True)
    t = idx.reshape(-1, 3); t = t[(t[:, 0] != t[:, 1]) & (t[:, 1] != t[:, 2]) & (t[:, 0] != t[:, 2])]
    e = np.concatenate([t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]]).astype(np.int64)
    n = idx.max()+1
    fwd, back = np.sort(e[:, 0]*n+e[:, 1]), np.sort(e[:, 1]*n+e[:, 0])
    closed = np.array_equal(fwd, back)
    vol = np.einsum("ij,ij->i", v[:, 0], np.cross(v[:, 1], v[:, 2])).sum()/6
    size = np.ptp(v.reshape(-1, 3), axis=0)
    ok = closed and vol > 0 and max(size[:2]) <= 250 and abs(v[..., 2].min()) < 0.02
    bad += not ok
    print(f"{'ok ' if ok else 'BAD'} {os.path.basename(f):22s} {size[0]:6.1f} x {size[1]:5.1f} x {size[2]:4.1f} mm, {len(t)} triangles, {vol/1000:.1f} cm3{'' if closed else ', NOT CLOSED'}")
sys.exit(f"{bad} files bad" if bad else 0)
