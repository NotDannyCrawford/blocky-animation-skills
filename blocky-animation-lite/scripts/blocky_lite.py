"""blocky_lite: a small software 3D renderer for blocky (cube-built) narrated videos.
Python 3 + numpy + Pillow only. No Blender, no GPU, no game assets: every texture is drawn in code.

A scene script imports this module, builds static sets once, writes one function per shot that
returns what is on screen at time t, and calls run(). See scene_template.py.

    python3 <scene>.py --out DIR --timing <episode>/vo [--scale 100]
        [--stills F1,F2,...]   several stills (frame numbers, 1-based)
        [--midstills]          one still per shot, at the middle of the shot
        [--check]              print where every sign and name tag lands on screen, per shot
        [--jobs N]             parallel frame workers for the full render (default: half the cores)
        [--aa 2]               2x supersampling (smoother edges, ~4x slower)

World: metres, z up, a block is 1 m, one texture pixel PX = 1/16 m. Characters face -y, so the
camera usually sits at -y looking toward +y. Rotations are Euler XYZ in DEGREES (applied X, then
Y, then Z, as in Blender). Hidden surfaces use a z-buffer, so boxes may intersect freely.
"""
import argparse
import json
import math
import os
import random
import sys
import time

import numpy as np
from PIL import Image

FPS = 30
W0, H0 = 1080, 1920
PX = 1 / 16
NEAR = 0.05

# ------------------------------------------------------------------ args (parsed once, on first use)
_ARGS = None


def args():
    global _ARGS
    if _ARGS is None:
        ap = argparse.ArgumentParser()
        ap.add_argument("--out", required=True)
        ap.add_argument("--timing", required=True, help="episode vo folder with timing.json + words.json")
        ap.add_argument("--scale", type=int, default=100)
        ap.add_argument("--stills", default="")
        ap.add_argument("--midstills", action="store_true")
        ap.add_argument("--check", action="store_true")
        ap.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) // 2))
        ap.add_argument("--aa", type=int, default=1)
        ap.add_argument("--quality", type=int, default=92)
        _ARGS = ap.parse_args()
    return _ARGS


# ------------------------------------------------------------------ timing
class Timing:
    """Shot timing from the voice track: line(i) = when script line i starts (1-based),
    word(i, "fishes", k=0) = when the k-th word of line i starting with that text is said."""

    def __init__(self, vo_dir):
        vo_dir = os.path.expanduser(vo_dir)
        self.tm = json.load(open(os.path.join(vo_dir, "timing.json")))
        self.words = json.load(open(os.path.join(vo_dir, "words.json")))
        self.end = self.tm["shots"][-1]

    def line(self, i):
        return self.tm["line_starts"][i - 1]

    def word(self, i, w, k=0):
        hits = [x for x in self.words if x["line"] == i and x["w"].lower().strip(".,?!'\"").startswith(w.lower())]
        if len(hits) <= k:
            raise KeyError(f"word {w!r} (#{k}) not in line {i}")
        return hits[k]["t0"]


def timing():
    return Timing(args().timing)


def fr(t):
    """Frame number (1-based) that a time falls on: the same rule the Blender scenes used."""
    return int(round(t * FPS)) + 1


# ------------------------------------------------------------------ animation helpers
def clamp(x, a=0.0, b=1.0):
    return a if x < a else b if x > b else x


def ramp(t, t0, t1):
    """0 before t0, 1 after t1, linear between."""
    if t1 <= t0:
        return 1.0 if t >= t1 else 0.0
    return clamp((t - t0) / (t1 - t0))


def ease(u):
    u = clamp(u)
    return u * u * (3 - 2 * u)


def lerp(a, b, u):
    if isinstance(a, (tuple, list)):
        return tuple(x + (y - x) * u for x, y in zip(a, b))
    return a + (b - a) * u


def keys(t, ks, smooth=True):
    """Piecewise interpolation through [(t0, v0), (t1, v1), ...]; v may be a number or a tuple.
    Holds the first value before t0 and the last after the end."""
    if t <= ks[0][0]:
        return ks[0][1]
    for (ta, va), (tb, vb) in zip(ks, ks[1:]):
        if t <= tb:
            u = ramp(t, ta, tb)
            return lerp(va, vb, ease(u) if smooth else u)
    return ks[-1][1]


def pop(t, t0, s=1.0, dur=0.2):
    """Scale for something popping in at t0: 0, overshoot to 1.15 s, settle at s."""
    if t < t0:
        return 0.0
    u = (t - t0) / dur
    if u >= 1:
        return s
    return s * (1.15 * ease(u * 2) if u < 0.5 else 1.15 - 0.15 * ease((u - 0.5) * 2))


def wave(t, period=1.0, amp=1.0, phase=0.0):
    return amp * math.sin(2 * math.pi * (t / period + phase))


# ------------------------------------------------------------------ colours and pixel textures
def hexrgb(h, k=1.0):
    """'#RRGGBB' -> (r, g, b) floats 0..1, optionally scaled by k."""
    h = h.lstrip("#")
    return tuple(min(1.0, int(h[i:i + 2], 16) / 255 * k) for i in (0, 2, 4))


def _rgb(c):
    if isinstance(c, str):
        return hexrgb(c)
    return c


def img(w, h, fn):
    """A w x h pixel texture. fn(x, y) -> (r, g, b) 0..1 or '#hex'; y = 0 is the TOP row."""
    a = np.zeros((h, w, 3), np.float32)
    for y in range(h):
        for x in range(w):
            a[y, x] = _rgb(fn(x, y))
    return a


def noisy(base, amt=0.12, seed=0):
    """fn(x, y) giving base colour with per-pixel brightness noise (the voxel look)."""
    base = _rgb(base)
    r = random.Random(seed)
    cache = {}

    def f(x, y):
        if (x, y) not in cache:
            k = 1 + (r.random() - 0.5) * 2 * amt
            cache[(x, y)] = tuple(min(1, c * k) for c in base)
        return cache[(x, y)]
    return f


class Mat:
    """A face material: flat colour or pixel texture. tile = metres one copy of the texture spans
    (repeat across big faces, e.g. 1.0 for blocks); None stretches it once over the face.
    emit 0..1: how much the face ignores lighting (1 = pure light: signs, windows, lamps).
    dark: a shadow decal, multiplies what is under it by this factor (blob shadows)."""
    _n = 0

    def __init__(self, color=None, tex=None, tile=None, emit=0.0, dark=None):
        self.rgb = np.array(_rgb(color), np.float32) if color is not None else None
        self.tex = tex
        self.tile = tile
        self.emit = emit
        self.dark = dark
        Mat._n += 1
        self.id = Mat._n
        if tex is not None:
            self.avg = tex.reshape(-1, 3).mean(0)


