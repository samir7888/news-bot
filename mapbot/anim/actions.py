"""Procedural body animation. Each action returns a pose dict for time t (seconds), facing right.
Hand targets are relative to the shoulder (px, y down); foot targets = (dx from body centre, lift above ground)."""
import math
from .skx import kf, ease

ACTIONS = ["idle", "walk", "run", "attack", "shoot", "pray", "meditate", "bow", "point", "cast",
           "roar", "fall", "kneel", "fly", "laugh", "hips", "grow", "lift", "sign", "present"]
MOVING = {"walk", "run", "fly"}


def base():
    return dict(lean=0.0, tilt=0.0, bob=0.0, crouch=0.0, rh=(14, 205), lh=(-14, 205), rf=(22, 0), lf=(-22, 0),
                rot=0.0, pivot="feet", sit=False, prop_dir=-82.0, prop_hand="r", dx=0.0, dy=0.0,
                scale=1.0, pull=0.0, arrow=None, aura=False, speed=0.0, cycle=0.0)


def pose(action, t):
    p = base()
    f = globals().get("_" + action, _idle)
    f(p, t)
    # tiny life on top of everything
    p["tilt"] += 1.2 * math.sin(t * 1.7)
    return p


def _idle(p, t):
    b = math.sin(2 * math.pi * t / 2.4)
    p["bob"] = 2.5 * b
    p["rh"] = (14 + 2 * b, 205)
    p["lh"] = (-14 - 2 * b, 205)
    p["lean"] = 0.8 * b


def _hips(p, t):
    _idle(p, t)
    p["rh"] = (58, 128)
    p["lh"] = (-58, 128)
    p["lean"] = -3
    p["tilt"] = -2
    p["rf"], p["lf"] = (34, 0), (-34, 0)


def _walk(p, t, fq=1.1, S=62, lift=42, arm=52, lean=4, bob=8):
    ph = 2 * math.pi * fq * t
    p["rf"] = (S * math.cos(ph), lift * max(0, -math.sin(ph)))
    p["lf"] = (-S * math.cos(ph) * 1.0, lift * max(0, math.sin(ph)))
    p["bob"] = bob * abs(math.cos(ph)) - bob / 2
    p["rh"] = (14 - arm * math.cos(ph), 198)
    p["lh"] = (-14 + arm * math.cos(ph), 198)
    p["lean"] = lean
    p["speed"] = S * 2 * math.pi * fq * 0.62
    p["prop_dir"] = -76


def _run(p, t):
    _walk(p, t, fq=2.1, S=96, lift=95, arm=70, lean=15, bob=16)
    p["rh"] = (60 - 70 * math.cos(2 * math.pi * 2.1 * t), 120)
    p["lh"] = (-60 + 70 * math.cos(2 * math.pi * 2.1 * t), 120)
    p["prop_dir"] = -60


def _attack(p, t):
    c = (t % 1.4) / 1.4
    p["rh"] = kf(c, [(0, (30, 195)), (0.25, (-50, -150)), (0.42, (-40, -195)), (0.52, (175, 70)),
                     (0.72, (115, 120)), (1, (30, 195))])
    p["lh"] = kf(c, [(0, (-14, 205)), (0.4, (-90, 60)), (0.52, (-60, 140)), (1, (-14, 205))])
    p["lean"] = kf(c, [(0, 0), (0.25, -12), (0.42, -17), (0.52, 22), (0.72, 10), (1, 0)])
    p["prop_dir"] = kf(c, [(0, -70), (0.25, -125), (0.42, -135), (0.52, 35), (0.72, 15), (1, -70)])
    p["rf"], p["lf"] = (72, 0), (-62, 0)
    p["crouch"] = kf(c, [(0, 20), (0.42, 30), (0.52, 50), (1, 20)])
    p["dx"] = kf(c, [(0, 0), (0.42, -10), (0.52, 22), (1, 0)])


def _shoot(p, t):
    c = (t % 2.6) / 2.6
    pull = kf(c, [(0, 0), (0.55, 1), (0.84, 1), (0.88, 0), (1, 0)])
    p["pull"] = pull
    p["rh"] = (140 - 118 * pull, -12)
    p["lh"] = (190, -18)
    p["prop_hand"] = "l"
    p["rf"], p["lf"] = (52, 0), (-52, 0)
    p["lean"] = -3
    p["crouch"] = 8
    if 0.88 <= c < 1.0:
        p["arrow"] = (c - 0.88) / 0.12


def _pray(p, t):
    b = math.sin(2 * math.pi * t / 3.2)
    p["sit"] = True
    p["rh"], p["lh"] = (-50, 92 + b), (50, 92 + b)
    p["bob"] = 1.5 * b
    p["aura"] = True


def _meditate(p, t):
    b = math.sin(2 * math.pi * t / 3.2)
    p["sit"] = True
    p["rh"], p["lh"] = (62, 215), (-62, 215)
    p["bob"] = 1.5 * b
    p["aura"] = True


