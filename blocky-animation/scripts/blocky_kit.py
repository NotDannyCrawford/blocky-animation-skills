"""Blocky kit: everything shared by the blocky episodes. Pixel textures drawn in code
(no game assets), cube terrain, cube characters, pixel text. Episodes exec this file.

Not run on its own: a scene script exec()s it, see scene_template.py.
"""
import math
import random
import sys
import argparse

import bmesh
import bpy
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
ap = argparse.ArgumentParser()
ap.add_argument("--out", required=True)
ap.add_argument("--scale", type=int, default=100)
ap.add_argument("--still", type=int, default=0)
ap.add_argument("--samples", type=int, default=16)
ap.add_argument("--timing", default="")
a, _rest = ap.parse_known_args(argv)

FPS, FRAMES = 30, 150
PX = 1 / 16  # one texture pixel in metres; a block is 1 m
rng = random.Random(7)

# ------------------------------------------------------------------ scene reset
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = "BLENDER_EEVEE"
scene.render.resolution_x = 1080 * a.scale // 100
scene.render.resolution_y = 1920 * a.scale // 100
scene.render.fps = FPS
scene.frame_start, scene.frame_end = 1, FRAMES
scene.render.image_settings.file_format = "PNG"
scene.render.image_settings.color_mode = "RGB"
scene.view_settings.view_transform = "Standard"
scene.view_settings.look = "None"
scene.eevee.taa_render_samples = a.samples
scene.render.film_transparent = False


def hexrgb(h, k=1.0):
    h = h.lstrip("#")
    return tuple(min(1, (int(h[i:i + 2], 16) / 255) * k) for i in (0, 2, 4))