_flat_cache = {}


def flat(c, emit=0.0):
    k = (c, emit)
    if k not in _flat_cache:
        _flat_cache[k] = Mat(color=c, emit=emit)
    return _flat_cache[k]


def texmat(fn_or_arr, w=16, h=16, tile=None, emit=0.0):
    a = fn_or_arr if isinstance(fn_or_arr, np.ndarray) else img(w, h, fn_or_arr)
    return Mat(tex=a, tile=tile, emit=emit)


SHADOW = Mat(color=(0, 0, 0), dark=0.55)

# ------------------------------------------------------------------ standard block textures
_rng = random.Random(7)
GRASS, DIRT = hexrgb("#5DA03A"), hexrgb("#8A6142")
_dirt = noisy(DIRT, .16, 2)
_gs = noisy(GRASS, .14, 3)
_drip = [_rng.choice([2, 3, 3, 4, 5]) for _ in range(16)]
_bark = noisy("#6B4F2E", .15, 7)
_rings = noisy("#B48A55", .08, 8)
_lv = noisy("#3E8A2E", .3, 9)
_pl = noisy("#B98C55", .08, 10)
_wt = noisy("#17406E", .08, 60)
_as = noisy("#2E2F34", .08, 65)
_ww = noisy("#E6DCC4", .05, 67)
_wd = noisy("#7A4E2C", .06, 71)
_wk = noisy("#8E8C88", .06, 66)

T = {  # name -> Mat, one 16x16 texture per block, tiled 1 m
    "grass_top": texmat(noisy(GRASS, .14, 1), tile=1),
    "grass_side": texmat(lambda x, y: _gs(x, y) if y < _drip[x] else _dirt(x, y), tile=1),
    "dirt": texmat(noisy(DIRT, .16, 4), tile=1),
    "line": texmat(noisy("#EDEDE6", .05, 5), tile=1),
    "stone": texmat(noisy("#8C8C8C", .18, 6), tile=1),
    "log": texmat(lambda x, y: tuple(c * (.78 if x % 4 == 0 else 1) for c in _bark(x, y)), tile=1),
    "log_top": texmat(lambda x, y: tuple(c * (.8 if int(max(abs(x - 7.5), abs(y - 7.5))) % 3 == 0 else 1) for c in _rings(x, y)), tile=1),
    "leaves": texmat(lambda x, y: tuple(c * (.6 if (x * 7 + y * 13) % 11 == 0 else 1) for c in _lv(x, y)), tile=1),
    "plank": texmat(lambda x, y: tuple(c * (.7 if y % 4 == 3 or (x == (5 if (y // 4) % 2 else 12)) else 1) for c in _pl(x, y)), tile=1),
    "water": texmat(lambda x, y: tuple(c * (1.35 if (x + 2 * y) % 9 == 0 else 1) for c in _wt(x, y)), tile=1, emit=0.35),
    "sand": texmat(noisy("#B89E66", .12, 70), tile=1),
    "asphalt": texmat(noisy("#2E2F34", .08, 64), tile=1),
    "dash": texmat(lambda x, y: hexrgb("#E8C21E") if 6 <= y <= 9 and 2 <= x <= 13 else _as(x, y), tile=1),
    "walk": texmat(lambda x, y: tuple(c * (.8 if x == 0 or y == 0 else 1) for c in _wk(x, y)), tile=1),
    "wallw": texmat(lambda x, y: tuple(c * (.85 if x in (0, 15) or y in (0, 15) else 1) for c in _ww(x, y)), tile=1),
    "winl": texmat(lambda x, y: "#4A3A2A" if x in (0, 15) or y in (0, 15) or x in (7, 8) else "#FFC870", tile=1, emit=1.0),
    "roof": texmat(noisy("#3A3F48", .08, 68), tile=1),
    "wood": texmat(lambda x, y: tuple(c * (.75 if y % 5 == 4 else 1) for c in _wd(x, y)), tile=1),
}

# block type -> per-face materials: keys top / bottom / side / all
BLOCKS = {
    "grass": {"top": "grass_top", "bottom": "dirt", "side": "grass_side"},
    "log": {"top": "log_top", "bottom": "log_top", "side": "log"},
}
for _k in ("dirt", "line", "stone", "leaves", "plank", "water", "sand", "asphalt", "dash", "walk", "wallw", "winl", "roof", "wood"):
    BLOCKS[_k] = {"all": _k}
SEE_THROUGH = {"leaves", "water"}  # neighbours keep their faces next to these


def block(name, mat_or_fn, tile=1, emit=0.0, see_through=False):
    """Register a new block type with one texture on every face. mat_or_fn: Mat, array or fn(x,y)."""
    T[name] = mat_or_fn if isinstance(mat_or_fn, Mat) else texmat(mat_or_fn, tile=tile, emit=emit)
    BLOCKS[name] = {"all": name}
    if see_through:
        SEE_THROUGH.add(name)


# ------------------------------------------------------------------ pixel font (3x5)
FONT = {
    "A": ["010", "101", "111", "101", "101"], "B": ["110", "101", "110", "101", "110"], "C": ["011", "100", "100", "100", "011"],
    "D": ["110", "101", "101", "101", "110"], "E": ["111", "100", "110", "100", "111"], "F": ["111", "100", "110", "100", "100"],
    "G": ["011", "100", "101", "101", "011"], "H": ["101", "101", "111", "101", "101"], "I": ["111", "010", "010", "010", "111"],
    "J": ["001", "001", "001", "101", "010"], "K": ["101", "101", "110", "101", "101"], "L": ["100", "100", "100", "100", "111"],
    "M": ["101", "111", "111", "101", "101"], "N": ["110", "101", "101", "101", "101"], "O": ["010", "101", "101", "101", "010"],
    "P": ["110", "101", "110", "100", "100"], "Q": ["010", "101", "101", "110", "011"], "R": ["110", "101", "110", "101", "101"],
    "S": ["011", "100", "010", "001", "110"], "T": ["111", "010", "010", "010", "010"], "U": ["101", "101", "101", "101", "111"],
    "V": ["101", "101", "101", "101", "010"], "W": ["101", "101", "111", "111", "101"], "X": ["101", "101", "010", "101", "101"],
    "Y": ["101", "101", "010", "010", "010"], "Z": ["111", "001", "010", "100", "111"], "0": ["111", "101", "101", "101", "111"],
    "1": ["010", "110", "010", "010", "111"], "2": ["110", "001", "010", "100", "111"], "3": ["110", "001", "010", "001", "110"],
    "4": ["101", "101", "111", "001", "001"], "5": ["111", "100", "110", "001", "110"], "6": ["011", "100", "111", "101", "111"],
    "7": ["111", "001", "010", "010", "010"], "8": ["111", "101", "111", "101", "111"], "9": ["111", "101", "111", "001", "110"],
    ".": ["000", "000", "000", "000", "010"], "_": ["000", "000", "000", "000", "111"], " ": ["000", "000", "000", "000", "000"],
    "!": ["010", "010", "010", "000", "010"], "-": ["000", "000", "111", "000", "000"],
    "?": ["110", "001", "010", "000", "010"], "'": ["010", "010", "000", "000", "000"],
    ":": ["000", "010", "000", "010", "000"], "&": ["010", "101", "010", "101", "011"],
    "$": ["011", "110", "010", "011", "110"], ",": ["000", "000", "000", "010", "100"],
    "#": ["101", "111", "101", "111", "101"], "+": ["000", "010", "111", "010", "000"],
}


def text_rows(rows, w, h, bg, flip=False):
    """rows: [[(text, colour), ...], ...] centred as 3x5 pixel text on a w x h texture."""
    a = np.empty((h, w, 3), np.float32)
    a[:] = _rgb(bg)
    total = 5 * len(rows) + 2 * (len(rows) - 1)
    y = (h - total) // 2
    for segs in rows:
        n = sum(len(t) for t, _ in segs)
        x = (w - (n * 4 - 1)) // 2
        for t, col in segs:
            c = _rgb(col)
            for ch in t.upper():
                g = FONT.get(ch, FONT[" "])
                for cy in range(5):
                    for cx in range(3):
                        if g[cy][cx] == "1" and 0 <= y + cy < h and 0 <= x + cx < w:
                            a[y + cy, x + cx] = c
                x += 4
        y += 7
    return a[::-1, ::-1].copy() if flip else a


def text_size(rows, pad=2):
    n_ch = max(sum(len(t) for t, _ in r) for r in rows)
    return n_ch * 4 - 1 + 2 * pad, 5 * len(rows) + 2 * (len(rows) - 1) + 2 * pad


# ------------------------------------------------------------------ geometry: boxes and nodes
# Unit-cube face corners (BL, BR, TR, TL) seen from outside, so textures stay upright.
FACES = {
    "+x": [(1, 0, 0), (1, 1, 0), (1, 1, 1), (1, 0, 1)],
    "-x": [(0, 1, 0), (0, 0, 0), (0, 0, 1), (0, 1, 1)],
    "+y": [(1, 1, 0), (0, 1, 0), (0, 1, 1), (1, 1, 1)],
    "-y": [(0, 0, 0), (1, 0, 0), (1, 0, 1), (0, 0, 1)],
    "+z": [(0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)],
    "-z": [(0, 1, 0), (1, 1, 0), (1, 0, 0), (0, 0, 0)],
}
FKEYS = list(FACES)
_F_BL = np.array([FACES[k][0] for k in FKEYS], np.float64)
_F_BR = np.array([FACES[k][1] for k in FKEYS], np.float64)
_F_TL = np.array([FACES[k][3] for k in FKEYS], np.float64)


def face_mat(faces, k):
    if isinstance(faces, Mat):
        return faces
    m = faces.get(k)
    if m is None and k[1] in "xy":
        m = faces.get("side")
    if m is None and k == "+z":
        m = faces.get("top")
    if m is None and k == "-z":
        m = faces.get("bottom")
    if m is None:
        m = faces.get("all")
    if isinstance(m, str):
        m = T[m]
    return m


def rotm(rot):
    """Euler XYZ in degrees -> 3x3 matrix (Rz @ Ry @ Rx, as Blender)."""
    if not rot or (rot[0] == 0 and rot[1] == 0 and rot[2] == 0):
        return np.eye(3)
    x, y, z = (math.radians(v) for v in rot)
    cx, sx, cy, sy, cz, sz = math.cos(x), math.sin(x), math.cos(y), math.sin(y), math.cos(z), math.sin(z)
    Rx = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]])
    Ry = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
    Rz = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]])
    return Rz @ Ry @ Rx


