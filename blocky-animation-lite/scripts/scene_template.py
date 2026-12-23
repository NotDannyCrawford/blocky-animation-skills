"""Scene template for blocky_lite: copy to <name>.py next to blocky_lite.py and write the shots.
Shots cut on line starts and on words from the voice track (vo/timing.json + vo/words.json).

    python3 <name>.py --out DIR --timing <episode>/vo [--scale 100]
        [--stills F1,F2,...]   several stills (frame numbers, 1-based)
        [--midstills]          one still per shot, at the middle of the shot
        [--check]              print where every sign and name tag lands on screen, per shot
        [--jobs N] [--aa 2]    parallel workers for the full render; 2x supersampling

blocky_lite is read-only; add helpers here. Build each set once and bake() it; each shot is a
function of time t (seconds) that returns what is on screen. Looks: "day", "night", "room", "deep".
"""
import math
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from blocky_lite import *  # noqa: E402,F401,F403

TM = timing()
line, word = TM.line, TM.word
F1 = 1 / FPS  # one frame, in seconds

# ------------------------------------------------------------------ colours
SUIT, SUIT2 = "#1B1B21", "#26262E"
GOLDC = "#FFC933"
SKINS = ["#C68642", "#8D5524", "#E0AC69", "#6B4430", "#F1C27D"]
POLE = flat("#2E2E2E")


def glow(c, k=1.0):
    """A material that is its own light (lamps, screens, sparks)."""
    return flat(c, k)


