"""Bistro 003: standalone native WARP scenes, no engine/geometry changes."""
import argparse, collections, hashlib, json, math, pathlib, re, shutil, zipfile
from bistro_003_exact import apply_exact, selftest, GLASS

def load(p): return json.loads(p.read_text(encoding="utf-8"))
def save(p,v):
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(v,indent=2,allow_nan=False),encoding="utf-8")
def tokens(s):
    s=re.sub(r"([a-z0-9])([A-Z])",r"\1 \2",str(s or ""))
    return re.sub(r"[^a-z0-9]+"," ",s.lower()).strip()
def has(s,pattern): return bool(re.search(pattern,s))
GLASS=r"\b(glass|glassware|wineglass|wine glass|goblet|tumbler|champagne flute|drinking glass|window glass|bottleglass)\b"
OPAQUE=r"\b(frame|wood|wooden|metal|steel|brass|ceramic|porcelain|label|cork|cap|handle|liquid|frosted|mirror|broken|dirt|stained)\b"
def classify(name,owners):
    n=tokens(name)
    if has(n,GLASS) and not has(n,OPAQUE): return "glass"
    if has(n,r"\b(cutlery|silverware|fork|spoon|knife|stainless|chrome)\b") and not has(n,r"\b(handle|wood|plastic)\b"): return "steel"
    if has(n,r"\b(porcelain|ceramic|plate|dish|saucer|bowl)\b") and not has(n,r"\b(metal|wood|glass|floor|tile)\b"): return "ceramic"
    if has(n,r"\b(wood|wooden|timber|oak|walnut)\b"): return "wood"
    if has(n,r"\b(tile|tiles|tiling|carrelage)\b"): return "tile"
    if has(n,r"\b(fabric|cloth|textile|placemat|napkin|linen)\b"): return "fabric"
    # Object names can identify unambiguously assigned glass, but never override
    # a known opaque material or a shared material with non-glass uses.
    if owners and not has(n,OPAQUE) and all(has(tokens(o),GLASS) and not has(tokens(o),OPAQUE) for o in owners):
        return "glass"
    return None

PROPS={
 "glass": dict(baseColor=[.96,.98,1.],transmission=.98,roughness=.035,metallic=0.,ior=1.52,surfaceModel="standard"),
 "steel": dict(transmission=0.,roughness=.18,metallic=1.,ior=1.5),
 "ceramic": dict(transmission=0.,roughness=.20,metallic=0.,ior=1.5),
 "wood": dict(transmission=0.,roughness=.32,metallic=0.,ior=1.5),
 "tile": dict(transmission=0.,roughness=.37,metallic=0.,ior=1.5),
 "fabric": dict(transmission=0.,roughness=.85,metallic=0.,ior=1.45)}
def finite3(v): return isinstance(v,list) and len(v)==3 and all(isinstance(x,(int,float)) and math.isfinite(x) for x in v)
def safe_path(root,rel):
    p=(root/rel).resolve()
    assert p.is_relative_to(root.resolve()) and p.is_file(),str(rel)
    return p
def digest(p):
    h=hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda:f.read(1<<20),b""): h.update(b)
    return h.hexdigest()
def clamp(v,a,b):return max(a,min(b,v))
def mesh_bounds(p):
    v=load(p)["meshes"][0]["vertices"]
    assert v and all(finite3(q) for q in v)
    return [min(q[i] for q in v) for i in range(3)],[max(q[i] for q in v) for i in range(3)]
