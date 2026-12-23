"""Scene template: copy to <name>.py next to blocky_kit.py and write the shots. Shots cut on words
from the voice track (vo/words.json).

    blender -b -P <name>.py -- --out DIR --timing <episode>/vo [--scale 100]
        [--stills F1,F2,...]   several stills in one run
        [--midstills]          one still per shot, at the middle of the shot
        [--check]              print where every sign and name tag lands on screen, per shot, no render

The kit is read-only; add helpers here. Every set is built at its own x offset (next(SET)), and
each shot() picks a camera and a look ("day", "night", "room", "deep") keyed at the cut.
"""
import json
import math
import os
import random

from mathutils import Matrix

exec(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "blocky_kit.py")).read())

STILLS = []
CHECK = "--check" in _rest
MID = "--midstills" in _rest
if "--stills" in _rest:
    STILLS = [int(v) for v in _rest[_rest.index("--stills") + 1].split(",")]

VO = os.path.expanduser(a.timing)
TM = json.load(open(os.path.join(VO, "timing.json")))
WORDS = json.load(open(os.path.join(VO, "words.json")))
END = TM["shots"][-1]
scene.frame_end = int(math.ceil(END * FPS))
FE = scene.frame_end
R = math.radians


def fr(t):
    return int(round(t * FPS)) + 1


def line(i):
    return TM["line_starts"][i - 1]


def word(i, w, k=0):
    hits = [x for x in WORDS if x["line"] == i and x["w"].lower().strip(".,?!").startswith(w.lower())]
    return hits[k]["t0"]


FONT["$"] = ["011", "110", "010", "011", "110"]
FONT[","] = ["000", "000", "000", "010", "100"]

# ------------------------------------------------------------------ colours
SUIT, SUIT2 = "#1B1B21", "#26262E"
GOLDC = "#FFC933"
SKINS = ["#C68642", "#8D5524", "#E0AC69", "#6B4430", "#F1C27D"]


# ------------------------------------------------------------------ blocks and materials
def block_tex(name, fn, emit=0.0):
    tex[name] = image(name, 16, 16, fn)
    material(name, tex[name], emit=emit)
    BLOCK_FACES[name] = {"all": name}