# ------------------------------------------------------------------ extra blocks (add your own the same way)
_pk = noisy("#8A6844", .08, 61)
block("pier", lambda x, y: tuple(c * (.65 if y % 4 == 3 else 1) for c in _pk(x, y)))
block("tile", lambda x, y: "#EDE7DA" if (x // 8 + y // 8) % 2 else "#2A2624")       # checkered floor
_wp = noisy("#6E2A22", .05, 62)
block("wallp", lambda x, y: tuple(c * (.78 if x % 4 == 0 else 1) for c in _wp(x, y)))  # red panelled wall
_wb = noisy("#5E7088", .05, 63)
block("wallo", lambda x, y: tuple(c * (.85 if y in (0, 15) else 1) for c in _wb(x, y)))  # office wall
_db = noisy("#5A3A22", .06, 69)
block("doorb", lambda x, y: "#E0B040" if (x, y) in ((12, 8), (12, 9)) else _db(x, y))
block("water", T["water"], see_through=True)


# ------------------------------------------------------------------ people
def player(col="#1F4FA8", num="10", numcol="#FFFFFF", skin=SKINS[0], pants="#F2F2F2", helmet=True, mask="#A0A0A0",
           stripe="#FFFFFF", brow="flat"):
    """A football player: jersey colour + number front and back, helmet or bare head."""
    c = flat(col)
    head = ({"all": c, "-y": face_img(skin, helmet=col, mask=mask, stripe=stripe, brow=brow)} if helmet
            else {"all": flat("#2A1A10"), "-y": face_img(skin, hair="#2A1A10", brow=brow)})
    return Person(skin=flat(skin), torso=c, front=jersey_img(col, num, numcol), back=jersey_img(col, num, numcol),
                  pants=flat(pants), head=head)


def suit_front(inner, collar=None, chain=True, tie=None):
    """Front of an open jacket: dark lapels at the sides, what is under it in the middle."""
    def f(x, y):
        if x in (0, 7) or (x in (1, 6) and y >= 2):
            return SUIT
        if chain and ((y in (1, 2) and x in (2, 5)) or (y == 3 and x in (3, 4))):
            return GOLDC
        if collar and y == 0 and 2 <= x <= 5:
            return collar
        if tie and x in (3, 4) and 1 <= y <= 8:
            return tie
        return inner
    return texmat(f, 8, 12)


def suit_guy(skin=SKINS[2], hair="#121212", shades=True, inner="#F2F2F2", tie="#6E0F1E", chain=False, mouth="line"):
    s = flat(SUIT2)
    return Person(skin=flat(skin), torso=s, front=suit_front(inner, chain=chain, tie=tie), shoe=flat("#0E0E0E"),
                  head={"all": flat(hair), "-y": face_img(skin, hair=hair, shades=shades, mouth=mouth)})


_stripe = texmat(lambda x, y: (0.06, 0.06, 0.06) if x % 2 == 0 else (0.95, 0.95, 0.95), 8, 12)
_stripe4 = texmat(lambda x, y: (0.06, 0.06, 0.06) if x % 2 == 0 else (0.95, 0.95, 0.95), 4, 12)


def referee(k=0):
    skin = SKINS[k % len(SKINS)]
    hair = ["#2A1A10", "#4A3A2A", "#1A1A1A"][k % 3]
    cap = flat("#FAFAFA")
    return Person(skin=flat(skin), torso=_stripe, sleeve=_stripe4, pants=flat("#F0F0F0"),
                  head={"all": flat(hair), "-y": face_img(skin, hair=hair)},
                  extras={"head": [pbox(8.6, 8.6, 2, cap, pos=(0, 0, 7.5 * PX), pivot=(0.5, 0.5, 0)),
                                   pbox(8, 3.5, 0.8, cap, pos=(0, -5.5 * PX, 7.5 * PX), pivot=(0.5, 0.5, 0))]})


def robe_guy(skin="#D6A07A", hair="#2A2420", robe_c="#EDEBE6"):
    """Heavy-set, balding, white robe, gold chain (wide torso, belly, bigger arm spacing)."""
    def front(x, y):
        if y <= 3 and 2 <= x <= 5 and not (y == 3 and x in (2, 5)):
            return GOLDC if (y in (1, 2) and x in (2, 5)) or (y == 3 and x in (3, 4)) else skin
        return "#CFCBC2" if y == 7 else robe_c
    robe, hm, sk = flat(robe_c), flat(hair), flat(skin)
    return Person(skin=sk, torso=robe, front=texmat(front, 8, 12), pants=robe, shoe=flat("#6A4A3A"), armx=7.3,
                  head={"all": sk, "-y": face_img(skin, hair=hair, mouth="frown", brow="angry", bald=True, stubble="#B88A66")},
                  torso_scale=(1.32, 1.5, 1.0),
                  extras={"body": [pbox(9, 2, 6, robe, pos=(0, -3.6 * PX, 1 * PX), pivot=(0.5, 0.5, 0))],
                          "head": [pbox(8.4, 0.5, 3, hm, pos=(0, 4.1 * PX, 2 * PX), pivot=(0.5, 0.5, 0)),
                                   pbox(0.5, 8.4, 3, hm, pos=(-4.1 * PX, 0, 2 * PX), pivot=(0.5, 0.5, 0)),
                                   pbox(0.5, 8.4, 3, hm, pos=(4.1 * PX, 0, 2 * PX), pivot=(0.5, 0.5, 0))]})


# ------------------------------------------------------------------ props and effects
def in_hand(box_):
    """Put a pbox in a hand: pass as add={"arm1": [in_hand(pbox(...))]}."""
    box_.pos = (0, -2.6 * PX, -10.5 * PX)
    return box_


BILL = texmat(lambda x, y: "#E6F2D6" if (x in (0, 5) or y in (0, 3)) else "#4E9A42", 6, 4, emit=0.3)


def sparkle(pos, t, t0, dur=0.5, size=4):
    """A four-point glint that pops and turns."""
    if not (t0 <= t <= t0 + dur):
        return None
    u = (t - t0) / dur
    m = glow("#FFF6C8")
    return Node(pos, (0, 120 * u, 0), [pbox(size, 0.3, 0.8, m), pbox(0.8, 0.3, size, m)], scale=1.4 * math.sin(math.pi * u) + 0.2)


def nametag(text, pos, sc=0.28):
    """A small dark tag with white text; put it at z ~2.35 above a standing person."""
    return board([[(text, "#FFFFFF")]], pos, sc=sc, bg="#202020", depth=0.3, pad=1, label="tag")


SPL_M = [glow("#F4FBFF", 0.9), glow("#8ED4FF", 0.8), flat("#CFEFFF", 0.6)]
_sr = random.Random(3)
_SPLASH = [(_sr.uniform(6, 14), _sr.uniform(0, math.tau), (_sr.uniform(0.6, 2.6) if k % 3 else _sr.uniform(0, 0.5)),
            (_sr.uniform(3.5, 7.0) if k % 3 else _sr.uniform(7, 9.5))) for k in range(64)]


def splash(t, t0, at):
    """Cartoon splash of cubes plus a foam ring, starting at t0 at point `at` on the water."""
    if t < t0:
        return []
    dt, g, out = t - t0, 9.8 * 0.55, []
    for k, (s, ang, vh, vz) in enumerate(_SPLASH):
        z = at[2] + vz * dt - g * dt * dt / 2
        if z >= at[2] - 0.2:
            out.append(pbox(s, s, s, SPL_M[k % 3], pos=(at[0] + math.cos(ang) * vh * dt, at[1] + math.sin(ang) * vh * dt, max(at[2], z)),
                            rot=(dt * 230 + k * 57, dt * 170, 0)))
    for k in range(16):
        ang = k / 16 * math.tau
        rad = keys(dt, [(0, 0.3), (0.33, 1.8), (0.8, 2.6)], smooth=False)
        sc = keys(dt, [(0, 1.4), (0.33, 2.2), (0.8, 0.0)], smooth=False)
        if sc > 0:
            out.append(pbox(7, 7, 2, SPL_M[0], pos=(at[0] + math.cos(ang) * rad, at[1] + math.sin(ang) * rad, at[2] + 0.08), scale=sc))
    return out


def fish(col="#FF8A1E", fin="#FFFFFF", sc=1.6):
    bm, fm = flat(col, 0.5), flat(fin, 0.5)
    kids = [pbox(3, 8, 5, bm), pbox(3.2, 1.5, 5.2, fm, pos=(0, 0.5 * PX, 0)), pbox(1, 3, 6, fm, pos=(0, 5 * PX, 0)),
            pbox(1, 3, 2, fm, pos=(0, 0.5 * PX, 3.2 * PX))]
    for sx in (-1, 1):
        kids += [pbox(0.6, 1.4, 1.4, flat("#FFFFFF", 0.5), pos=(sx * 1.6 * PX, -2.4 * PX, 0.8 * PX)),
                 pbox(0.7, 0.7, 0.7, flat("#101010"), pos=(sx * 1.75 * PX, -2.6 * PX, 0.8 * PX))]
    return Node((0, 0, 0), (0, 0, 0), kids, scale=sc)


# ------------------------------------------------------------------ sets (each returns a baked Mesh; give each its own x)
def field_set(ox, seed=4):
    """Football grass with yard lines running away from the camera, hills and trees behind."""
    w, r = World(), random.Random(seed)
    for x in range(ox - 14, ox + 22):
        for y in range(-8, 22):
            w.put(x, y, -1, "line" if (x - ox) % 5 == 0 and y < 15 else "grass")
    for x in range(ox - 14, ox + 22):
        for y in range(15, 24):
            hgt = int(max(0, (y - 14) * .6 + math.sin(x * .7) * 1.2 + r.random() * 1.2))
            for z in range(hgt):
                w.put(x, y, z, "grass" if z == hgt - 1 else "dirt")
    for dx, y, z, h in ((-7, 13, 0, 5), (6, 13, 0, 4), (13, 14, 0, 5), (9, 18, 1, 5), (-3, 19, 2, 4), (17, 19, 2, 4)):
        w.tree(ox + dx, y, z, h)
    return bake(w.mesh())


def pier_set(ox):
    """Night pier over water, a lamp post, a lit skyline across the water, stars and a moon."""
    w, pc = World(), ox + 0.5
    w.fill(ox - 18, ox + 18, -16, 45, -3, -3, "water")
    w.fill(ox - 2, ox + 2, 0, 33, -1, -1, "pier")
    for y in range(0, 34, 4):
        for x in (ox - 2, ox + 2):
            w.put(x, y, -2, "log")
            w.put(x, y, -3, "log")
    return bake(w.mesh(), street_lamp(pc + 2.05, 2.6, 3.7), skyline(ox - 46, ox + 50, 74, seed=5), night_sky(pc))


def street_set(ox):
    """Night street: asphalt with a dashed line, sidewalk, lawn, a house with lit windows, trees."""
    w = World()
    for x in range(ox - 16, ox + 17):
        for y in range(-12, 18):
            w.put(x, y, -1, "dash" if y == -6 and x % 3 == 0 else "asphalt" if y <= -2 else "walk" if y <= 0 else "grass")
    house(w, ox - 6, 9)
    w.put(ox, 9, 0, "doorb")
    w.put(ox, 9, 1, "doorb")
    w.tree(ox - 10, 6, 0, 5)
    w.tree(ox + 10, 7, 0, 4)
    for y in range(1, 8):
        w.put(ox, y, -1, "walk")
    return bake(w.mesh(), street_lamp(ox + 3.6, -1.2, 3.9), skyline(ox - 50, ox + 50, 70, seed=8, hmin=10, hmax=26), night_sky(ox))


def room_set(ox, floor="tile", wall="wallp"):
    """Back room: floor, back wall at y = 5, side walls at x = ox +- 6, two wall lamps."""
    w = World()
    w.fill(ox - 5, ox + 5, -7, 4, -1, -1, floor)
    for z in range(8):
        for x in range(ox - 6, ox + 7):
            w.put(x, 5, z, "wood" if z == 0 else wall)
        for y in range(-7, 5):
            w.put(ox - 6, y, z, "wood" if z == 0 else wall)
            w.put(ox + 6, y, z, "wood" if z == 0 else wall)
    return bake(w.mesh(), [Box((0.25, 0.12, 0.35), glow("#FFD08A"), pos=(ox + 0.5 + sx * 3.6, 4.93, 2.5)) for sx in (-1, 1)])


def street_lamp(x, y, h):
    return [Box((0.14, 0.14, h), POLE, pos=(x, y, 0), pivot=(0.5, 0.5, 0)),
            Box((0.6, 0.1, 0.1), POLE, pos=(x - 0.25, y, h)),
            Box((0.32, 0.32, 0.28), glow("#FFE2A0"), pos=(x - 0.5, y, h - 0.15))]


def table(x, y, w=1.7, d=1.05, h=0.76, cloth=None):
    cloth = cloth or texmat(lambda i, j: "#C81E28" if (i // 2 + j // 2) % 2 else "#F4F0E8", 16, 16)
    return Box((w, d, h), cloth, pos=(x, y, 0), pivot=(0.5, 0.5, 0))


def chair(x, y, back_dir=1, back=True, mat=None):
    """back_dir +1: backrest on the +y side (the sitter faces -y)."""
    m = mat or T["wood"]
    out = [Box((0.55, 0.55, 0.08), m, pos=(x, y, 0.42), pivot=(0.5, 0.5, 0))]
    if back:
        out.append(Box((0.55, 0.06, 0.7), m, pos=(x, y + back_dir * 0.25, 0.5), pivot=(0.5, 0.5, 0)))
    for sx in (-1, 1):
        for sy in (-1, 1):
            out.append(Box((0.06, 0.06, 0.42), m, pos=(x + sx * 0.23, y + sy * 0.23, 0), pivot=(0.5, 0.5, 0)))
    return out


# ================================================================== shots: replace everything below
# One placeholder shot: a player on grass under a sign, waving. Write one shot() per script line
# (more when a line holds two pictures; cut on word(i, "...") for those).
FX = 0
FIELD = field_set(FX)
P1 = player("#1F4FA8", "10")


def shot_field(t):
    pos = (FX + 0.3, 1.5, 0)
    wv = wave(t, 0.6, 25)
    items = [FIELD, clouds(FX, 5, seed=4, t=t),
             P1(pos, 0, arms=((0, 0, -6), (-160, 0, -20 + wv)), head=(0, 0, wv * 0.3)), blob(pos)]
    if t < line(2):  # the close-up would cut the sign off: leave it out there
        items.append(board([[("YOUR SIGN", "#FFFFFF")]], (FX + 0.3, 3.5, 3.0), sc=1.0, bg="#1F4FA8", post="#2E2E2E", scale=pop(t, line(1))))
    return items


shot(0, Cam((FX + 0.3, -4.0, 1.6), (FX + 0.3, 2.0, 1.4), 30), "day", shot_field, "field")
shot(line(2), Cam((FX + 2.2, -2.6, 1.4), (FX + 0.3, 1.5, 1.3), 34), "day", shot_field, "field-close")

run(TM.end)