def make_lights(variant,root,sec,instances,source,bounds):
    lo,hi=bounds
    assert finite3(lo) and finite3(hi) and all(a<b for a,b in zip(lo,hi))
    span=max(hi[0]-lo[0],hi[2]-lo[2])
    lights=[]; audit=[]
    def add(pos,radius,intensity,color,reason):
        assert finite3(pos) and finite3(color) and radius>0 and intensity>0
        if any(math.dist(pos,l["position"])<.65 for l in lights): return
        lights.append(dict(position=pos,radius=radius,intensity=intensity,color=color,
                           group="exterior" if variant=="bistroexterior" else "interior"))
        audit.append(reason)
    for l in source:
        p=l.get("position")
        if l.get("type") not in ("POINT","SPOT","AREA") or not finite3(p): continue
        if any(p[i]<lo[i]-3 or p[i]>hi[i]+3 for i in range(3)):continue
        color=l.get("color",[1.,.92,.8])
        if not finite3(color):color=[1.,.92,.8]
        add(p,clamp(span*.4,5.,12.),2.1,[round(255*clamp(x,0,1)) for x in color],
            "Source fixture position: "+str(l.get("sourceName"))+"; point approximation")
    if variant=="bistrointerior":
        # Derive supplemental points from actual furniture, rather than a hardcoded scene grid.
        # Original vertices already use WARP world coordinates, instances are identity.
        geom={pathlib.Path(p).stem:p for p in sec["geometry"]}
        groups={}
        for obj in instances:
            name=obj.get("parent","")
            n=tokens(name)
            if not has(n,r"\b(table|diningtable|dining table|chair|seat)\b") or has(n,r"\b(cloth|cloths|mat|placemat|lamp|leg|legs)\b"):continue
            if obj.get("position")!=[0,0,0] or obj.get("size")!=[1,1,1] or obj.get("rotationY",0)!=0:continue
            path=geom.get(obj["geometry"])
            if not path:continue
            a,b=mesh_bounds(safe_path(root,path))
            if name in groups:
                c,d=groups[name];a=[min(x,y) for x,y in zip(a,c)];b=[max(x,y) for x,y in zip(b,d)]
            groups[name]=(a,b)
        candidates=[]
        for name,(a,b) in sorted(groups.items()):
            h=b[1]-a[1]
            if not .25<h<2.5:continue
            y=min(hi[1]-.25,b[1]+1.25)
            if y<b[1]+.3:continue
            candidates.append(([(a[0]+b[0])/2,y,(a[2]+b[2])/2],name))
        # Prefer farthest uncovered fixture locations; keep total within native 64-light cap.
        while candidates and len(lights)<16:
            def distance(c):return min((math.hypot(c[0][0]-l["position"][0],c[0][2]-l["position"][2]) for l in lights),default=100.)
            p,name=max(candidates,key=distance)
            d=distance((p,name))
            candidates.remove((p,name))
            if d<2.5 and len(lights)>=6:break
            if d<.85:continue
            add(p,5.5,2.4,[255,237,215],"Supplemental furniture-area light: "+name)
        # At minimum, add a neutral fill near the observed table camera region
        # only if within the scene bounds; otherwise derive an interior fill from bounds.
        p=[6.6,2.75,1.6]
        if len(lights)<16 and all(lo[i]+.1<p[i]<hi[i]-.1 for i in range(3)):
            add(p,5.0,2.0,[255,245,230],"Supplemental fill near observed table camera")
        if len(lights)<4:
            for fx,fz in ((.25,.25),(.75,.25),(.25,.75),(.75,.75),(.5,.5)):
                p=[lo[0]+(hi[0]-lo[0])*fx,min(hi[1]-.2,lo[1]+2.7),lo[2]+(hi[2]-lo[2])*fz]
                add(p,clamp(span*.45,5.,10.),2.0,[255,239,220],"Fallback bounds-based interior fill")
        assert len(lights)>=4,"Interior must contain native lighting"
    else:
        # Keep exterior lighting restrained; day sun remains handled by WARP.
        if not lights:
            add([(lo[0]+hi[0])/2,min(hi[1],lo[1]+4.),(lo[2]+hi[2])/2],8.,1.4,[255,232,205],"Fallback exterior fill")
    assert 0<len(lights)<=64
    return lights,audit

