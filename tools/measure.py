import subprocess, numpy as np, json, os, sys, re
SO="/home/claude/mpc-plugin-builder-sdk/plugins/MelloChonk/build/native/mellochonk.so"; SR=44100
H="/home/claude/work/harness"
VOLF="volumes.json"
n=len(re.findall(r'^program\(', open("/home/claude/mpc-plugin-builder-sdk/plugins/MelloChonk/src/presets.inc").read(), re.M))
vols=json.load(open(VOLF)) if os.path.exists(VOLF) else {}
cur={}
for ln in open("/home/claude/mpc-plugin-builder-sdk/plugins/MelloChonk/src/presets.inc"):
    m=re.match(r'program\("([^"]+)".*\{kLevel, (-?[\d.]+)f\}',ln)
    if m: cur[m.group(1)]=float(m.group(2))
names=[re.match(r'program\("([^"]+)"',l).group(1) for l in open("/home/claude/mpc-plugin-builder-sdk/plugins/MelloChonk/src/presets.inc") if l.startswith("program(")]
db=lambda v:20*np.log10(max(v,1e-9))
res={}
notes=[48,55,60,64,67,72]
for i in range(n):
    sc=[f"0 program {i}"]+[f"200 noteon {x} 100" for x in notes]+[f"{int(3.0*SR)} noteoff {x} 0" for x in notes]
    open("m.txt","w").write("\n".join(sc)+"\n")
    subprocess.run([H,SO,"m.txt","m.raw","5.5"],check=True,capture_output=True)
    a=np.fromfile("m.raw",dtype=np.float32).reshape(-1,2); assert np.isfinite(a).all()
    m=a.mean(axis=1); w=SR//2; best=-200
    for t in range(0,len(m)-w,w//4): best=max(best,db(np.sqrt((m[t:t+w]**2).mean())))
    res[i]=(best,db(np.abs(a).max()))
target=float(sys.argv[1]) if len(sys.argv)>1 else -19
new={}
for i,(rms,pk) in res.items():
    v=vols.get(str(i),-3.0)
    adj=min(target-rms,-3.0-pk)
    new[str(i)]=round(float(max(-40.0,min(12.0,v+adj))),1)
json.dump(new,open(VOLF,"w"))
r=[x[0] for x in res.values()]
print("rms range",round(min(r),1),round(max(r),1),"peak max",round(max(x[1] for x in res.values()),1),"vol range",min(new.values()),max(new.values()))