def _bow(p, t):
    c = (t % 3.0) / 3.0
    p["rh"], p["lh"] = (-50, 95), (50, 95)
    p["lean"] = kf(c, [(0, 0), (0.25, 24), (0.6, 24), (0.85, 0), (1, 0)])
    p["tilt"] = p["lean"] * 0.4


def _point(p, t):
    k = ease(t / 0.5)
    p["rh"] = (14 + 190 * k, 205 - 270 * k + 4 * math.sin(t * 3))
    p["lh"] = (-58, 130)
    p["lean"] = 3 * k
    p["rf"], p["lf"] = (36, 0), (-36, 0)


def _cast(p, t):
    pulse = math.sin(2 * math.pi * t / 1.3)
    k = ease(t / 0.6)
    p["rh"] = (14 + 110 * k, 205 - 400 * k + 8 * pulse)
    p["lh"] = (-14 - 110 * k, 205 - 400 * k + 8 * pulse)
    p["rf"], p["lf"] = (46, 0), (-46, 0)
    p["lean"] = -4 * k
    p["tilt"] = -3 * k
    p["aura"] = True


def _roar(p, t):
    c = (t % 1.6) / 1.6
    p["lean"] = kf(c, [(0, -6), (0.3, -16), (0.5, 12), (0.8, -6), (1, -6)])
    p["tilt"] = kf(c, [(0, 0), (0.3, -14), (0.5, 4), (1, 0)])
    p["rh"], p["lh"] = (110, 40), (-110, 40)
    p["rf"], p["lf"] = (55, 0), (-55, 0)
    p["crouch"] = 18
    p["dx"] = 2.5 * math.sin(t * 50) if 0.3 < c < 0.7 else 0


def _fall(p, t):
    k = ease(t / 0.9)
    p["rot"] = -92 * k + (3 * math.sin((t - 0.9) * 9) * math.exp(-(t - 0.9) * 3) if t > 0.9 else 0)
    p["rh"], p["lh"] = (60 + 80 * k, 120 - 160 * k), (-60 - 60 * k, 100 - 120 * k)
    p["rf"], p["lf"] = (30, 0), (-30, 0)
    p["tilt"] = -10 * k


def _kneel(p, t):
    b = math.sin(2 * math.pi * t / 3)
    k = ease(t / 0.7)
    p["crouch"] = 150 * k
    p["rf"], p["lf"] = (50, 0), (-70, 0)
    p["rh"], p["lh"] = (30, 170), (-20, 190)
    p["lean"] = 8 * k + b
    p["tilt"] = 14 * k


def _fly(p, t):
    b = math.sin(2 * math.pi * t / 1.8)
    p["rot"] = 78
    p["pivot"] = "pelvis"
    p["rh"], p["lh"] = (22, -226), (-22, -226)
    p["rf"], p["lf"] = (14, 20 + 12 * b), (-14, 8 - 12 * b)
    p["dy"] = -260 + 10 * b
    p["lean"] = 0
    p["tilt"] = -40
    p["speed"] = 260
    p["prop_dir"] = -78


def _laugh(p, t):
    sh = math.sin(2 * math.pi * 6 * t)
    p["lean"] = -7 + 2.5 * sh
    p["tilt"] = -14 + 2 * sh
    p["rh"], p["lh"] = (40, 118), (-40, 118)
    p["bob"] = 3 * sh
    p["rf"], p["lf"] = (36, 0), (-36, 0)


def _grow(p, t):
    _idle(p, t)
    p["scale"] = 1 + 0.9 * ease(t / 2.2)
    p["rh"], p["lh"] = (70, 130), (-70, 130)


def _lift(p, t):
    b = math.sin(2 * math.pi * t / 1.6)
    p["rh"], p["lh"] = (34, -218 + 4 * b), (-34, -218 + 4 * b)
    p["lean"] = -2
    p["rf"], p["lf"] = (42, 0), (-42, 0)
    p["crouch"] = 10 + 4 * b
    p["prop_dir"] = -90


def _sign(p, t):
    """Writing/signing action: right hand moves in a small looping script motion
    over a table, left hand rests on the scroll to hold it flat."""
    # right hand traces a writing loop
    wx = 20 + 28 * math.cos(t * 3.8)
    wy = 155 + 18 * math.sin(t * 3.8)
    p["rh"] = (wx, wy)
    p["lh"] = (-60, 148)       # left hand steadies the scroll
    p["lean"] = 6 + 2 * math.sin(t * 1.1)
    p["tilt"] = 8
    p["rf"], p["lf"] = (30, 0), (-30, 0)
    p["prop_dir"] = -68
    p["prop_hand"] = "r"


def _present(p, t):
    """One hand raised open toward viewer, the other at side — formal presentation."""
    b = math.sin(2 * math.pi * t / 2.8)
    p["rh"] = (130 + 6 * b, -60 + 4 * b)   # raised presenting hand
    p["lh"] = (-30, 180)
    p["lean"] = -3 + b
    p["rf"], p["lf"] = (30, 0), (-30, 0)
