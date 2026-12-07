#!/usr/bin/env python3
"""MelloChonk factory presets -> presets.inc (levels from volumes.json)."""
import json, os, sys
OUT = sys.argv[1] if len(sys.argv) > 1 else "/home/claude/mpc-plugin-builder-sdk/plugins/MelloChonk/src/presets.inc"
VOLF = os.path.join(os.path.dirname(os.path.abspath(__file__)), "volumes.json")
vols = json.load(open(VOLF)) if os.path.exists(VOLF) else {}
K = {"poly":"kPoly","kn":"kKeyOnLvl","kfl":"kKeyOffLvl","dlp":"kDlLp","dbf":"kDlBellF","dbg":"kDlBellG","clean":"kClean","form":"kFormant","age":"kAge","start":"kStart","cut":"kCutoff","atk":"kAtk","rel":"kRel",
     "vel":"kVelAmp","tune":"kTune","vs":"kVibSpeed","mw":"kMwVib","at":"kAtVib",
     "cthr":"kCompThr","cr":"kCompRatio","ca":"kCompAtk","crl":"kCompRel","cg":"kCompGain",
     "eql":"kEqLow","eqlm":"kEqLoMid","eqhm":"kEqHiMid","eqh":"kEqHigh",
     "dlt":"kDlTime","dlr":"kDlRatio","dlf":"kDlFb","dlm":"kDlMix",
     "rvp":"kRvPre","rvt":"kRvTime","rvl":"kRvLoCut","rvd":"kRvDiff","rvw":"kRvWidth","rvm":"kRvMix",
     "fd":"kFlavDepth","fdr":"kFlavDrive","fn":"kFlavNoise","ff":"kFlavFlutter","bend":"kBend","mb":"kModelB","ta":"kTransA","tb":"kTransB","bl":"kBlend","ts":"kTapeSpeed"}
BOOLS = {"ko":"kKeyOn","kf":"kKeyOff","comp":"kCompOn","eq":"kEqOn","dl":"kDlOn","rv":"kRvOn"}
MODEL = {"choir":0,"cello":1,"flute":2,"violins":3}; FL = {"off":0,"radio":1,"phone":2,"tape":3}
progs = []
def P(name, model, loop="loop", fl="off", **kw):
    d = {"kModel": MODEL[model], "kLoop": 0 if loop == "loop" else 1, "kFlavMode": FL[fl]}
    for k, v in kw.items():
        if k == "clean": d["kClean"] = 1.0 if v >= 35 else 0.0
        elif k in BOOLS: d[BOOLS[k]] = 1.0 if v else 0.0
        else: d[K[k]] = float(v)
    progs.append((name, d))

