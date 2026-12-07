#!/usr/bin/env python3
"""MelloChonk skin generator (MIT, BIG1990): a tape-replay keyboard front panel for the MPC's 1280x628 plugin screen.
Draws the tab pictures, film strips and switch images, and writes TUI.json / Q-Links.json (the MPC "Plugin Skins" folder).

    make_woodi_skin.py <params.json> <out dir>"""
import json, os, sys, shutil
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
W, H, CH = 1280, 628, 44
FD = "/usr/share/fonts/truetype/google-fonts/"
BOLD, MED, REG = FD + "Poppins-Bold.ttf", FD + "Poppins-Medium.ttf", FD + "Poppins-Regular.ttf"

PANEL = (24, 24, 27)
LINE = (76, 76, 86)
CREAM = (238, 232, 214)
DIM = (152, 150, 142)
AMBER = (255, 96, 64)
CAP = (24, 24, 27)
SEC = [(176, 58, 48), (214, 108, 44), (226, 168, 56), (232, 208, 120), (84, 154, 170), (60, 110, 150)]
SECN = ["CONTRABASS", "CELLO", "VIOLA", "VIOLIN", "TRUMPET", "HORN"]
S = 3   # supersampling for strips


def font(path, px):
    return ImageFont.truetype(path, max(1, int(px)))


def tracked(d, xy, text, f, fill, tracking=0.0, anchor="m", scale=1):
    """Draw text with letter spacing. anchor: l, m, r (horizontal), y is the vertical middle."""
    adv = [f.getlength(c) + tracking * f.size for c in text]
    total = sum(adv) - (tracking * f.size if text else 0)
    x, y = xy
    x0 = x - total / 2 if anchor == "m" else (x - total if anchor == "r" else x)
    for c, a in zip(text, adv):
        d.text((x0, y), c, font=f, fill=fill, anchor="lm")
        x0 += a


def wood(w, h, seed, dark, light, flip=False, contrast=1.0):
    rng = np.random.default_rng(seed)
    cols = rng.normal(size=(w * 3,))
    k = np.hanning(5); k /= k.sum()
    base = np.convolve(cols, k, mode="same")[:w]
    fine = np.convolve(rng.normal(size=w), np.hanning(3) / 1.5, mode="same")
    yy = np.linspace(0, 1, h)[:, None]
    wob = np.sin(yy * 6.0 + rng.uniform(0, 6)) * 0.6 + np.sin(yy * 17 + rng.uniform(0, 6)) * 0.25
    xs = np.arange(w)[None, :]
    rings = np.sin((xs + wob * 3.0 + base[None, :] * 1.5) * 0.9) * 0.5 + 0.5
    v = 0.55 * rings + 0.25 * (base[None, :] * 0.5 + 0.5) + 0.2 * (fine[None, :] * 0.5 + 0.5)
    v = np.clip((v - 0.5) * contrast + 0.5, 0, 1)
    dk, lt = np.array(dark), np.array(light)
    im = dk[None, None, :] * (1 - v[:, :, None]) + lt[None, None, :] * v[:, :, None]
    e = np.linspace(0, 1, w)[None, :]
    if flip:
        e = e[:, ::-1]
    im = im * (0.74 + 0.26 * e[:, :, None])
    return Image.fromarray(np.clip(im, 0, 255).astype("uint8"), "RGB")