def srgb_to_lin(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


# ------------------------------------------------------------------ pixel textures
def image(name, w, h, fn):
    """fn(x, y) -> (r, g, b) in 0..1 sRGB, y = 0 at the TOP row (like a drawing)."""
    img = bpy.data.images.new(name, w, h, alpha=False)
    px = []
    for yy in range(h):
        y = h - 1 - yy  # Blender rows start at the bottom
        for x in range(w):
            r, g, b = fn(x, y)
            px += [r, g, b, 1.0]
    img.pixels.foreach_set(px)
    return img


def noisy(base, amt=0.12, seed=0):
    r = random.Random(seed)
    cache = {}

    def f(x, y):
        if (x, y) not in cache:
            k = 1 + (r.random() - 0.5) * 2 * amt
            cache[(x, y)] = tuple(min(1, c * k) for c in base)
        return cache[(x, y)]
    return f


GRASS, DIRT = hexrgb("#5DA03A"), hexrgb("#8A6142")
tex = {}
tex["grass_top"] = image("grass_top", 16, 16, noisy(GRASS, .14, 1))
_dirt = noisy(DIRT, .16, 2)
_gs = noisy(GRASS, .14, 3)
_drip = [rng.choice([2, 3, 3, 4, 5]) for _ in range(16)]
tex["grass_side"] = image("grass_side", 16, 16, lambda x, y: _gs(x, y) if y < _drip[x] else _dirt(x, y))
tex["dirt"] = image("dirt", 16, 16, noisy(DIRT, .16, 4))
tex["line"] = image("line", 16, 16, noisy(hexrgb("#EDEDE6"), .05, 5))
tex["stone"] = image("stone", 16, 16, noisy(hexrgb("#8C8C8C"), .18, 6))
_bark = noisy(hexrgb("#6B4F2E"), .15, 7)
tex["log"] = image("log", 16, 16, lambda x, y: tuple(c * (.78 if x % 4 == 0 else 1) for c in _bark(x, y)))
_rings = noisy(hexrgb("#B48A55"), .08, 8)
tex["log_top"] = image("log_top", 16, 16, lambda x, y: tuple(c * (.8 if int(max(abs(x - 7.5), abs(y - 7.5))) % 3 == 0 else 1) for c in _rings(x, y)))
_lv = noisy(hexrgb("#3E8A2E"), .3, 9)
tex["leaves"] = image("leaves", 16, 16, lambda x, y: tuple(c * (.6 if (x * 7 + y * 13) % 11 == 0 else 1) for c in _lv(x, y)))
_pl = noisy(hexrgb("#B98C55"), .08, 10)
tex["plank"] = image("plank", 16, 16, lambda x, y: tuple(c * (.7 if y % 4 == 3 or (x == (5 if (y // 4) % 2 else 12)) else 1) for c in _pl(x, y)))
tex["cloud"] = image("cloud", 4, 4, lambda x, y: (1, 1, 1))

# 3x5 pixel font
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
}


def text_image(name, s, fg, bg, pad=1):
    w = len(s) * 4 - 1 + pad * 2
    h = 5 + pad * 2

    def f(x, y):
        cx, cy = x - pad, y - pad
        if 0 <= cy < 5 and cx >= 0:
            ch, col = divmod(cx, 4)
            if ch < len(s) and col < 3 and FONT.get(s[ch], FONT[" "])[cy][col] == "1":
                return fg
        return bg
    return image(name, w, h, f), w, h


# ------------------------------------------------------------------ materials
mats = {}


def material(name, img=None, color=None, emit=0.0):
    if name in mats:
        return mats[name]
    m = bpy.data.materials.new(name)
    try:
        m.use_nodes = True
    except Exception:
        pass
    nt = m.node_tree
    bsdf = nt.nodes.get("Principled BSDF") or nt.nodes.new("ShaderNodeBsdfPrincipled")
    out = nt.nodes.get("Material Output") or nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(bsdf.outputs[0], out.inputs[0])
    bsdf.inputs["Roughness"].default_value = 1.0
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.0
    if img is not None:
        t = nt.nodes.new("ShaderNodeTexImage")
        t.image = img
        t.interpolation = "Closest"  # hard pixels, the whole look depends on this
        nt.links.new(t.outputs["Color"], bsdf.inputs["Base Color"])
        if emit:
            nt.links.new(t.outputs["Color"], bsdf.inputs["Emission Color"])
            bsdf.inputs["Emission Strength"].default_value = emit
    else:
        lin = tuple(srgb_to_lin(c) for c in color)
        bsdf.inputs["Base Color"].default_value = (*lin, 1)
        if emit:
            bsdf.inputs["Emission Color"].default_value = (*lin, 1)
            bsdf.inputs["Emission Strength"].default_value = emit
    mats[name] = m
    return m


for k, v in tex.items():
    material(k, v)

# ------------------------------------------------------------------ geometry helpers
# Faces as (corner offsets BL, BR, TR, TL) seen from outside, so textures stay upright.
FACES = {
    "+x": [(1, 0, 0), (1, 1, 0), (1, 1, 1), (1, 0, 1)],
    "-x": [(0, 1, 0), (0, 0, 0), (0, 0, 1), (0, 1, 1)],
    "+y": [(1, 1, 0), (0, 1, 0), (0, 1, 1), (1, 1, 1)],
    "-y": [(0, 0, 0), (1, 0, 0), (1, 0, 1), (0, 0, 1)],
    "+z": [(0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)],
    "-z": [(0, 1, 0), (1, 1, 0), (1, 0, 0), (0, 0, 0)],
}
NEIGH = {"+x": (1, 0, 0), "-x": (-1, 0, 0), "+y": (0, 1, 0), "-y": (0, -1, 0), "+z": (0, 0, 1), "-z": (0, 0, -1)}
UV4 = [(0, 0), (1, 0), (1, 1), (0, 1)]


def mesh_object(name, build):
    """build(bm, uv, add_mat) fills a bmesh; returns a linked object."""
    me = bpy.data.meshes.new(name)
    ob = bpy.data.objects.new(name, me)
    scene.collection.objects.link(ob)
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new()
    slots = []

    def add_mat(m):
        if m.name not in slots:
            slots.append(m.name)
            ob.data.materials.append(m)
        return slots.index(m.name)
    build(bm, uv, add_mat)
    bm.to_mesh(me)
    bm.free()
    return ob


def quad(bm, uv, pts, mi, uvs=UV4):
    vs = [bm.verts.new(p) for p in pts]
    f = bm.faces.new(vs)
    f.material_index = mi
    for loop, t in zip(f.loops, uvs):
        loop[uv].uv = t
    return f


# ------------------------------------------------------------------ terrain
BLOCK_FACES = {  # type -> material per face group
    "grass": {"+z": "grass_top", "-z": "dirt", "side": "grass_side"},
    "dirt": {"all": "dirt"}, "line": {"all": "line"}, "stone": {"all": "stone"},
    "log": {"+z": "log_top", "-z": "log_top", "side": "log"}, "leaves": {"all": "leaves"},
    "plank": {"all": "plank"},
}
world = {}


def put(x, y, z, t):
    world[(x, y, z)] = t


def tree(x, y, z0, h=4):
    for z in range(z0, z0 + h):
        put(x, y, z, "log")
    for dx in range(-2, 3):
        for dy in range(-2, 3):
            for dz in (h - 2, h - 1):
                if abs(dx) + abs(dy) < 4 and (dx, dy) != (0, 0):
                    put(x + dx, y + dy, z0 + dz, "leaves")
    for dx, dy in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)):
        put(x + dx, y + dy, z0 + h, "leaves")


def build_terrain(bm, uv, add_mat):
    for (x, y, z), t in world.items():
        spec = BLOCK_FACES[t]
        for fk, offs in FACES.items():
            n = NEIGH[fk]
            nb = world.get((x + n[0], y + n[1], z + n[2]))
            if nb and nb != "leaves":
                continue
            mname = spec.get(fk) or spec.get("side" if fk[1] in "xy" else fk) or spec.get("all")
            quad(bm, uv, [(x + o[0], y + o[1], z + o[2]) for o in offs], add_mat(mats[mname]))



# ------------------------------------------------------------------ boxes for characters and props


def box(name, sx, sy, sz, faces, pivot=(0.5, 0.5, 0.5), parent=None, loc=(0, 0, 0)):
    """A box sx*sy*sz in texture pixels. faces: {face: material, 'all': material}.
    pivot is where the object origin sits inside the box (0..1 per axis)."""
    w, d, h = sx * PX, sy * PX, sz * PX
    ox, oy, oz = -pivot[0] * w, -pivot[1] * d, -pivot[2] * h

    def build(bm, uv, add_mat):
        for fk, offs in FACES.items():
            m = faces.get(fk) or faces.get("all")
            quad(bm, uv, [(ox + o[0] * w, oy + o[1] * d, oz + o[2] * h) for o in offs], add_mat(m))
    ob = mesh_object(name, build)
    ob.parent = parent
    ob.location = loc
    return ob


def flat(name, c):
    return material(name, color=hexrgb(c))


def face_tex(name, skin, eyes="#1E1E1E", brow=None, helmet=None, mask=None, stripe="#C8102E"):
    """8x8 front of a head. helmet: colour of the shell rows; mask: facemask bar colour."""
    s, e = hexrgb(skin), hexrgb(eyes)

    def f(x, y):
        if helmet and (y <= 2 or x == 0 or x == 7):
            return hexrgb(helmet) if not (x in (3, 4) and y <= 2) else hexrgb(stripe)  # centre stripe
        if mask and y in (5, 6) and 0 < x < 7:
            return hexrgb(mask)
        if brow and y == 3 and x in (1, 2, 5, 6):
            return hexrgb(brow)
        if y == 4 and x in (1, 2, 5, 6):
            return (1, 1, 1) if x in (1, 6) else e
        if y == 6 and 2 <= x <= 5 and not mask:
            return hexrgb("#6B3A2A")
        return s
    return material(name, image(name + "_img", 8, 8, f))


def shirt_tex(name, base, number=None, numcol="#FFFFFF"):
    b = hexrgb(base)
    digits = FONT.get(number, None) if number else None

    def f(x, y):
        if digits and 2 <= y < 7 and 2 <= x < 5 and digits[y - 2][x - 2] == "1":
            return hexrgb(numcol)
        return b
    return material(name, image(name + "_img", 8, 12, f))


class Guy:
    """Cube character, 32 px tall, built like any voxel avatar: head 8, body 8x12x4,
    arms and legs 4x12x4. Faces -Y. Joints are empties so poses are rotations."""

    def __init__(self, name, skin, shirt, pants, face, head_top=None, front=None, sleeve=None):
        self.root = bpy.data.objects.new(name, None)
        scene.collection.objects.link(self.root)
        S, Pm, Sh = flat(name + "_skin", skin), flat(name + "_pants", pants), flat(name + "_shirt", shirt)
        Sl = flat(name + "_sleeve", sleeve) if sleeve else Sh
        self.hips = self._joint(name + "_hips", self.root, (0, 0, 12 * PX))
        self.legs = []
        for i, sx in enumerate((-2.15, 2.15)):
            j = self._joint(f"{name}_leg{i}", self.hips, (sx * PX, 0, 0))
            box(f"{name}_legm{i}", 4, 4, 12, {"all": Pm, "-z": flat(name + "_shoe", "#2B2B2B")}, (0.5, 0.5, 1), j)
            self.legs.append(j)
        self.body = self._joint(name + "_body", self.hips, (0, 0, 0))
        box(name + "_torso", 8, 4, 12, {"all": Sh, **({"-y": front} if front else {})}, (0.5, 0.5, 0), self.body)
        self.arms = []
        for i, sx in enumerate((-6, 6)):
            j = self._joint(f"{name}_arm{i}", self.body, (sx * PX, 0, 10 * PX))
            box(f"{name}_armm{i}", 4, 4, 12, {"all": Sl, "-z": S}, (0.5, 0.5, 0.83), j)
            self.arms.append(j)
        self.head = self._joint(name + "_head", self.body, (0, 0, 12 * PX))
        top = flat(name + "_hair", head_top) if head_top else S
        box(name + "_headm", 8, 8, 8, {"all": top, "-y": face, "-z": S}, (0.5, 0.5, 0), self.head)

    def _joint(self, n, parent, loc):
        e = bpy.data.objects.new(n, None)
        scene.collection.objects.link(e)
        e.parent = parent
        e.location = loc
        return e


def key(ob, path, frame, value):
    setattr(ob, path, value)
    ob.keyframe_insert(path, frame=frame)


def walk(g, f0, f1, p0, p1, speed=0.45):
    """Walk from p0 to p1 between frames, legs and arms swinging."""
    for f in range(f0, f1 + 1, 2):
        u = (f - f0) / (f1 - f0)
        key(g.root, "location", f, Vector(p0).lerp(Vector(p1), u))
        sw = math.sin(f * speed) * 0.7
        key(g.legs[0], "rotation_euler", f, (sw, 0, 0))
        key(g.legs[1], "rotation_euler", f, (-sw, 0, 0))
        key(g.arms[0], "rotation_euler", f, (-sw * .8, 0, 0))
        key(g.arms[1], "rotation_euler", f, (sw * .8, 0, 0))
    for j in g.legs:
        key(j, "rotation_euler", f1 + 3, (0, 0, 0))




def field_set(ox, seed=0):
    """A patch of field at x offset ox: grass, two yard lines, hills and trees behind."""
    r = random.Random(seed)
    for x in range(ox - 10, ox + 11):
        for y in range(-5, 22):
            put(x, y, -1, "line" if y in (3, 9) else "grass")
            put(x, y, -2, "dirt")
    for x in range(ox - 10, ox + 11):
        for y in range(15, 22):
            hgt = int(max(0, (y - 14) * .6 + math.sin(x * .7) * 1.2 + r.random() * 1.2))
            for z in range(0, hgt):
                put(x, y, z, "grass" if z == hgt - 1 else "dirt")
    for dx, y, z, h in ((-6, 12, 0, 5), (5, 13, 0, 4), (8, 17, 1, 5), (-3, 18, 1, 4)):
        tree(ox + dx, y, z, h)


def nametag(name, s, parent, z=2.35, sc=0.42):
    img, w, h = text_image(name + "_tag", s, (1, 1, 1), (0.16, 0.16, 0.16))
    m = material(name + "_tagm", img, emit=1.0)
    dark = material("tag_dark", color=(0.16, 0.16, 0.16), emit=1.0)
    ob = box(name + "_tagbox", w, 0.2, h, {"all": dark, "-y": m}, (0.5, 0.5, 0), None)
    ob.scale = (sc, 1, sc)
    ob.parent = parent
    ob.location = (0, 0, z)
    return ob


def sign(name, s, loc, sc=1.5, fg="#2A1A0A", post=True, emit=0.0, bg="#C9A06A", plank=True):
    img, w, h = text_image(name, s, hexrgb(fg), hexrgb(bg))
    side = mats["plank"] if plank else material(name + "_side", color=hexrgb(bg), emit=emit)
    b = box(name + "_board", w, 1.5, h, {"all": side, "-y": material(name + "_m", img, emit=emit)}, (0.5, 0.5, 0.5), None, loc)
    b.scale = (sc, sc, sc)
    if post:
        top = loc[2] - h * PX * sc / 2
        box(name + "_post", 4, 4, int(top / PX) + 1, {"all": mats["log"], "+z": mats["log_top"]}, (0.5, 0.5, 0), None, (loc[0], loc[1] + 0.12, 0))
    return b, w * PX * sc, h * PX * sc


def camera(name, loc, target, lens=30):
    cd = bpy.data.cameras.new(name)
    cd.lens = lens
    cd.sensor_fit = "VERTICAL"
    cd.sensor_height = 36
    c = bpy.data.objects.new(name, cd)
    scene.collection.objects.link(c)
    c.location = loc
    c.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    return c


def sky_and_sun():
    wd = bpy.data.worlds.new("sky")
    scene.world = wd
    try:
        wd.use_nodes = True
    except Exception:
        pass
    bg = wd.node_tree.nodes.get("Background") or wd.node_tree.nodes.new("ShaderNodeBackground")
    bg.inputs["Color"].default_value = (*[srgb_to_lin(c) for c in hexrgb("#8EC5FF")], 1)
    wo = wd.node_tree.nodes.get("World Output") or wd.node_tree.nodes.new("ShaderNodeOutputWorld")
    wd.node_tree.links.new(bg.outputs[0], wo.inputs[0])
    sd = bpy.data.lights.new("sun", "SUN")
    sd.energy = 3.2
    sd.angle = math.radians(2)
    so = bpy.data.objects.new("sun", sd)
    scene.collection.objects.link(so)
    so.rotation_euler = (math.radians(50), math.radians(-12), math.radians(-35))


def clouds(ox, n=4, seed=0):
    r = random.Random(seed)
    for i in range(n):
        c = box(f"cloud{ox}_{i}", 16 * r.randint(3, 6), 16 * r.randint(2, 4), 16, {"all": material("cloudm", color=(1, 1, 1), emit=0.4)}, (0.5, 0.5, 0.5), None)
        x0 = ox + r.uniform(-12, 10)
        key(c, "location", 1, (x0, r.uniform(25, 40), r.uniform(13, 17)))
        key(c, "location", scene.frame_end, (x0 + 4, c.location.y, c.location.z))


def render_out():
    import os
    out = os.path.expanduser(a.out)
    os.makedirs(out, exist_ok=True)
    if a.still:
        scene.frame_set(a.still)
        scene.render.filepath = os.path.join(out, f"still_{a.still:04d}.png")
        bpy.ops.render.render(write_still=True)
    else:
        scene.render.filepath = os.path.join(out, "f_")
        bpy.ops.render.render(animation=True)