class Box:
    """A box size=(sx, sy, sz) metres. faces: a Mat, or {"+x".."-z" / "side" / "top" / "bottom" / "all": Mat}.
    A face set to None is not drawn. pivot: where pos sits inside the box (0..1 per axis).
    label: give signs and name tags a label so --check reports them."""
    __slots__ = ("size", "faces", "pos", "rot", "pivot", "scale", "label")

    def __init__(self, size, faces, pos=(0, 0, 0), rot=(0, 0, 0), pivot=(0.5, 0.5, 0.5), scale=1.0, label=None):
        self.size, self.faces, self.pos, self.rot, self.pivot, self.scale, self.label = size, faces, pos, rot, pivot, scale, label


def pbox(sx, sy, sz, faces, pos=(0, 0, 0), rot=(0, 0, 0), pivot=(0.5, 0.5, 0.5), scale=1.0, label=None):
    """A Box sized in texture pixels (16 to the metre), like character parts."""
    return Box((sx * PX, sy * PX, sz * PX), faces, pos, rot, pivot, scale, label)


class Node:
    """A transform (pos, rot in degrees, uniform or (x, y, z) scale) over children (Boxes, Nodes)."""
    __slots__ = ("pos", "rot", "scale", "kids")

    def __init__(self, pos=(0, 0, 0), rot=(0, 0, 0), kids=(), scale=1.0):
        self.pos, self.rot, self.kids, self.scale = pos, rot, list(kids), scale

    def add(self, *k):
        self.kids.extend(k)
        return self


def _scale3(s):
    return np.diag(s if isinstance(s, (tuple, list)) else (s, s, s)).astype(np.float64)