# ------------------------------------------------------------------------------------------------ strips
def knob_frame(size, v, bipolar):
    n = size * S
    im = Image.new("RGB", (n, n), PANEL)
    d = ImageDraw.Draw(im)
    c = n / 2
    R = n * 0.34                      # cap radius
    a0, a1 = 135.0, 405.0             # degrees (clockwise from 3 o'clock): 7:30 .. 4:30
    # tick ring
    for i in range(11):
        a = np.radians(a0 + (a1 - a0) * i / 10.0)
        r1, r2 = n * 0.415, n * (0.47 if i % 5 == 0 else 0.445)
        col = CREAM if (i % 5 == 0) else DIM
        d.line((c + r1 * np.cos(a), c + r1 * np.sin(a), c + r2 * np.cos(a), c + r2 * np.sin(a)), fill=col, width=max(1, int(S * 1.4)))
    # soft shadow + cap
    sh = Image.new("L", (n, n), 0)
    ImageDraw.Draw(sh).ellipse((c - R, c - R + n * 0.03, c + R, c + R + n * 0.03), fill=150)
    sh = sh.filter(ImageFilter.GaussianBlur(n * 0.02))
    im.paste((8, 7, 6), (0, 0), sh)
    d = ImageDraw.Draw(im)
    d.ellipse((c - R, c - R, c + R, c + R), fill=(18, 16, 15), outline=(120, 118, 124), width=max(1, int(S * 1.6)))
    d.ellipse((c - R * 0.82, c - R * 0.82, c + R * 0.82, c + R * 0.82), fill=(40, 36, 33))
    d.arc((c - R * 0.82, c - R * 0.82, c + R * 0.82, c + R * 0.82), 200, 290, fill=(78, 70, 62), width=max(1, int(S * 1.2)))
    ang = np.radians(a0 + (a1 - a0) * v)
    d.line((c + R * 0.2 * np.cos(ang), c + R * 0.2 * np.sin(ang), c + R * 0.78 * np.cos(ang), c + R * 0.78 * np.sin(ang)),
           fill=CREAM, width=max(2, int(S * 2.4)))
    return im.resize((size, size), Image.LANCZOS)


def fader_frame(w, h, v):
    W2, H2 = w * S, h * S
    im = Image.new("RGB", (W2, H2), PANEL)
    d = ImageDraw.Draw(im)
    cx = W2 / 2
    top, bot = 30 * S, H2 - 30 * S        # cap centre travels top..bot
    # scale ticks
    for i in range(11):
        y = bot - (bot - top) * i / 10.0
        long = i % 5 == 0
        for sgn in (-1, 1):
            d.line((cx + sgn * 12 * S, y, cx + sgn * (21 if long else 17) * S, y), fill=CREAM if long else DIM, width=max(1, int(S * 1.2)))
    # slot
    d.rounded_rectangle((cx - 4 * S, top - 12 * S, cx + 4 * S, bot + 12 * S), radius=4 * S, fill=(8, 7, 6), outline=(70, 60, 52), width=max(1, S))
    y = bot - (bot - top) * v
    cw, ch = 40 * S, 27 * S
    sh = Image.new("L", (W2, H2), 0)
    ImageDraw.Draw(sh).rounded_rectangle((cx - cw / 2, y - ch / 2 + 3 * S, cx + cw / 2, y + ch / 2 + 3 * S), radius=4 * S, fill=160)
    sh = sh.filter(ImageFilter.GaussianBlur(3 * S))
    im.paste((6, 5, 5), (0, 0), sh)
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((cx - cw / 2, y - ch / 2, cx + cw / 2, y + ch / 2), radius=4 * S, fill=(222, 210, 180), outline=(120, 108, 88), width=max(1, S))
    d.rectangle((cx - cw / 2 + 2 * S, y - ch / 2 + 2 * S, cx + cw / 2 - 2 * S, y - ch / 2 + 5 * S), fill=(244, 236, 214))
    d.line((cx - cw / 2 + 5 * S, y, cx + cw / 2 - 5 * S, y), fill=(176, 52, 44), width=max(2, int(S * 2.4)))
    for k in (-1, 1):
        d.line((cx - cw / 2 + 5 * S, y + k * 6 * S, cx + cw / 2 - 5 * S, y + k * 6 * S), fill=(150, 138, 112), width=max(1, S))
    return im.resize((w, h), Image.LANCZOS)


def led_frame(size, on):
    n = size * S
    im = Image.new("RGB", (n, n), PANEL)
    d = ImageDraw.Draw(im)
    c = n / 2
    d.ellipse((c - n * 0.44, c - n * 0.44, c + n * 0.44, c + n * 0.44), fill=(14, 12, 11), outline=(104, 92, 78), width=max(1, int(S * 1.6)))
    r = n * 0.27
    if on:
        g = Image.new("L", (n, n), 0)
        ImageDraw.Draw(g).ellipse((c - r * 1.5, c - r * 1.5, c + r * 1.5, c + r * 1.5), fill=170)
        g = g.filter(ImageFilter.GaussianBlur(n * 0.08))
        im.paste(AMBER, (0, 0), g)
        d = ImageDraw.Draw(im)
        d.ellipse((c - r, c - r, c + r, c + r), fill=(255, 196, 80), outline=(255, 226, 150), width=max(1, S))
        d.ellipse((c - r * 0.5, c - r * 0.6, c - r * 0.05, c - r * 0.2), fill=(255, 244, 205))
    else:
        d.ellipse((c - r, c - r, c + r, c + r), fill=(66, 34, 20), outline=(98, 56, 34), width=max(1, S))
    return im.resize((size, size), Image.LANCZOS)