# ---- Choirs -------------------------------------------------------------------------------------------------------
P("Choir Classic", "choir", age=30, clean=20, rv=1, rvt=1.8, rvm=18)
P("Choir Swell", "choir", atk=900, rel=900, age=25, rv=1, rvt=3.4, rvm=26, rvp=25)
P("Choir Tape Worn", "choir", age=75, clean=0, fl="tape", fd=45, ff=20, rv=1, rvt=1.6, rvm=16)
P("Choir Cathedral", "choir", atk=350, rel=1500, age=20, rv=1, rvt=6.0, rvm=42, rvl=180, rvp=40, rvw=100)
P("Choir Whisper", "choir", form=-45, cut=4800, vel=70, atk=120, clean=40, age=40, rv=1, rvt=2.4, rvm=24)
# ---- Strings ------------------------------------------------------------------------------------------------------
P("Violins Dream", "violins", atk=30, rel=500, age=35, mw=60, rv=1, rvt=2.6, rvm=24, dl=1, dlt=420, dlf=30, dlm=14)
P("Violins Pop", "violins", atk=4, rel=90, comp=1, cthr=-20, cr=3.5, cg=4, clean=40, form=25, rv=1, rvt=1.2, rvm=14)
P("Violins Vibrato", "violins", mw=100, at=60, vs=5.9, age=25, rv=1, rvt=2.0, rvm=18)
P("Cello Mournful", "cello", atk=60, rel=450, form=-25, age=45, mw=50, rv=1, rvt=3.0, rvm=22, cut=6500)
P("Cello Slow Bow", "cello", atk=700, rel=900, age=30, rv=1, rvt=3.2, rvm=24, eqlm=2.0)
# ---- Flutes -------------------------------------------------------------------------------------------------------
P("Flute Classic", "flute", age=35, mw=45, rv=1, rvt=1.6, rvm=18)
P("Flute Breath", "flute", atk=40, rel=260, clean=0, kn=60, age=45, form=20, rv=1, rvt=2.2, rvm=20)
P("Flute Echo", "flute", age=30, dl=1, dlt=480, dlr=20, dlf=45, dlm=30, rv=1, rvt=2.0, rvm=16)
P("Flute Cassette", "flute", age=70, fl="phone", fd=30, fn=25, ff=25, clean=0, rv=1, rvt=1.2, rvm=14)
P("Flute Lead", "flute", poly=4, atk=6, rel=140, mw=70, age=20, clean=35, comp=1, cthr=-22, cr=3, cg=4, dl=1, dlt=360, dlf=25, dlm=16)
# ---- Pads ---------------------------------------------------------------------------------------------------------
P("Warm Pad", "violins", atk=500, rel=900, age=25, cut=3400, form=-30, rv=1, rvt=3.4, rvm=28)
P("Cloud Pad", "choir", atk=1600, rel=1800, age=20, cut=5500, clean=45, rv=1, rvt=5.2, rvm=40, rvw=100, rvp=35)
P("Aged Pad", "cello", atk=450, rel=1000, age=90, fl="tape", fd=40, ff=35, cut=4200, rv=1, rvt=2.8, rvm=26)
P("Dark Pad", "choir", atk=700, rel=1200, cut=1800, form=-60, age=30, rv=1, rvt=4.0, rvm=30, rvl=90)
P("Glass Pad", "violins", atk=900, rel=1400, form=60, cut=12000, clean=50, age=15, dl=1, dlt=520, dlr=-25, dlf=40, dlm=26, rv=1, rvt=4.4, rvm=30)
# ---- Tape ---------------------------------------------------------------------------------------------------------
P("Lo-Fi Radio", "violins", age=80, fl="radio", fd=70, fn=30, ff=20, clean=0, rv=1, rvt=1.0, rvm=12)
P("Phone Call Choir", "choir", age=55, fl="phone", fd=75, fn=25, clean=0)
P("Wobbly Tape", "flute", age=100, ff=70, clean=0, fl="tape", fd=35, mw=60, rv=1, rvt=1.8, rvm=16)
P("Dusty Cassette", "cello", age=85, fl="tape", fd=60, fdr=25, fn=45, ff=30, clean=0, cut=7000, rv=1, rvt=1.4, rvm=14)
P("Crunchy Mello", "violins", age=40, fdr=60, fl="tape", fd=35, comp=1, cthr=-24, cr=4, cg=6, clean=10)
# ---- Cinematic ----------------------------------------------------------------------------------------------------
P("Horror Choir", "choir", age=95, form=-80, fn=40, ff=45, atk=300, rel=1600, tune=-25, rv=1, rvt=6.5, rvm=45, rvw=100)
P("Echo Chamber", "violins", atk=200, rel=700, dl=1, dlt=620, dlr=30, dlf=62, dlm=40, rv=1, rvt=4.5, rvm=34)
P("Slow Motion", "cello", atk=1800, rel=2400, age=60, ff=30, rv=1, rvt=6.0, rvm=38, rvp=60, cut=4500)
P("Drone Cello", "cello", atk=1200, rel=2000, poly=6, age=50, form=-50, cut=2600, rv=1, rvt=5.5, rvm=34, eql=3.0, eq=1)
P("Sci-Fi Flute", "flute", mw=100, at=100, vs=7.5, form=45, age=60, dl=1, dlt=700, dlr=40, dlf=72, dlm=42, rv=1, rvt=3.6, rvm=28)
# ---- Dual Tape (sound A + B) --------------------------------------------------------------------------------------
P("Violins + Choir", "violins", mb=0, bl=50, age=30, rv=1, rvt=2.4, rvm=22)
P("Cello + Flute", "cello", mb=2, bl=45, age=35, mw=40, rv=1, rvt=2.0, rvm=18)
P("Choir Octave Up", "choir", mb=0, tb=2, bl=40, atk=60, age=25, rv=1, rvt=3.0, rvm=24)
P("Deep Choir", "choir", mb=0, ta=1, tb=0, bl=50, cut=6000, age=30, rv=1, rvt=3.4, rvm=26)
P("Flute Strings Octave", "flute", mb=3, tb=2, bl=35, age=30, rv=1, rvt=2.2, rvm=20)
P("Slow Tape Choir", "choir", ts=-35, age=50, ff=30, atk=80, rv=1, rvt=2.8, rvm=22)

with open(OUT, "w") as f:
    f.write("// generated by gen_presets.py -- do not edit\n")
    for i, (name, d) in enumerate(progs):
        d = dict(d); d["kLevel"] = vols.get(str(i), -3.0)
        items = ", ".join("{%s, %.1ff}" % (k, v) if k != "kLevel" else "{kLevel, %.1ff}" % v for k, v in d.items())
        f.write('program("%s", {%s});\n' % (name, items))
print(len(progs), "presets ->", OUT)