class _Faces:
    """Flat face arrays: P0 (bottom-left corner), EU (to bottom-right), EV (to top-left), mats."""

    def __init__(self):
        self.P0, self.EU, self.EV, self.mats, self.labels = [], [], [], [], []

    def add_box(self, M, t, b):
        if b.scale == 0 or (isinstance(b.scale, (tuple, list)) and 0 in b.scale):
            return
        S = _scale3(b.scale) @ np.diag(b.size)
        R = M @ rotm(b.rot) @ S
        org = M @ np.asarray(b.pos, np.float64) + t - R @ np.asarray(b.pivot, np.float64)
        P0 = _F_BL @ R.T + org
        EU = (_F_BR - _F_BL) @ R.T
        EV = (_F_TL - _F_BL) @ R.T
        for i, k in enumerate(FKEYS):
            m = face_mat(b.faces, k)
            if m is None:
                continue
            self.P0.append(P0[i])
            self.EU.append(EU[i])
            self.EV.append(EV[i])
            self.mats.append(m)
        if b.label:
            corners = np.array([[x, y, z] for x in (0, 1) for y in (0, 1) for z in (0, 1)], np.float64) @ R.T + org
            self.labels.append((b.label, corners))

    def walk(self, item, M=np.eye(3), t=np.zeros(3)):
        if item is None:
            return
        if isinstance(item, (list, tuple)):
            for k in item:
                self.walk(k, M, t)
        elif isinstance(item, Box):
            self.add_box(M, t, item)
        elif isinstance(item, Node):
            if item.scale == 0:
                return
            M2 = M @ rotm(item.rot) @ _scale3(item.scale)
            t2 = M @ np.asarray(item.pos, np.float64) + t
            for k in item.kids:
                self.walk(k, M2, t2)
        elif isinstance(item, Mesh):
            self.P0.append(item.P0)
            self.EU.append(item.EU)
            self.EV.append(item.EV)
            self.mats.extend(item.mats)
            self.labels.extend(item.labels)
        else:
            raise TypeError(f"cannot draw {type(item)}")

    def arrays(self):
        def stack(lst):
            parts = [np.asarray(x, np.float64).reshape(-1, 3) for x in lst]
            return np.concatenate(parts) if parts else np.zeros((0, 3))
        return stack(self.P0), stack(self.EU), stack(self.EV), self.mats


class Mesh:
    """Static geometry baked once into face arrays (fast to draw every frame): bake(items)."""

    def __init__(self, P0, EU, EV, mats, labels=()):
        self.P0, self.EU, self.EV, self.mats, self.labels = P0, EU, EV, mats, list(labels)


def bake(*items):
    f = _Faces()
    f.walk(list(items))
    P0, EU, EV, mats = f.arrays()
    return Mesh(P0, EU, EV, mats, f.labels)


# ------------------------------------------------------------------ voxel worlds (greedy-merged faces)
class World:
    """Blocks on an integer grid: put(x, y, z, "grass"). mesh() merges every exposed face of the
    same block texture in the same plane into big rectangles, so a field is a handful of faces."""

    def __init__(self):
        self.b = {}

    def put(self, x, y, z, t):
        self.b[(x, y, z)] = t

    def fill(self, x0, x1, y0, y1, z0, z1, t):
        """Inclusive ranges."""
        for x in range(x0, x1 + 1):
            for y in range(y0, y1 + 1):
                for z in range(z0, z1 + 1):
                    self.b[(x, y, z)] = t

    def tree(self, x, y, z0, h=4):
        for z in range(z0, z0 + h):
            self.put(x, y, z, "log")
        for dx in range(-2, 3):
            for dy in range(-2, 3):
                for dz in (h - 2, h - 1):
                    if abs(dx) + abs(dy) < 4 and (dx, dy) != (0, 0):
                        self.put(x + dx, y + dy, z0 + dz, "leaves")
        for dx, dy in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)):
            self.put(x + dx, y + dy, z0 + h, "leaves")

    def mesh(self):
        N = {"+x": (1, 0, 0), "-x": (-1, 0, 0), "+y": (0, 1, 0), "-y": (0, -1, 0), "+z": (0, 0, 1), "-z": (0, 0, -1)}
        AX = {"x": 0, "y": 1, "z": 2}
        groups = {}
        for (x, y, z), t in self.b.items():
            spec = BLOCKS[t]
            for fk, n in N.items():
                nb = self.b.get((x + n[0], y + n[1], z + n[2]))
                if nb and (nb not in SEE_THROUGH or nb == t):
                    continue
                m = face_mat(spec, fk)
                a = AX[fk[1]]
                p = (x, y, z)
                ua, ub = [i for i in range(3) if i != a]
                groups.setdefault((fk, p[a], m.id), (m, set()))[1].add((p[ua], p[ub]))
        f = _Faces()
        for (fk, layer, _), (m, cells) in groups.items():
            a = AX[fk[1]]
            ua, ub = [i for i in range(3) if i != a]
            while cells:
                c0 = min(cells)
                i0, j0 = c0
                j1 = j0
                while (i0, j1 + 1) in cells:
                    j1 += 1
                i1 = i0
                while all((i1 + 1, j) in cells for j in range(j0, j1 + 1)):
                    i1 += 1
                for i in range(i0, i1 + 1):
                    for j in range(j0, j1 + 1):
                        cells.discard((i, j))
                pos, size = [0, 0, 0], [1, 1, 1]
                pos[a] = layer
                pos[ua], pos[ub] = i0, j0
                size[ua], size[ub] = i1 - i0 + 1, j1 - j0 + 1
                f.add_box(np.eye(3), np.zeros(3), Box(tuple(size), {fk: m, **{k: None for k in FKEYS if k != fk}}, pos=tuple(pos), pivot=(0, 0, 0)))
        P0, EU, EV, mats = f.arrays()
        return Mesh(P0, EU, EV, mats)


# ------------------------------------------------------------------ camera and looks
class Cam:
    """Perspective camera at pos looking at target. lens in mm on a 36 mm tall sensor (as Blender
    with vertical sensor fit): 30 is a normal shot, 50 tighter, 24 wide."""

    def __init__(self, pos, target, lens=30):
        self.pos = np.asarray(pos, np.float64)
        self.target = np.asarray(target, np.float64)
        self.lens = lens
        f = self.target - self.pos
        self.f = f / np.linalg.norm(f)
        r = np.cross(self.f, (0, 0, 1))
        if np.linalg.norm(r) < 1e-6:
            r = np.array([1.0, 0, 0])
        self.r = r / np.linalg.norm(r)
        self.u = np.cross(self.r, self.f)


def _n(v):
    v = np.asarray(v, np.float64)
    return v / np.linalg.norm(v)