def switch_frame(labels, layout, cell, sel, fs=14):
    """layout: (cols, rows); cell (w, h); returns an image with pills and the zone rectangles."""
    cols, rows = layout
    cw, chh = cell
    w, h = cols * cw, rows * chh
    im = Image.new("RGB", (w * S, h * S), PANEL)
    d = ImageDraw.Draw(im)
    f = font(MED, fs * S)
    zones = []
    for i, lab in enumerate(labels):
        cx0, cy0 = (i % cols) * cw, (i // cols) * chh
        zones.append((cx0, cy0, cw, chh))
        x0, y0, x1, y1 = (cx0 + 3) * S, (cy0 + 3) * S, (cx0 + cw - 3) * S, (cy0 + chh - 3) * S
        on = i == sel
        d.rounded_rectangle((x0, y0, x1, y1), radius=7 * S, fill=(236, 190, 84) if on else (22, 19, 17),
                            outline=(255, 226, 150) if on else (96, 84, 72), width=max(1, int(1.5 * S)))
        if on:
            d.line((x0 + 9 * S, y0 + 3 * S, x1 - 9 * S, y0 + 3 * S), fill=(255, 240, 190), width=S)
        d.text(((x0 + x1) / 2, (y0 + y1) / 2), lab, font=f, fill=(34, 24, 12) if on else (196, 184, 160), anchor="mm")
    return im.resize((w, h), Image.LANCZOS), zones


def save_png(im, path):
    im.quantize(256, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE).save(path, optimize=True)


def strip(frames):
    w, h = frames[0].size
    out = Image.new("RGB", (w, h * len(frames)))
    for i, f in enumerate(frames):
        out.paste(f, (0, i * h))
    return out


# ------------------------------------------------------------------------------------------------ panel
class Tab:
    def __init__(self, name):
        self.name = name
        self.im = Image.new("RGB", (W, H), PANEL)
        self.d = ImageDraw.Draw(self.im)
        self.ctl = []          # dict(kind, param, x, y, w, h, ...)
        self.q = []
        self.hdr()

    def hdr(self):
        d = self.d
        tracked(d, (CH + 30, 34), "MELLOCHONK", font(BOLD, 30), CREAM, 0.18, "l")
        tracked(d, (CH + 30, 62), "TAPE  REPLAY  KEYBOARD", font(MED, 11), DIM, 0.34, "l")
        d.line((CH + 30, 84, W - CH - 30, 84), fill=LINE, width=2)
        for rx in (W - CH - 250, W - CH - 190):
            d.ellipse((rx - 22, 40 - 22, rx + 22, 40 + 22), outline=DIM, width=2)
            d.ellipse((rx - 6, 40 - 6, rx + 6, 40 + 6), outline=CREAM, width=2)
            for k in range(3):
                a = np.radians(90 + 120 * k)
                d.line((rx + 8 * np.cos(a), 40 + 8 * np.sin(a), rx + 19 * np.cos(a), 40 + 19 * np.sin(a)), fill=DIM, width=2)
        d.line((W - CH - 250 + 22, 40 + 17, W - CH - 190 - 22, 40 + 17), fill=AMBER, width=2)
        lg = Image.open(os.path.join(HERE, "big1990_logo.png")).convert("RGBA")
        a = np.array(lg); a[:, :, 0], a[:, :, 1], a[:, :, 2] = DIM
        lg = Image.fromarray(a); lg = lg.resize((int(18 * lg.width / lg.height), 18), Image.LANCZOS)
        self.im.paste(lg, (W - CH - 30 - lg.width, 30), lg)

    def card(self, x0, x1, y0, y1, title, color=None):
        d = self.d
        d.rounded_rectangle((x0, y0, x1, y1), radius=12, outline=LINE, width=2)
        f = font(BOLD, 13)
        tw = sum(f.getlength(c) + 0.22 * 13 for c in title)
        d.rectangle((x0 + 18, y0 - 12, x0 + 18 + tw + 20, y0 + 12), fill=PANEL)
        if color:
            d.rectangle((x0 + 24, y0 - 3, x0 + 32, y0 + 3), fill=color)
            tracked(d, (x0 + 40, y0), title, f, CREAM, 0.22, "l")
        else:
            tracked(d, (x0 + 28, y0), title, f, CREAM, 0.22, "l")

    def label(self, x, y, text, color=DIM, size=11, bold=False, tracking=0.16):
        tracked(self.d, (x, y), text, font(BOLD if bold else MED, size), color, tracking, "m")

    def knob(self, param, x, y, size=76, label=None, bi=False, lab_dy=None):
        self.ctl.append(dict(kind="knob", param=param, x=x - size // 2, y=y - size // 2, w=size, h=size, bi=bi, size=size))
        self.label(x, y + size // 2 + (lab_dy if lab_dy is not None else 10), label or param.upper())

    def fader(self, param, x, y, w=60, h=250):
        self.ctl.append(dict(kind="fader", param=param, x=x - w // 2, y=y - h // 2, w=w, h=h))

    def led(self, param, x, y, size=52, label="ON"):
        self.ctl.append(dict(kind="led", param=param, x=x - size // 2, y=y - size // 2, w=size, h=size, size=size))
        if label:
            self.label(x, y + size // 2 + 10, label)

    def switch(self, param, x, y, layout, cell, labels, fs=14):
        w, h = layout[0] * cell[0], layout[1] * cell[1]
        self.ctl.append(dict(kind="switch", param=param, x=x - w // 2, y=y - h // 2, w=w, h=h, layout=layout, cell=cell, labels=labels, fs=fs))


BIP = {"Tune", "Formant", "EQ Low", "EQ Low Mid", "EQ High Mid", "EQ High", "Delay L:R"}
MODEL_LABELS = ["CHOIR", "CELLO", "FLUTE", "VIOLINS"]


def tab_tape():
    t = Tab("TAPE")
    t.card(70, 330, 120, 600, "TAPE")
    t.switch("Model", 200, 205, (2, 2), (100, 40), MODEL_LABELS, 13)
    t.knob("Level", 135, 340, 66, "LEVEL")
    t.knob("Poly", 265, 340, 66, "POLY")
    t.knob("Key Noise", 135, 480, 66, "KEY NOISE")
    t.led("Key On", 230, 470, 44, "KEY ON")
    t.led("Key Off", 295, 470, 44, "KEY OFF")
    t.card(350, 770, 120, 600, "CHARACTER")
    for x, y, p, lb in [(425, 215, "Clean", "CLEAN"), (560, 215, "Formant", "FORMANT"), (695, 215, "Age", "AGE"),
                        (425, 385, "Sample Start", "START"), (560, 385, "Cutoff", "CUTOFF"), (695, 385, "Tune", "TUNE")]:
        t.knob(p, x, y, 70, lb, bi=p in BIP)
    t.label(470, 505, "PLAYBACK", DIM, 11)
    t.switch("Loop", 470, 550, (2, 1), (96, 34), ["LOOP", "ONE SHOT"], 12)
    t.knob("Bend Range", 660, 535, 56, "BEND", False, 8)
    t.card(790, 1210, 120, 600, "AMP  &  VIBRATO")
    for x, y, p, lb in [(865, 215, "Attack", "ATTACK"), (1000, 215, "Release", "RELEASE"), (1135, 215, "Vel > Amp", "VEL > AMP"),
                        (865, 385, "Vib Speed", "VIB SPEED"), (1000, 385, "MW Vib", "MW VIB"), (1135, 385, "AT Vib", "AT VIB")]:
        t.knob(p, x, y, 70, lb)
    t.label(1000, 510, "MOD WHEEL AND AFTERTOUCH SET THE VIBRATO DEPTH", DIM, 9, False, 0.12)
    t.q = ["Level", "Clean", "Formant", "Age", "Sample Start", "Cutoff", "Attack", "Release", "Vel > Amp", "Vib Speed", "MW Vib", "AT Vib",
           "Key Noise", "Poly", "Model", "Tune"]
    return t


def tab_fx1():
    t = Tab("FX 1")
    t.card(70, 440, 120, 600, "COMPRESSOR")
    t.led("Comp On", 140, 205, 50, "ON")
    for x, y, p, lb in [(255, 215, "Comp Threshold", "THRESHOLD"), (370, 215, "Comp Ratio", "RATIO"), (140, 400, "Comp Attack", "ATTACK"),
                        (255, 400, "Comp Release", "RELEASE"), (370, 400, "Comp Gain", "GAIN")]:
        t.knob(p, x, y, 66, lb)
    t.card(460, 800, 120, 600, "4-BAND  EQ")
    t.led("EQ On", 630, 195, 50, "ON")
    for x, y, p, lb in [(540, 310, "EQ Low", "LOW"), (720, 310, "EQ Low Mid", "LOW MID"), (540, 480, "EQ High Mid", "HIGH MID"), (720, 480, "EQ High", "HIGH")]:
        t.knob(p, x, y, 66, lb, True)
    t.card(820, 1210, 120, 600, "FLAVOUR")
    t.label(1015, 168, "TIMBRE", DIM, 11)
    t.switch("Flavour", 1015, 225, (2, 2), (88, 36), ["OFF", "RADIO", "PHONE", "TAPE"], 12)
    for x, y, p, lb in [(920, 365, "Flavour Depth", "DEPTH"), (1110, 365, "Flavour Distortion", "DISTORTION"),
                        (920, 510, "Flavour Noise", "NOISE"), (1110, 510, "Flavour Flutter", "FLUTTER")]:
        t.knob(p, x, y, 66, lb)
    t.q = ["Comp Threshold", "Comp Ratio", "Comp Attack", "Comp Release", "Comp Gain", "EQ Low", "EQ Low Mid", "EQ High Mid", "EQ High",
           "Flavour", "Flavour Depth", "Flavour Distortion", "Flavour Noise", "Flavour Flutter", "Level", "Age"]
    return t


def tab_fx2():
    t = Tab("FX 2")
    t.card(70, 530, 120, 600, "DELAY")
    t.led("Delay On", 300, 195, 50, "ON")
    for x, y, p, lb in [(170, 300, "Delay Time", "TIME"), (430, 300, "Delay L:R", "L : R"), (170, 480, "Delay Feedback", "FEEDBACK"), (430, 480, "Delay Mix", "MIX")]:
        t.knob(p, x, y, 70, lb, p in BIP)
    t.card(550, 1210, 120, 600, "SPRING  REVERB")
    t.led("Reverb On", 880, 195, 50, "ON")
    for x, y, p, lb in [(690, 300, "Reverb Pre-Delay", "PRE-DELAY"), (880, 300, "Reverb Time", "TIME"), (1070, 300, "Reverb Lo Cut", "LO CUT"),
                        (690, 480, "Reverb Diffusion", "DIFFUSION"), (880, 480, "Reverb Width", "WIDTH"), (1070, 480, "Reverb Mix", "MIX")]:
        t.knob(p, x, y, 70, lb)
    t.q = ["Delay Time", "Delay L:R", "Delay Feedback", "Delay Mix", "Reverb Pre-Delay", "Reverb Time", "Reverb Lo Cut", "Reverb Diffusion", "Reverb Width",
           "Reverb Mix", "Level", "Age", "Model", "Clean", "Formant", "Cutoff"]
    return t


# ------------------------------------------------------------------------------------------------ TUI / Q-Links
def bnd(x, y, w, h, focus="No", invalid="Show"):
    return {"version": 1, "acceptsHWFocus": focus, "showWhenDataModelInvalid": invalid, "whenVisible": "Always",
            "boundsType": "Absolute", "bounds": "%d %d %d %d" % (x, y, w, h)}


def comp(name, typ, data, b, remap=None, focus="No", invalid="Show"):
    return {"version": 2, "componentData": {"version": 1, "name": name, "type": typ, "data": data},
            "handle remapping": {"version": 1, "map": remap or []}, "bounds": bnd(*b, focus=focus, invalid=invalid)}


def definition(parts):
    clear = {"version": 1, "focussed": {"version": 1, "colour": "00000000", "image": ""}, "unfocussed": {"version": 1, "colour": "00000000", "image": ""}}
    return {"version": 2, "actions": [{"version": 1, "onAction": "Mouse Down", "handler": "Q-Link", "handleName": "Data", "additionalData": ""}],
            "backgroundData": clear, "ignoreMousePresses": False, "disableCoarseDataWheel": False, "componentsData": parts}


def button(name, on, off, bid, n, b):
    return comp(name, "Button", {"version": 2, "onImage": on, "offImage": off, "buttonId": bid, "numButtonsInGroup": n,
                                 "handleName": "Data", "gestureBehaviour": "Instant"}, b)


def build(params_json, out):
    P = json.load(open(params_json))["params"]
    idx = {p["name"]: p["index"] for p in P}
    info = {p["name"]: p for p in P}
    shutil.rmtree(out, ignore_errors=True)
    os.makedirs(out)
    Image.new("RGBA", (4, 4), (0, 0, 0, 0)).save(os.path.join(out, "clear.png"))
    # shared strips
    NF = 64
    saved = {}

    def knob_strip(size, bi):
        nm = "knob%d%s.png" % (size, "b" if bi else "u")
        if nm not in saved:
            save_png(strip([knob_frame(size, i / (NF - 1), bi) for i in range(NF)]), os.path.join(out, nm)); saved[nm] = 1
        return nm

    def fader_strip(w, h):
        nm = "fader%dx%d.png" % (w, h)
        if nm not in saved:
            save_png(strip([fader_frame(w, h, i / (NF - 1)) for i in range(NF)]), os.path.join(out, nm)); saved[nm] = 1
        return nm

    tabs = [tab_tape(), tab_fx1(), tab_fx2()]
    defs, tabjson = [], []
    for ti, t in enumerate(tabs):
        t.im.save(os.path.join(out, "_bg%d.png" % ti))
        parts = []
        # decorate the tab picture with the wood cheeks and a badge
        bgim = decorate(t.im.copy())
        bgim.save(os.path.join(out, "tab%d.png" % (ti + 1)))
        os.remove(os.path.join(out, "_bg%d.png" % ti))
        prev = bgim.copy()
        for ci, c in enumerate(t.ctl):
            p = c["param"]
            pi = idx[p]
            tag = "%d_%d" % (ti, ci)
            dname = "c" + tag
            kind = c["kind"]
            if kind == "knob":
                nm = knob_strip(c["size"], c["bi"])
                inner = [comp("strip", "Knob", {"version": 3, "knobType": "FilmStrip", "filmStrip": nm, "numFrames": NF, "invert": False,
                                                  "dragOrientation": "Vertical", "handleName": "Data"}, (0, 0, c["w"], c["h"]))]
                v = info[p]["default"]
                fr = knob_frame(c["size"], v, c["bi"]); prev.paste(fr, (c["x"], c["y"]))
            elif kind == "fader":
                nm = fader_strip(c["w"], c["h"])
                inner = [comp("strip", "Knob", {"version": 3, "knobType": "FilmStrip", "filmStrip": nm, "numFrames": NF, "invert": False,
                                                  "dragOrientation": "Vertical", "handleName": "Data"}, (0, 0, c["w"], c["h"]))]
                prev.paste(fader_frame(c["w"], c["h"], info[p]["default"]), (c["x"], c["y"]))
            elif kind == "led":
                for on in (0, 1):
                    led_frame(c["size"], bool(on)).save(os.path.join(out, "led%d_%s.png" % (c["size"], "on" if on else "off")))
                inner = [button("toggle", "led%d_on.png" % c["size"], "led%d_off.png" % c["size"], 1, 1, (0, 0, c["w"], c["h"]))]
                prev.paste(led_frame(c["size"], info[p]["default"] > 0.5), (c["x"], c["y"]))
            else:   # switch
                n = len(c["labels"])
                frames, zones = [], None
                for s in range(n):
                    im, zones = switch_frame(c["labels"], c["layout"], c["cell"], s, c["fs"]); frames.append(im)
                nm = "sw%d.png" % (ti * 100 + ci)
                save_png(strip(frames), os.path.join(out, nm))
                inner = [comp("pic", "Image", {"version": 2, "imageType": "FilmStrip", "colour": "0", "image": nm, "numFrames": n, "handleName": "Data"},
                              (0, 0, c["w"], c["h"]))]
                for i, z in enumerate(zones):
                    inner.append(button("z%d" % i, "clear.png", "clear.png", i, n, z))
                dflt = int(round(info[p]["default"] * (n - 1)))
                prev.paste(frames[dflt], (c["x"], c["y"]))
            defs.append({"key": dname, "value": definition(inner)})
            parts.append(comp(p, dname, {"version": 1, "handleName": "Data"}, (c["x"], c["y"], c["w"], c["h"]),
                              remap=[{"key": "Data", "value": "Parameter %d" % pi}], focus="Yes", invalid="Hide"))
        prev.save(os.path.join(out, "..", "preview_tab%d.png" % (ti + 1)))
        bgd = {"version": 1, "focussed": {"version": 1, "colour": "ff080808", "image": "tab%d.png" % (ti + 1)},
               "unfocussed": {"version": 1, "colour": "ff080808", "image": "tab%d.png" % (ti + 1)}}
        tabjson.append({"version": 1, "tabName": t.name, "fnKeyIndex": ti, "fnKeySubIndex": 0,
                        "componentDefinition": {"version": 2, "actions": [], "backgroundData": bgd, "ignoreMousePresses": False,
                                                "disableCoarseDataWheel": False, "componentsData": parts}, "qlinkBoundsData": []})
    repl = []
    for p in P:
        if p["kind"] == "choice":
            repl.append({"key": "Parameter %d" % p["index"], "value": p["choices"]})
        elif p["kind"] == "bool":
            repl.append({"key": "Parameter %d" % p["index"], "value": ["Off", "On"]})
    tui = {"pageData": {"version": 1, "componentDefinitions": {"version": 2, "importFiles": [], "localComponentDefinitions": defs},
                        "replacementStrings": repl, "info": {"version": 1, "type": "CompleteDescription"}, "tabs": tabjson}}
    json.dump(tui, open(os.path.join(out, "TUI.json"), "w"), indent=1)
    qmap = []
    for ti, t in enumerate(tabs, 1):
        q = {"Q-Link %d" % (k + 1): (idx[t.q[k]] if k < len(t.q) else -1) for k in range(16)}
        qmap.append({"Tab": ti, "SubTab": 1, "Bank Direction": "RowTopDown", "Q-Links": q})
    pm = {"Q-Link %d" % (k + 1): k for k in range(16)}
    json.dump({"version": 4, "info": {"version": 1, "type": "CompleteDescription"},
               "Screen Mode Q-Links": {"version": 4, "map": qmap}, "Program Mode Q-Links": pm}, open(os.path.join(out, "Q-Links.json"), "w"), indent=1)
    print("skin:", len(os.listdir(out)), "files,", sum(os.path.getsize(os.path.join(out, f)) for f in os.listdir(out)) // 1024, "KB")


def decorate(im):
    bg = im.convert("RGB")
    L = wood(CH, H, 5, (48, 28, 14), (128, 82, 44), contrast=1.1)
    R = wood(CH, H, 13, (48, 28, 14), (128, 82, 44), flip=True, contrast=1.1)
    bg.paste(L, (0, 0)); bg.paste(R, (W - CH, 0))
    d = ImageDraw.Draw(bg)
    for xx in (CH, W - CH - 2):
        d.rectangle((xx, 0, xx + 1, H), fill=(8, 8, 10))
    # badge on the left cheek: a small cream plate with the model name set vertically
    wm = Image.new("RGBA", (200, 24), (0, 0, 0, 0))
    ImageDraw.Draw(wm).text((100, 12), "T A P E   R E P L A Y", font=font(BOLD, 12), fill=CREAM + (255,), anchor="mm")
    wm = wm.crop(wm.getbbox()).rotate(90, expand=True)
    pw, ph = 30, wm.height + 36
    px, py = (CH - pw) // 2, (H - ph) // 2
    d.rounded_rectangle((px, py, px + pw, py + ph), radius=8, fill=(16, 16, 18), outline=(200, 80, 56), width=2)
    bg.paste(wm, (px + (pw - wm.width) // 2, py + (ph - wm.height) // 2), wm)
    return bg


if __name__ == "__main__":
    build(sys.argv[1], sys.argv[2])