_wt = noisy(hexrgb("#17406E"), .08, 60)
block_tex("water", lambda x, y: tuple(c * (1.35 if (x + 2 * y) % 9 == 0 else 1) for c in _wt(x, y)), emit=0.35)
_pk = noisy(hexrgb("#8A6844"), .08, 61)
block_tex("pier", lambda x, y: tuple(c * (.65 if y % 4 == 3 else 1) for c in _pk(x, y)))
block_tex("tile", lambda x, y: hexrgb("#EDE7DA") if (x // 8 + y // 8) % 2 else hexrgb("#2A2624"))
_wp = noisy(hexrgb("#6E2A22"), .05, 62)
block_tex("wallp", lambda x, y: tuple(c * (.78 if x % 4 == 0 else 1) for c in _wp(x, y)))
_wb = noisy(hexrgb("#5E7088"), .05, 63)
block_tex("wallo", lambda x, y: tuple(c * (.85 if y in (0, 15) else 1) for c in _wb(x, y)))
block_tex("asphalt", noisy(hexrgb("#2E2F34"), .08, 64))
_as = noisy(hexrgb("#2E2F34"), .08, 65)
block_tex("dash", lambda x, y: hexrgb("#E8C21E") if 6 <= y <= 9 and 2 <= x <= 13 else _as(x, y))
block_tex("walk", lambda x, y: tuple(c * (.8 if x == 0 or y == 0 else 1) for c in noisy(hexrgb("#8E8C88"), .06, 66)(x, y)))
_ww = noisy(hexrgb("#E6DCC4"), .05, 67)
block_tex("wallw", lambda x, y: tuple(c * (.85 if x in (0, 15) or y in (0, 15) else 1) for c in _ww(x, y)))
block_tex("winl", lambda x, y: hexrgb("#4A3A2A") if x in (0, 15) or y in (0, 15) or x in (7, 8) else hexrgb("#FFC870"), emit=1.6)
block_tex("roofd", noisy(hexrgb("#3A3F48"), .08, 68))
block_tex("doorb", lambda x, y: hexrgb("#E0B040") if (x, y) in ((12, 8), (12, 9)) else noisy(hexrgb("#5A3A22"), .06, 69)(x, y))
block_tex("sand", noisy(hexrgb("#B89E66"), .12, 70))
_wd = noisy(hexrgb("#7A4E2C"), .06, 71)
block_tex("wood", lambda x, y: tuple(c * (.75 if y % 5 == 4 else 1) for c in _wd(x, y)))


def emis(name, col, k=1.0):
    """Pure light: black base, emission only, so scene lights do not wash it out."""
    if name in mats:
        return mats[name]
    m = material(name, color=hexrgb(col), emit=k)
    m.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0, 0, 0, 1)
    return m


def light(name, loc, col="#FFC98A", energy=80, radius=0.2, cutoff=16, shadow=False, kind="POINT"):
    ld = bpy.data.lights.new(name, kind)
    ld.energy = energy
    ld.color = hexrgb(col)
    if kind != "SUN":
        ld.shadow_soft_size = radius
        try:
            ld.use_custom_distance = True
            ld.cutoff_distance = cutoff
        except Exception:
            pass
    try:
        ld.use_shadow = shadow
    except Exception:
        pass
    ob = bpy.data.objects.new(name, ld)
    scene.collection.objects.link(ob)
    ob.location = loc
    return ob


def cubes(name, items):
    """Many small cubes as one mesh. items: [(centre, (sx, sy, sz) metres, material)]."""
    def build(bm, uv, add_mat):
        for c, s, m in items:
            mi = add_mat(m)
            for fk, offs in FACES.items():
                quad(bm, uv, [(c[0] + (o[0] - .5) * s[0], c[1] + (o[1] - .5) * s[1], c[2] + (o[2] - .5) * s[2]) for o in offs], mi)
    return mesh_object(name, build)


def blk(name, loc, size, mat, parent=None, pivot=(0.5, 0.5, 0.5)):
    """A box in metres."""
    return box(name, size[0] / PX, size[1] / PX, size[2] / PX, mat if isinstance(mat, dict) else {"all": mat}, pivot, parent, loc)


# ------------------------------------------------------------------ pixel text
def rows_img(name, rows, w, h, bg, flip=False):
    """rows: [segments], segments [(text, hex colour)]. Centred block of 3x5 text."""
    grid = {}
    total = 5 * len(rows) + 2 * (len(rows) - 1)
    y = (h - total) // 2
    for segs in rows:
        n = sum(len(t) for t, _ in segs)
        x = (w - (n * 4 - 1)) // 2
        for t, col in segs:
            c = hexrgb(col)
            for ch in t:
                g = FONT.get(ch, FONT[" "])
                for cy in range(5):
                    for cx in range(3):
                        if g[cy][cx] == "1":
                            grid[(x + cx, y + cy)] = c
                x += 4
        y += 7
    bgc = hexrgb(bg)
    if flip:
        return image(name, w, h, lambda px, py: grid.get((w - 1 - px, h - 1 - py)) or bgc)
    return image(name, w, h, lambda px, py: grid.get((px, py)) or bgc)


POLE = flat("pole", "#2E2E2E")


def board(name, rows, loc, sc=1.0, bg="#222222", emit=0.9, back=None, post=False, parent=None, depth=1.5, pad=2, side=None):
    """A sign: rows of [(text, colour)] on its front (-y). back: rows on the back, drawn so they read
    after the board flips 180 degrees about x. Returns the board (name ends _board for --check)."""
    n_ch = max(sum(len(t) for t, _ in r) for r in rows + (back or []))
    nr = max(len(rows), len(back or []))
    w = n_ch * 4 - 1 + 2 * pad
    h = 5 * nr + 2 * (nr - 1) + 2 * pad
    sm = material(name + "_side", color=hexrgb(side or bg), emit=emit * 0.5)
    faces = {"all": sm, "-y": material(name + "_m", rows_img(name + "_img", rows, w, h, bg), emit=emit)}
    if back:
        faces["+y"] = material(name + "_mb", rows_img(name + "_imgb", back, w, h, bg, flip=True), emit=emit)
    b = box(name + "_board", w, depth, h, faces, (0.5, 0.5, 0.5), parent, loc)
    b.scale = (sc, sc, sc)
    if post:
        bottom = loc[2] - h * PX * sc / 2
        box(name + "_pole", 3, 3, bottom / PX + 1, {"all": POLE}, (0.5, 0.5, 0), None, (loc[0], loc[1] + 0.1, 0))
    return b


# ------------------------------------------------------------------ visibility and motion
def pop(ob, f, s=1.0):
    key(ob, "scale", f - 1, (0, 0, 0))
    key(ob, "scale", f + 3, (s * 1.15,) * 3)
    key(ob, "scale", f + 6, (s,) * 3)


def hidden_until(ob, f, s=1.0):
    key(ob, "scale", 1, (0, 0, 0))
    pop(ob, f, s)


def shown(ob, f0, f1=None, s=(1, 1, 1)):
    """Visible on frames f0..f1 (inclusive), scale 0 outside."""
    z = (0, 0, 0)
    key(ob, "scale", 1, s if f0 <= 1 else z)
    if f0 > 1:
        key(ob, "scale", f0 - 1, z)
        key(ob, "scale", f0, s)
    if f1 is not None and f1 < FE:
        key(ob, "scale", f1, s)
        key(ob, "scale", f1 + 1, z)


def pose(g, f, head=None, body=None, arms=None, legs=None):
    if head is not None:
        key(g.head, "rotation_euler", f, head)
    if body is not None:
        key(g.body, "rotation_euler", f, body)
    if arms is not None:
        key(g.arms[0], "rotation_euler", f, arms[0])
        key(g.arms[1], "rotation_euler", f, arms[1])
    if legs is not None:
        key(g.legs[0], "rotation_euler", f, legs[0])
        key(g.legs[1], "rotation_euler", f, legs[1])


def run(g, f0, f1, p0, p1, speed=.55, arms=True, step=2):
    for f in range(f0, f1 + 1, step):
        u = (f - f0) / max(1, f1 - f0)
        key(g.root, "location", f, Vector(p0).lerp(Vector(p1), u))
        sw = math.sin(f * speed) * .8
        pose(g, f, legs=((sw, 0, 0), (-sw, 0, 0)))
        if arms:
            pose(g, f, arms=((-sw * .8, 0, 0), (sw * .8, 0, 0)))


def aim_arm(g, i, f, target, root_loc, root_rz=0.0):
    """Key arm i so it points from its shoulder at a world point (body upright, root turned root_rz)."""
    sh_local = Vector(((-1 if i == 0 else 1) * g.armx * PX, 0, 22 * PX))
    rz = Matrix.Rotation(root_rz, 3, "Z")
    sh = Vector(root_loc) + rz @ sh_local
    d = rz.transposed() @ (Vector(target) - sh)
    q = Vector((0, 0, -1)).rotation_difference(d.normalized())
    key(g.arms[i], "rotation_euler", f, q.to_euler())


def seat(g, f, seat_z=0.5, loc=None, rz=None):
    p = Vector(loc) if loc is not None else g.root.location.copy()
    key(g.root, "location", f, (p.x, p.y, seat_z - 10 * PX))
    if rz is not None:
        key(g.root, "rotation_euler", f, (0, 0, rz))
    pose(g, f, legs=((R(-90), 0, 0), (R(-90), 0, 0)))


# ------------------------------------------------------------------ people
def face_img(name, skin, hair=None, mouth="line", brow="flat", helmet=None, mask=None, stripe=None,
             shades=False, bald=False, stubble=None):
    s = hexrgb(skin)
    dk = hexrgb("#4A1A12")

    def f(x, y):
        if helmet and (y <= 2 or x == 0 or x == 7):
            return hexrgb(stripe) if stripe and x in (3, 4) and y <= 2 else hexrgb(helmet)
        if mask and y in (5, 6) and 0 < x < 7:
            return hexrgb(mask)
        if hair and not helmet:
            if bald and x in (0, 7) and 2 <= y <= 4:
                return hexrgb(hair)
            if not bald and (y <= 1 or (x in (0, 7) and y <= 3)):
                return hexrgb(hair)
        if shades and ((y == 3 and 1 <= x <= 6) or (y == 4 and x in (1, 2, 5, 6))):
            return hexrgb("#0E0E10")
        bc = hexrgb(hair or "#2A1A10")
        if brow == "flat" and y == 3 and x in (1, 2, 5, 6):
            return bc
        if brow == "angry" and ((y == 2 and x in (1, 6)) or (y == 3 and x in (2, 5))):
            return bc
        if brow == "sad" and ((y == 3 and x in (1, 6)) or (y == 2 and x in (2, 5))):
            return bc
        if brow == "heavy" and y in (2, 3) and x in (1, 2, 5, 6) and not (y == 2 and x in (1, 6)):
            return bc
        if y == 4 and x in (1, 2, 5, 6):
            return (1, 1, 1) if x in (1, 6) else hexrgb("#1E1E1E")
        if not mask:
            if mouth == "line" and y == 6 and 2 <= x <= 5:
                return dk
            if mouth == "frown" and ((y == 6 and 3 <= x <= 4) or (y == 7 and x in (2, 5))):
                return dk
            if mouth == "smirk" and ((y == 6 and 2 <= x <= 4) or (y == 5 and x == 5)):
                return dk
        if stubble and (y == 7 or (y in (5, 6) and x in (1, 6))) and 1 <= x <= 6:
            return hexrgb(stubble)
        return s
    return material(name, image(name + "_img", 8, 8, f))


def jersey(name, base, num, numcol, collar=None):
    b, c = hexrgb(base), hexrgb(numcol)

    def f(x, y):
        if collar and y == 0 and 2 <= x <= 5:
            return hexrgb(collar)
        if num and 3 <= y < 8:
            off = 0 if len(num) == 2 else 2
            for i, ch in enumerate(num):
                cx = x - off - i * 5
                if 0 <= cx < 3 and FONT[ch][y - 3][cx] == "1":
                    return c
        return b
    return material(name, image(name + "_img", 8, 12, f))


class Man:
    """Like the kit's Guy (32 px, faces -Y, joints are empties) but every part takes a material."""

    def __init__(self, nm, skin, torso, front, back, sleeve, pants, shoe, head, armx=6):
        self.nm = nm
        self.armx = armx
        self.root = bpy.data.objects.new(nm, None)
        scene.collection.objects.link(self.root)
        self.hips = self._j(nm + "_hips", self.root, (0, 0, 12 * PX))
        self.legs = []
        for i, sx in enumerate((-2.15, 2.15)):
            j = self._j(f"{nm}_leg{i}", self.hips, (sx * PX, 0, 0))
            box(f"{nm}_legm{i}", 4, 4, 12, {"all": pants, "-z": shoe}, (0.5, 0.5, 1), j)
            self.legs.append(j)
        self.body = self._j(nm + "_body", self.hips, (0, 0, 0))
        self.torso = box(nm + "_torso", 8, 4, 12, {"all": torso, "-y": front, "+y": back}, (0.5, 0.5, 0), self.body)
        self.arms = []
        for i, sx in enumerate((-armx, armx)):
            j = self._j(f"{nm}_arm{i}", self.body, (sx * PX, 0, 10 * PX))
            box(f"{nm}_armm{i}", 4, 4, 12, {"all": sleeve, "-z": skin}, (0.5, 0.5, 0.83), j)
            self.arms.append(j)
        self.head = self._j(nm + "_head", self.body, (0, 0, 12 * PX))
        box(nm + "_headm", 8, 8, 8, head, (0.5, 0.5, 0), self.head)

    def _j(self, n, parent, loc):
        e = bpy.data.objects.new(n, None)
        scene.collection.objects.link(e)
        e.parent = parent
        e.location = loc
        return e


def place(g, loc, rot=0):
    g.root.location = loc
    g.root.rotation_euler = (0, 0, R(rot))
    return g


n_men = [0]


def uid(p):
    n_men[0] += 1
    return f"{p}{n_men[0]}"


def suit_front(name, inner, collar=None, chain=True, tie=None, shirt=None):
    """Front of an open jacket: dark lapels at the sides, what is under it in the middle."""
    sc_, inn = hexrgb(SUIT), hexrgb(inner)

    def f(x, y):
        if x in (0, 7) or (x in (1, 6) and y >= 2):
            return sc_
        if chain and ((y in (1, 2) and x in (2, 5)) or (y == 3 and x in (3, 4))):
            return hexrgb(GOLDC)
        if collar and y == 0 and 2 <= x <= 5:
            return hexrgb(collar)
        if tie and x in (3, 4) and 1 <= y <= 8:
            return hexrgb(tie)
        if shirt and 2 <= x <= 5 and y <= 9:
            return hexrgb(shirt)
        return inn
    return material(name, image(name + "_img", 8, 12, f))


GOLD_EM = material("gold_em", color=hexrgb(GOLDC), emit=1.2)
SPARK = emis("spark", "#FFF6C8", 6.0)


def sparkle(name, parent, loc, f0, f1, size=5):
    """A four-point glint that pops and turns."""
    e = bpy.data.objects.new(name, None)
    scene.collection.objects.link(e)
    e.parent = parent
    e.location = loc
    box(name + "_h", size, 0.3, 0.8, {"all": SPARK}, (0.5, 0.5, 0.5), e)
    box(name + "_v", 0.8, 0.3, size, {"all": SPARK}, (0.5, 0.5, 0.5), e)
    key(e, "scale", 1, (0, 0, 0))
    key(e, "scale", f0 - 1, (0, 0, 0))
    key(e, "scale", f0 + 3, (1.4, 1.4, 1.4))
    key(e, "scale", f0 + 8, (0.6, 0.6, 0.6))
    key(e, "scale", f0 + 12, (1.2, 1.2, 1.2))
    key(e, "scale", f1, (0, 0, 0))
    key(e, "rotation_euler", f0, (0, 0, 0))
    key(e, "rotation_euler", f1, (0, R(120), 0))
    return e


def nametag(name, s, parent, z=2.3, sc=0.3):
    b = board(name, [[(s, "#FFFFFF")]], (0, 0, z), sc=sc, bg="#202020", emit=1.0, parent=parent, depth=0.3, pad=1)
    b.name = name + "_tagbox"
    return b


# ------------------------------------------------------------------ world: one sky, keyed per shot
marks = []
ENV = []


def shot(t, cam, env):
    m = scene.timeline_markers.new(f"m{len(marks)}", frame=fr(t))
    m.camera = cam
    marks.append(m)
    ENV.append((fr(t), env))


def shot_f(f, cam_, env):
    m = scene.timeline_markers.new(f"m{len(marks)}", frame=f)
    m.camera = cam_
    marks.append(m)
    ENV.append((f, env))


def cam(name, loc, target, lens=30):
    c = camera(name, loc, target, lens)
    c.data.clip_end = 400
    return c


sky_and_sun()
SUN = bpy.data.objects["sun"]
fill_d = bpy.data.lights.new("fill", "SUN")
fill_d.energy = 1.2
FILL = bpy.data.objects.new("fill", fill_d)
scene.collection.objects.link(FILL)
FILL.rotation_euler = (R(60), R(0), R(200))
WBG = scene.world.node_tree.nodes["Background"]
LOOKS = {  # world colour, sun energy, sun colour, fill energy
    "night": ("#0C1630", 0.7, "#9DB4FF", 0.35),
    "day": ("#8EC5FF", 3.2, "#FFFFFF", 1.2),
    "room": ("#140E0A", 0.0, "#FFFFFF", 0.0),
    "deep": ("#0E3A6B", 1.6, "#9CC8FF", 0.45),
}


def key_env():
    ENV.sort()
    prev = None
    for f, env in ENV:
        for ff, e in ((f - 1, prev), (f, env)):
            if e is None or ff < 1:
                continue
            col, se, sc_, fe = LOOKS[e]
            WBG.inputs["Color"].default_value = (*[srgb_to_lin(c) for c in hexrgb(col)], 1)
            WBG.inputs["Color"].keyframe_insert("default_value", frame=ff)
            SUN.data.energy = se
            SUN.data.keyframe_insert("energy", frame=ff)
            SUN.data.color = hexrgb(sc_)
            SUN.data.keyframe_insert("color", frame=ff)
            FILL.data.energy = fe
            FILL.data.keyframe_insert("energy", frame=ff)
        prev = env


SET = iter(range(0, 4000, 60))

# ================================================================== shots: replace everything below
# One placeholder shot so the template renders: a player on grass. Build each set at S = next(SET),
# add characters with jersey()/face_img() (see place(), pose(), run()), signs with board(), and
# call shot(line(i) or word(i, "..."), cam(...), look) once per cut.
S = next(SET)
for x in range(S - 12, S + 13):
    for y in range(-6, 30):
        put(x, y, -1, "grass")


def player(loc=(0, 0, 0), rot=0, col="#1F4FA8", num="10", numcol="#FFFFFF", skin=SKINS[0]):
    nm = uid("p")
    c, pants = flat(nm + "_c", col), flat("pants", "#F2F2F2")
    face = face_img(nm + "_f", skin, helmet=col, mask="#A0A0A0", stripe="#FFFFFF")
    g = Man(nm, flat(nm + "_s", skin), c, jersey(nm + "_j", col, num, numcol), jersey(nm + "_jb", col, num, numcol), c,
            pants, flat("shoe", "#1E1E1E"), {"all": c, "-y": face})
    return place(g, loc, rot)


player((S + 0.5, 2.5, 0))
board("hello_board", [[("YOUR SIGN", "#FFFFFF")]], (S + 0.5, 6.0, 3.2), sc=0.5)
for i in range(1, len(TM["line_starts"]) + 1):
    shot(line(i), cam(f"c{i}", (S + 0.5, -4.5, 1.8), (S + 0.5, 3.0, 1.4), 32), "day")

# ------------------------------------------------------------------ finish
mesh_object("terrain", build_terrain)
key_env()
marks.sort(key=lambda m: m.frame)
scene.camera = marks[0].camera


def check():
    from bpy_extras.object_utils import world_to_camera_view
    W_, H_ = 1080, 1920
    for n, m in enumerate(marks):
        f_end = marks[n + 1].frame - 1 if n + 1 < len(marks) else FE
        for f in sorted({m.frame + 1, (m.frame + f_end) // 2, f_end}):
            scene.frame_set(f)
            c = m.camera
            for ob in scene.objects:
                if not (ob.name.endswith("_board") or ob.name.endswith("_tagbox")):
                    continue
                if ob.matrix_world.to_scale().length < 0.01:
                    continue
                pts = [world_to_camera_view(scene, c, ob.matrix_world @ Vector(p)) for p in ob.bound_box]
                if any(p.z <= 0 for p in pts):
                    continue
                xs = [p.x * W_ for p in pts]
                ys = [(1 - p.y) * H_ for p in pts]
                if max(xs) < 0 or min(xs) > W_ or max(ys) < 0 or min(ys) > H_:
                    continue
                flag_ = "" if min(xs) >= 160 and max(xs) <= 920 and min(ys) >= 0 and max(ys) <= H_ else "  <-- OUT OF SAFE ZONE"
                cap = "  <-- UNDER CAPTIONS" if max(ys) > 1230 and min(ys) < 1380 else ""
                print(f"CHECK {m.name} {c.name} f{f} {ob.name}: x {min(xs):.0f}-{max(xs):.0f} y {min(ys):.0f}-{max(ys):.0f}{flag_}{cap}")
    for m in marks:
        print(f"SHOT {m.name} {m.camera.name} frame {m.frame}")


if MID:
    for n, m in enumerate(marks):
        f_end = marks[n + 1].frame - 1 if n + 1 < len(marks) else FE
        STILLS.append((m.frame + f_end) // 2)
    STILLS = sorted(set(STILLS))

if CHECK:
    check()
elif STILLS:
    out = os.path.expanduser(a.out)
    os.makedirs(out, exist_ok=True)
    for s in STILLS:
        scene.frame_set(s)
        scene.render.filepath = os.path.join(out, f"still_{s:04d}.png")
        bpy.ops.render.render(write_still=True)
else:
    if not a.still:
        scene.render.image_settings.file_format = "JPEG"
        scene.render.image_settings.quality = 92
    render_out()