# Each look: sky top/bottom, ambient, key light (direction TOWARD the light, colour), fill, fog
LOOKS = {
    "day": dict(sky=("#6FAEF5", "#BFE0FF"), amb=(0.55, 0.57, 0.62), key=((-0.35, -0.75, 0.6), (0.62, 0.6, 0.55)),
                fill=((0.8, 0.3, 0.2), (0.12, 0.13, 0.16)), fog=None, stars=False),
    "night": dict(sky=("#040818", "#1B2B52"), amb=(0.34, 0.37, 0.5), key=((-0.3, -0.8, 0.55), (0.42, 0.44, 0.55)),
                  fill=((0.8, 0.2, 0.3), (0.1, 0.1, 0.16)), fog=None, stars=True),
    "room": dict(sky=("#140E0A", "#241812"), amb=(0.5, 0.42, 0.36), key=((0.3, -0.8, 0.6), (0.6, 0.5, 0.38)),
                 fill=((-0.8, -0.2, 0.3), (0.14, 0.12, 0.1)), fog=None, stars=False),
    "deep": dict(sky=("#062448", "#1A5C96"), amb=(0.38, 0.52, 0.68), key=((0.1, -0.5, 0.9), (0.32, 0.42, 0.52)),
                 fill=((0.8, 0.3, 0.2), (0.06, 0.1, 0.14)), fog=("#0E3A6B", 4.0, 22.0, 0.85), stars=False),
}


def look(name, **over):
    """A copy of a look with some values changed, e.g. look("night", amb=(0.5, 0.5, 0.6))."""
    d = dict(LOOKS[name])
    d.update(over)
    return d


# ------------------------------------------------------------------ the rasterizer
class Frame:
    def __init__(self, W, H):
        self.W, self.H = W, H
        self.fb = np.zeros((H, W, 3), np.float32)
        self.zb = np.full((H, W), np.inf, np.float32)


def _sky(env, W, H):
    top, bot = (np.array(_rgb(c), np.float32) for c in env["sky"])
    g = np.linspace(0, 1, H, dtype=np.float32)[:, None]
    col = top[None, :] * (1 - g) + bot[None, :] * g
    return np.broadcast_to(col[:, None, :], (H, W, 3)).copy()


def _clip_near(cs):
    """Clip a polygon (camera-space points: x, y, depth) to depth >= NEAR."""
    out = []
    n = len(cs)
    for i in range(n):
        a, b = cs[i], cs[(i + 1) % n]
        ina, inb = a[2] >= NEAR, b[2] >= NEAR
        if ina:
            out.append(a)
        if ina != inb:
            u = (NEAR - a[2]) / (b[2] - a[2])
            out.append(a + (b - a) * u)
    return out


def render(cam, env, items, W, H):
    """Draw items (Boxes, Nodes, Meshes, lists) seen from cam in look env; returns HxWx3 uint8."""
    if isinstance(env, str):
        env = LOOKS[env]
    F = (H / 2) / (18.0 / cam.lens)  # focal length in pixels, 36 mm vertical sensor
    fc = _Faces()
    fc.walk(items)
    P0, EU, EV, mats = fc.arrays()
    fb = _sky(env, W, H)
    zb = np.full((H, W), np.inf, np.float32)
    nF = len(mats)
    if nF:
        C, fw, rt, up = cam.pos, cam.f, cam.r, cam.u
        Nrm = np.cross(EU, EV)
        Nl = np.linalg.norm(Nrm, axis=1)
        ok = Nl > 1e-12
        Nrm = Nrm / np.where(ok, Nl, 1)[:, None]
        rel = P0 - C
        ok &= np.einsum("ij,ij->i", Nrm, rel) < 0  # back-face cull
        corners = np.stack([P0, P0 + EU, P0 + EU + EV, P0 + EV], 1) - C  # (N,4,3)
        cz = corners @ fw
        cx = corners @ rt
        cy = corners @ up
        ok &= cz.max(1) > NEAR
        allin = cz.min(1) >= NEAR
        with np.errstate(divide="ignore", invalid="ignore"):
            sx = W / 2 + F * cx / cz
            sy = H / 2 - F * cy / cz
        x0 = np.where(allin, sx.min(1), -1e9)
        x1 = np.where(allin, sx.max(1), 1e9)
        y0 = np.where(allin, sy.min(1), -1e9)
        y1 = np.where(allin, sy.max(1), 1e9)
        ok &= (x1 >= 0) & (x0 <= W) & (y1 >= 0) & (y0 <= H)
        # lighting per face
        amb = np.array(env["amb"], np.float32)
        kd, kc = _n(env["key"][0]), np.array(env["key"][1], np.float32)
        fd, fcol = _n(env["fill"][0]), np.array(env["fill"][1], np.float32)
        with np.errstate(all="ignore"):
            lam_k = np.nan_to_num(np.clip(Nrm @ kd, 0, 1))
            lam_f = np.nan_to_num(np.clip(Nrm @ fd, 0, 1))
        ax = ((np.arange(W, dtype=np.float32) + 0.5 - W / 2) / F)
        by = ((np.arange(H, dtype=np.float32) + 0.5 - H / 2) / F)
        darks = []
        for i in np.nonzero(ok)[0]:
            m = mats[i]
            if m.dark is not None:
                darks.append(i)
                continue
            _draw_face(fb, zb, i, m, P0, EU, EV, Nrm, corners, cx, cy, cz, allin, x0, x1, y0, y1, F, W, H, ax, by,
                       C, fw, rt, up, amb + kc * lam_k[i] + fcol * lam_f[i])
        for i in darks:
            _draw_face(fb, zb, i, mats[i], P0, EU, EV, Nrm, corners, cx, cy, cz, allin, x0, x1, y0, y1, F, W, H, ax, by,
                       C, fw, rt, up, None)
    fog = env.get("fog")
    if fog:
        fcol = np.array(_rgb(fog[0]), np.float32)
        k = np.clip((zb - fog[1]) / (fog[2] - fog[1]), 0, 1) * fog[3]
        k[~np.isfinite(zb)] = 0
        fb = fb * (1 - k[..., None]) + fcol * k[..., None]
    return (np.clip(fb, 0, 1) * 255 + 0.5).astype(np.uint8)