def main():
    p=argparse.ArgumentParser();p.add_argument("baseline",type=pathlib.Path);p.add_argument("overlay",type=pathlib.Path);p.add_argument("out",type=pathlib.Path);args=p.parse_args()
    args.out.mkdir(parents=True,exist_ok=True)
    summary=[]
    for variant,expected,count in (("bistrointerior",1043077,71),("bistroexterior",2829226,132)):
        root=args.out/("Bistro-003-R3-"+variant)
        prefix=variant+"/warp-candidate/"
        with zipfile.ZipFile(args.baseline) as z:
            for info in z.infolist():
                if not info.filename.startswith(prefix) or info.is_dir():continue
                rel=pathlib.PurePosixPath(info.filename[len(prefix):])
                assert rel.parts and not rel.is_absolute() and ".." not in rel.parts and not ((info.external_attr>>16)&0o170000)==0o120000
                dst=root/pathlib.Path(*rel.parts);dst.parent.mkdir(parents=True,exist_ok=True)
                with z.open(info) as s,dst.open("wb") as d:shutil.copyfileobj(s,d,1<<20)
            report=json.loads(z.read(variant+"/conversion-report.json"))
            (root/"LICENSE-original.txt").write_bytes(z.read("LICENSE-original.txt"))
        assert report["triangles"]==expected and report["materials"]==count
        scene=load(root/"scene.json");assert scene["format"]=="m3d-scene-v16"
        sec=scene["sectors"][0];before={f:digest(safe_path(root,f)) for k in ("geometry","instances") for f in sec[k]}
        instances=[o for p in sec["instances"] for o in load(safe_path(root,p))["instances"]]
        owners=collections.defaultdict(set)
        for obj in instances:owners[obj["material"]].add(obj.get("parent",""))
        matp=safe_path(root,sec["materials"][0]);pbrp=safe_path(root,sec["pbr"][0])
        mats=load(matp);pbr=load(pbrp);sets={s["id"]:s for s in pbr["sets"]}
        assert len(mats["materials"])==count and len(sets)==count
        edits=[];glass=[]; reviews=[]
        author_list=load(args.overlay/variant/"warp-candidate/authoring/materials.json")["materials"]
        author_by_id={a["id"]:a for a in author_list}
        for m in mats["materials"]:
            s=sets[m["textureSet"]]
            review=apply_exact(variant,m,s,owners[m["id"]],author_by_id.get(m["id"],{}))
            reviews.append(review)
            if review["changed"]:edits.append(review)
            if review["category"] in GLASS:glass.append(m["id"])
        assert len(reviews)==count and len({r["id"] for r in reviews})==count
        assert len(edits)==count and all(r["category"]!="source_retained" for r in reviews)
        categories=dict(sorted(collections.Counter(r["category"] for r in reviews).items()))
        for r in reviews:
            print("BISTRO003_REVIEW",variant,r["id"],repr(r["sourceName"]),r["category"],r["reason"],"changed="+str(r["changed"]),flush=True)
        # Never publish an interior with the requested glass correction silently absent.
        if variant=="bistrointerior":assert glass,"No confidently identified interior glass material; review source names: "+str([(m["sourceName"],sorted(owners[m["id"]])[:3]) for m in mats["materials"]])
        save(matp,mats);save(pbrp,pbr)
        source=load(args.overlay/variant/"warp-candidate/authoring/lights.json")["lights"]
        lights,light_audit=make_lights(variant,root,sec,instances,source,report["bounds"])
        save(safe_path(root,sec["lighting"][0]),{"format":"m3d-lighting-v1","hour":14.75,"lights":lights})
        scene["name"]="Bistro 003 R3 "+variant;scene["revision"]="Bistro-003-R3";scene["version"]=3
        # Preserve numeric format version: WARP parser expects format v16, baseline version 1.
        scene["version"]=1
        save(root/"scene.json",scene)
        assert before=={f:digest(safe_path(root,f)) for k in ("geometry","instances") for f in sec[k]}
        ids={m["id"] for m in mats["materials"]};assert len(ids)==count
        for o in instances:assert o["material"] in ids
        for m in mats["materials"]:
            assert m["textureSet"] in sets and finite3(m["baseColor"])
            assert all(0<=m[k]<=1 for k in ("roughness","metallic","transmission"))
            assert math.isfinite(m["ior"]) and m["ior"]>0
        for s in sets.values():
            if s.get("imageFile"):safe_path(root,s["imageFile"])
            assert s["resolution"] in (64,128,256,512,1024,2048)
        # Explicit geometry count and resource path integrity.
        total=0
        for f in sec["geometry"]:
            for mesh in load(safe_path(root,f))["meshes"]:total+=len(mesh["faces"])
        assert total==expected,(total,expected)
        for k,files in sec.items():
            if k!="id":
                for f in files:safe_path(root,f)
        audit={"variant":variant,"triangles":total,"materials":count,"glassMaterialIds":glass,
               "materialEdits":edits,"materialReview":reviews,"reviewedCount":len(reviews),"categories":categories,"nativeLightCount":len(lights),"lightPlacement":light_audit,
               "geometryAndInstancesUnchanged":True,"validation":"structural; native GPU rendering not executed",
               "limitations":"Point lights approximate imported fixtures, scalar PBR and procedural glass; source normal/roughness maps not bound by current loader."}
        save(root/"BISTRO-003-report.json",audit)
        save(args.out/("Bistro-003-R3-"+variant+"-report.json"),audit)
        (root/"README.txt").write_text("Bistro 003 standalone WARP scene. Select scene.json in CSE WARP. Geometry and instances unchanged. See BISTRO-003-report.json. No engine modification. Original attribution in LICENSE-original.txt.\n",encoding="utf-8")
        archive=args.out/(root.name+".zip")
        with zipfile.ZipFile(archive,"w",zipfile.ZIP_DEFLATED,compresslevel=3,allowZip64=True) as z:
            for f in sorted(root.rglob("*")):
                if f.is_file():z.write(f,f.relative_to(root))
        with zipfile.ZipFile(archive) as z:assert z.testzip() is None and "scene.json" in z.namelist()
        assert archive.stat().st_size<2*1024**3
        summary.append({"variant":variant,"triangles":total,"glass":glass,"lights":len(lights),"edits":len(edits),"reviewed":len(reviews),"categories":categories,"archive":archive.name,"sha256":digest(archive)})
        print("BISTRO003",summary[-1],flush=True)
        shutil.rmtree(root)
    save(args.out/"Bistro-003-R3-summary.json",summary)
if __name__=="__main__":
    selftest()
    main()