def _draw_face(fb, zb, i, m, P0, EU, EV, Nrm, corners, cx, cy, cz, allin, x0, x1, y0, y1, F, W, H, ax, by, C, fw, rt, up, light):
    if allin[i]:
        bx0, bx1, by0, by1 = x0[i], x1[i], y0[i], y1[i]
    else:
        poly = _clip_near([np.array([cx[i, k], cy[i, k], cz[i, k]]) for k in range(4)])
        if len(poly) < 3:
            return
        pp = np.array(poly)
        px = W / 2 + F * pp[:, 0] / pp[:, 2]
        py = H / 2 - F * pp[:, 1] / pp[:, 2]
        bx0, bx1, by0, by1 = px.min(), px.max(), py.min(), py.max()
    X0, X1 = max(0, int(math.floor(bx0))), min(W, int(math.ceil(bx1)) + 1)
    Y0, Y1 = max(0, int(math.floor(by0))), min(H, int(math.ceil(by1)) + 1)
    if X1 <= X0 or Y1 <= Y0:
        return
    n, eu, ev, p0 = Nrm[i], EU[i], EV[i], P0[i]
    a = ax[X0:X1][None, :]
    b = by[Y0:Y1][:, None]
    # ray d = f + a r - b u ; t = n.(P0-C) / n.d ; hit = C + t d
    dn = np.float32(fw @ n) + np.float32(rt @ n) * a - np.float32(up @ n) * b
    with np.errstate(divide="ignore", invalid="ignore"):
        t = np.float32(n @ (p0 - C)) / dn
    leu, lev = eu @ eu, ev @ ev
    cp = C - p0
    du = np.float32(fw @ eu) + np.float32(rt @ eu) * a - np.float32(up @ eu) * b
    u = (np.float32(cp @ eu) + t * du) * np.float32(1 / leu)
    dv = np.float32(fw @ ev) + np.float32(rt @ ev) * a - np.float32(up @ ev) * b
    v = (np.float32(cp @ ev) + t * dv) * np.float32(1 / lev)
    e = 1e-3
    zs = zb[Y0:Y1, X0:X1]
    msk = (t > NEAR) & (u >= -e) & (u <= 1 + e) & (v >= -e) & (v <= 1 + e) & (t < zs)
    if not msk.any():
        return
    fs = fb[Y0:Y1, X0:X1]
    if m.dark is not None:
        fs[msk] *= m.dark
        return
    zs[msk] = t[msk]
    lit = light * (1 - m.emit) + m.emit
    if m.tex is None:
        fs[msk] = m.rgb * lit
        return
    th, tw = m.tex.shape[:2]
    uu, vv = u[msk], v[msk]
    if m.tile:
        su = math.sqrt(leu) / m.tile * tw
        sv = math.sqrt(lev) / m.tile * th
        iu = (np.clip(uu, 0, 1) * su).astype(np.int32) % tw
        iv = (th - 1) - (np.clip(vv, 0, 1) * sv).astype(np.int32) % th
    else:
        iu = np.clip((uu * tw).astype(np.int32), 0, tw - 1)
        iv = np.clip(((1 - vv) * th).astype(np.int32), 0, th - 1)
    fs[msk] = m.tex[iv, iu] * lit


# ------------------------------------------------------------------ characters
def face_img(skin, hair=None, mouth="line", brow="flat", helmet=None, mask=None, stripe=None,
             shades=False, bald=False, stubble=None, eyes="#1E1E1E"):
    """8x8 front of a head. mouth: line / frown / smirk / open / none. brow: flat / angry / sad / heavy / none.
    helmet + mask + stripe: football helmet shell, facemask bars, centre stripe."""
    s = _rgb(skin)
    dk = hexrgb("#4A1A12")

    def f(x, y):
        if helmet and (y <= 2 or x == 0 or x == 7):
            return stripe if stripe and x in (3, 4) and y <= 2 else helmet
        if mask and y in (5, 6) and 0 < x < 7:
            return mask
        if hair and not helmet:
            if bald and x in (0, 7) and 2 <= y <= 4:
                return hair
            if not bald and (y <= 1 or (x in (0, 7) and y <= 3)):
                return hair
        if shades and ((y == 3 and 1 <= x <= 6) or (y == 4 and x in (1, 2, 5, 6))):
            return "#0E0E10"
        bc = hair or "#2A1A10"
        if brow == "flat" and y == 3 and x in (1, 2, 5, 6):
            return bc
        if brow == "angry" and ((y == 2 and x in (1, 6)) or (y == 3 and x in (2, 5))):
            return bc
        if brow == "sad" and ((y == 3 and x in (1, 6)) or (y == 2 and x in (2, 5))):
            return bc
        if brow == "heavy" and y in (2, 3) and x in (1, 2, 5, 6) and not (y == 2 and x in (1, 6)):
            return bc
        if y == 4 and x in (1, 2, 5, 6):
            return (1, 1, 1) if x in (1, 6) else eyes
        if not mask:
            if mouth == "line" and y == 6 and 2 <= x <= 5:
                return dk
            if mouth == "frown" and ((y == 6 and 3 <= x <= 4) or (y == 7 and x in (2, 5))):
                return dk
            if mouth == "smirk" and ((y == 6 and 2 <= x <= 4) or (y == 5 and x == 5)):
                return dk
            if mouth == "open" and 5 <= y <= 6 and 3 <= x <= 4:
                return dk
        if stubble and (y == 7 or (y in (5, 6) and x in (1, 6))) and 1 <= x <= 6:
            return stubble
        return s
    return texmat(f, 8, 8)


def jersey_img(base, num=None, numcol="#FFFFFF", collar=None):
    """8x12 shirt front/back with a 1- or 2-digit pixel number."""
    num = str(num) if num is not None else None

    def f(x, y):
        if collar and y == 0 and 2 <= x <= 5:
            return collar
        if num and 3 <= y < 8:
            off = 0 if len(num) == 2 else 2
            for i, ch in enumerate(num):
                cx = x - off - i * 5
                if 0 <= cx < 3 and FONT[ch][y - 3][cx] == "1":
                    return numcol
        return base
    return texmat(f, 8, 12)


class Person:
    """A cube character, 32 px (2 m) tall like any voxel avatar: legs 4x4x12, torso 8x4x12,
    arms 4x4x12, head 8x8x8. Faces -y. Every part takes a Mat (flat() or a texture).

        p = Person(skin=..., torso=..., front=..., back=..., sleeve=..., pants=..., shoe=..., head={...})
        p(pos, rot=0, head=(rx,ry,rz), body=..., arms=(a0, a1), legs=(l0, l1), add={...})  -> Node

    Joint angles are degrees. arms[0]/legs[0] are on the character's right (-x side). An arm
    at (-90, 0, 0) points straight forward, (-180, 0, 0) straight up; a leg at (-90, 0, 0) sits.
    add: extra Boxes/Nodes per joint, in that joint's space: {"head": [...], "body": [...],
    "arm0": [...], "arm1": [...], "leg0": [...], "leg1": [...], "root": [...]}.
    Joint origins: hips 12 px up; shoulders (+-armx px, 0, 10 px above hips); neck 12 px above hips.
    Hand is about 10.5 px below the shoulder: hold things at (0, -2.6*PX, -10.5*PX) in arm space."""

    def __init__(self, skin, torso, front=None, back=None, sleeve=None, pants=None, shoe=None, head=None,
                 armx=6, torso_scale=1.0, extras=None):
        self.skin = skin
        self.torso = torso
        self.front = front or torso
        self.back = back or torso
        self.sleeve = sleeve or torso
        self.pants = pants or torso
        self.shoe = shoe or flat("#1E1E1E")
        self.head = head or {"all": skin}
        self.armx = armx
        self.torso_scale = torso_scale
        self.extras = extras or {}

    def __call__(self, pos=(0, 0, 0), rot=0, head=(0, 0, 0), body=(0, 0, 0), arms=((0, 0, 0), (0, 0, 0)),
                 legs=((0, 0, 0), (0, 0, 0)), add=None, scale=1.0, hide=False):
        if hide or scale == 0:
            return None
        add = add or {}

        def ex(k):
            return list(self.extras.get(k, [])) + list(add.get(k, []))
        rot3 = rot if isinstance(rot, (tuple, list)) else (0, 0, rot)
        legs_n = []
        for i, sx in enumerate((-2.15, 2.15)):
            legs_n.append(Node((sx * PX, 0, 0), legs[i], [pbox(4, 4, 12, {"all": self.pants, "-z": self.shoe}, pivot=(0.5, 0.5, 1))] + ex(f"leg{i}")))
        arms_n = []
        for i, sx in enumerate((-self.armx, self.armx)):
            arms_n.append(Node((sx * PX, 0, 10 * PX), arms[i], [pbox(4, 4, 12, {"all": self.sleeve, "-z": self.skin}, pivot=(0.5, 0.5, 0.83))] + ex(f"arm{i}")))
        headn = Node((0, 0, 12 * PX), head, [pbox(8, 8, 8, self.head, pivot=(0.5, 0.5, 0))] + ex("head"))
        torso = pbox(8, 4, 12, {"all": self.torso, "-y": self.front, "+y": self.back}, pivot=(0.5, 0.5, 0), scale=self.torso_scale)
        bodyn = Node((0, 0, 0), body, [torso, headn] + arms_n + ex("body"))
        hips = Node((0, 0, 12 * PX), (0, 0, 0), [bodyn] + legs_n)
        return Node(pos, rot3, [hips] + ex("root"), scale=scale)


def walk_pose(t, speed=1.6, amp=40):
    """Arm/leg swing for walking or running: returns dict(arms=..., legs=...) to pass to a Person.
    speed = strides per second, amp = swing in degrees (60 for a run)."""
    s = math.sin(2 * math.pi * speed * t) * amp
    return dict(legs=((s, 0, 0), (-s, 0, 0)), arms=((-s * .8, 0, 0), (s * .8, 0, 0)))


SIT = dict(legs=((-90, 0, 0), (-90, 0, 0)))


def seat_z(seat_height):
    """Root z for a Person sitting on something seat_height metres tall (use with legs=SIT)."""
    return seat_height - 10 * PX


def aim(person_pos, person_rot, side, target, armx=6):
    """Arm euler (degrees) so arm `side` (0 right, 1 left) of an upright Person at person_pos, turned
    person_rot degrees about z, points at a world point."""
    rz = math.radians(person_rot)
    sh = np.array([(-1 if side == 0 else 1) * armx * PX, 0, 22 * PX])
    c, s = math.cos(rz), math.sin(rz)
    R = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])
    d = R.T @ (np.asarray(target, np.float64) - (np.asarray(person_pos, np.float64) + R @ sh))
    d = d / (np.linalg.norm(d) + 1e-9)
    rx = -math.degrees(math.acos(clamp(-d[2], -1, 1)))
    rzz = math.degrees(math.atan2(d[0], -d[1])) if abs(rx) > 1e-3 else 0.0
    return (rx, 0, rzz)


def blob(pos, r=0.45):
    """A soft-edged dark square on the ground under a character (cheap contact shadow)."""
    return Box((r * 2, r * 2, 0.01), {"+z": SHADOW, **{k: None for k in FKEYS if k != "+z"}}, pos=(pos[0], pos[1], (pos[2] if len(pos) > 2 else 0) + 0.006), pivot=(0.5, 0.5, 0))


# ------------------------------------------------------------------ props and set pieces
def board(rows, pos, sc=1.0, bg="#222222", emit=1.0, back=None, rot=(0, 0, 0), depth=1.5, pad=2, side=None,
          label="sign", post=None, scale=1.0):
    """A pixel-text sign facing -y. rows: [[(text, colour), ...], ...]. One texture pixel is sc/16 m.
    back: rows on the back, drawn so they read after the board turns 180 degrees about x (a flip).
    post: colour of a pole down to z = 0. Returns a Node at pos (the board's centre)."""
    allrows = rows + (back or [])
    w, h = text_size(allrows, pad)
    h = 5 * max(len(rows), len(back or [])) + 2 * (max(len(rows), len(back or [])) - 1) + 2 * pad
    faces = {"all": flat(side or bg, emit * 0.5), "-y": texmat(text_rows(rows, w, h, bg), emit=emit)}
    if back:
        faces["+y"] = texmat(text_rows(back, w, h, bg, flip=True), emit=emit)
    kids = [Node((0, 0, 0), rot, [pbox(w, depth, h, faces, label=label)], scale=sc * scale)]
    if post and pos[2] > 0:
        bottom = pos[2] - h * PX * sc / 2
        kids.append(Box((0.12, 0.12, bottom), flat(post), pos=(0, 0.08, -pos[2]), pivot=(0.5, 0.5, 0)))
    return Node(pos, (0, 0, 0), kids)


def win_tex(seed, lit=0.45, w=16, h=24):
    """Building front: a grid of windows, some lit."""
    def f(x, y):
        rr = random.Random(seed + x * 97 + (y // 2) * 13)
        if x % 4 == 3 or y % 3 == 2:
            return "#10141E"
        return "#FFCF7A" if rr.random() < lit else "#1C2436"
    return img(w, h, f)


def skyline(x0, x1, y, seed=5, z=-2, hmin=6, hmax=22):
    """A row of dark buildings with lit windows along x0..x1 at depth y (static, bake it)."""
    r = random.Random(seed)
    wins = [Mat(tex=win_tex(seed * 31 + k), emit=1.0) for k in range(3)]
    out, x = [], x0
    body = flat("#101622")
    while x < x1:
        w = r.uniform(3, 7)
        h = r.uniform(hmin, hmax)
        out.append(Box((w, 3, h), {"all": body, "-y": wins[len(out) % 3]}, pos=(x + w / 2, y + r.uniform(0, 8), z), pivot=(0.5, 0.5, 0)))
        x += w + r.uniform(0.3, 1.6)
    return out


def night_sky(cx, y=120, n=90, seed=9, moon=(-9, 95, 34), spread=60, zmin=10, zmax=75):
    """Stars on a far wall plus a square moon (static, bake it). cx: x the camera looks around."""
    r = random.Random(seed)
    star = flat("#DCE4FF", 1.0)
    out = [Box((.35, .35, .35), star, pos=(cx + r.uniform(-spread, spread), y, r.uniform(zmin, zmax))) for _ in range(n)]
    out.append(Box((5, 0.5, 5), flat("#F4EFD8", 1.0), pos=(cx + moon[0], moon[1], moon[2])))
    return out


def clouds(cx, n=5, seed=0, t=0.0, drift=0.15):
    """Flat white cloud slabs high up; pass t so they drift slowly."""
    r = random.Random(seed)
    m = flat("#FFFFFF", 0.6)
    return [Box((r.randint(3, 6), r.randint(2, 4), 1), m, pos=(cx + r.uniform(-14, 12) + drift * t, r.uniform(25, 40), r.uniform(13, 17))) for _ in range(n)]


def house(w, x0, y0, wdt=12, dep=5, hgt=6):
    """A block house into a World: white walls, a lit-window row, dark roof. Front wall at y0."""
    for x in range(x0, x0 + wdt + 1):
        for y in range(y0, y0 + dep + 1):
            for z in range(0, hgt):
                if x in (x0, x0 + wdt) or y in (y0, y0 + dep):
                    lit = y == y0 and z in (1, 3) and (x - x0) % 3 != 0 and 1 < x - x0 < wdt - 1
                    w.put(x, y, z, "winl" if lit else "wallw")
            w.put(x, y, hgt, "roof")


# ------------------------------------------------------------------ shots and the run loop
class Shot:
    def __init__(self, start, cam, env, draw, name=""):
        self.start, self.cam, self.env, self.draw, self.name = start, cam, env, draw, name


SHOTS = []


def shot(start, cam, env, draw, name=""):
    """Add a shot from time `start` (seconds) to the next shot's start. cam: a Cam or fn(t) -> Cam.
    env: a look name or dict. draw: fn(t) -> items on screen at absolute time t."""
    SHOTS.append(Shot(start, cam, env, draw, name or f"s{len(SHOTS) + 1}"))


def _shot_at(n, shots):
    cur = shots[0]
    for s in shots:
        if fr(s.start) <= n:
            cur = s
    return cur


def frame_image(n, shots, W, H, aa=1):
    t = (n - 1) / FPS
    s = _shot_at(n, shots)
    cam = s.cam(t) if callable(s.cam) else s.cam
    a = render(cam, s.env, s.draw(t), W * aa, H * aa)
    im = Image.fromarray(a)
    if aa > 1:
        im = im.resize((W, H), Image.BOX)
    return im


def _check(shots, end_frame, W, H):
    for k, s in enumerate(shots):
        f0 = fr(s.start)
        f1 = (fr(shots[k + 1].start) - 1) if k + 1 < len(shots) else end_frame
        for n in sorted({f0 + 1, (f0 + f1) // 2, f1}):
            t = (n - 1) / FPS
            cam = s.cam(t) if callable(s.cam) else s.cam
            fc = _Faces()
            fc.walk(s.draw(t))
            F = (H / 2) / (18.0 / cam.lens)
            for label, cs in fc.labels:
                rel = cs - cam.pos
                z = rel @ cam.f
                if (z <= NEAR).any():
                    continue
                xs = W / 2 + F * (rel @ cam.r) / z
                ys = H / 2 - F * (rel @ cam.u) / z
                if xs.max() < 0 or xs.min() > W or ys.max() < 0 or ys.min() > H:
                    continue
                flag = "" if xs.min() >= 160 and xs.max() <= 920 and ys.min() >= 0 and ys.max() <= H else "  <-- OUT OF SAFE ZONE"
                cap = "  <-- UNDER CAPTIONS" if ys.max() > 1230 and ys.min() < 1380 else ""
                print(f"CHECK {s.name} f{n} {label}: x {xs.min():.0f}-{xs.max():.0f} y {ys.min():.0f}-{ys.max():.0f}{flag}{cap}")
        print(f"SHOT {s.name} frames {f0}-{f1}")


def _render_range(frames, shots, out, W, H, aa, q):
    for n in frames:
        frame_image(n, shots, W, H, aa).save(os.path.join(out, f"f_{n:04d}.jpg"), quality=q)


def run(end, shots=None):
    """Render per the command line. end = episode length in seconds (timing.end)."""
    a = args()
    shots = sorted(shots or SHOTS, key=lambda s: s.start)
    W, H = W0 * a.scale // 100, H0 * a.scale // 100
    N = int(math.ceil(end * FPS))
    out = os.path.expanduser(a.out)
    if a.check:
        _check(shots, N, W0, H0)
        return
    os.makedirs(out, exist_ok=True)
    stills = [int(v) for v in a.stills.split(",") if v]
    if a.midstills:
        for k, s in enumerate(shots):
            f0 = fr(s.start)
            f1 = (fr(shots[k + 1].start) - 1) if k + 1 < len(shots) else N
            stills.append((f0 + f1) // 2)
    if stills:
        for n in sorted(set(stills)):
            t0 = time.time()
            frame_image(n, shots, W, H, a.aa).save(os.path.join(out, f"still_{n:04d}.png"))
            print(f"still {n} ({_shot_at(n, shots).name}) {time.time() - t0:.2f}s")
        return
    t0 = time.time()
    jobs = a.jobs if hasattr(os, "fork") else 1
    frames = list(range(1, N + 1))
    if jobs > 1:
        import multiprocessing as mp
        ctx = mp.get_context("fork")
        chunks = [frames[k::jobs] for k in range(jobs)]
        ps = [ctx.Process(target=_render_range, args=(c, shots, out, W, H, a.aa, a.quality)) for c in chunks]
        for p in ps:
            p.start()
        for p in ps:
            p.join()
        if any(p.exitcode for p in ps):
            sys.exit("a render worker failed")
    else:
        for n in frames:
            frame_image(n, shots, W, H, a.aa).save(os.path.join(out, f"f_{n:04d}.jpg"), quality=a.quality)
            if n % 60 == 0:
                print(f"frame {n}/{N}  {time.time() - t0:.0f}s", flush=True)
    print(f"{N} frames in {time.time() - t0:.1f}s -> {out}")
