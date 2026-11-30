"""Bistro 002: material/light overlay on immutable 001; never rewrite geometry.
Run in Blender, no external .pyscene execution.
"""
import bpy, ast, json, pathlib, sys, math, hashlib, shutil, zipfile, collections
from mathutils import Vector
baseline, source, out = map(pathlib.Path, sys.argv[sys.argv.index("--")+1:])
out.mkdir(parents=True,exist_ok=True)
def read(p): return json.loads(p.read_text(encoding="utf-8"))
def write(p,v):
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(v,indent=2,ensure_ascii=False,allow_nan=False),encoding="utf-8")
def finite(v,default=0.):
    v=float(v)
    return v if math.isfinite(v) else default
def bounded(v,lo=0.,hi=1.,default=0.):
    return max(lo,min(hi,finite(v,default)))
def xyz(v): return [finite(v.x),finite(v.z),finite(-v.y)]
def digest(p):
    h=hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda:f.read(1<<20),b""): h.update(b)
    return h.hexdigest()
def image_nodes(socket,visited=None):
    if not socket or not socket.is_linked: return []
    visited=set() if visited is None else visited
    result=[]
    for link in socket.links:
        node=link.from_node
        if node.name in visited: continue
        visited.add(node.name)
        if node.type=="TEX_IMAGE" and node.image:
            result.append((node.image,node.extension,node.interpolation))
        else:
            for inp in node.inputs: result.extend(image_nodes(inp,visited))
    return result
files=collections.defaultdict(list)
for p in source.rglob("*"):
    if p.is_file(): files[p.name.casefold()].append(p)
def original_image(img,dest):
    # Preserve exact source bytes where unambiguous; never convert data maps to sRGB.
    raw=pathlib.Path(bpy.path.abspath(img.filepath))
    name=img.filepath.replace("\\","/").split("/")[-1]
    candidates=files.get(name.casefold(),[])
    if raw.is_file() and raw.resolve().is_relative_to(source.resolve()): p=raw
    elif len(candidates)==1: p=candidates[0]
    else: p=None
    if p:
        h=digest(p); rel="textures/authoring/"+h[:24]+p.suffix.lower()
        target=dest/rel; target.parent.mkdir(parents=True,exist_ok=True)
        if not target.exists(): shutil.copy2(p,target)
        return rel
    if img.packed_file and name:
        data=bytes(img.packed_file.data)
        if not data:return None
        h=hashlib.sha256(data).hexdigest(); rel="textures/authoring/"+h[:24]+pathlib.Path(name).suffix.lower()
        target=dest/rel; target.parent.mkdir(parents=True,exist_ok=True)
        if not target.exists():target.write_bytes(data)
        return rel
    return None
def inspect_pyscene(p):
    raw=p.read_text(encoding="utf-8-sig",errors="replace")
    entry={"file":str(p.relative_to(source)),"sha256":digest(p),"bytes":p.stat().st_size,"mode":"static_only"}
    try:
        tree=ast.parse(raw); calls=[]
        for n in ast.walk(tree):
            if isinstance(n,ast.Call):
                name=ast.unparse(n.func)
                if any(x in name.casefold() for x in ("light","env","material","camera","texture")):
                    calls.append({"line":n.lineno,"call":name,"source":ast.get_source_segment(raw,n)[:1800] if ast.get_source_segment(raw,n) else ""})
        entry["calls"]=calls
    except SyntaxError as e:
        entry["parse_error"]=str(e)
        try:
            parsed=json.loads(raw);entry["json_root_keys"]=list(parsed) if isinstance(parsed,dict) else type(parsed).__name__
        except ValueError:pass
    return entry
pyscenes=[inspect_pyscene(p) for p in sorted(source.rglob("*")) if p.suffix.casefold()==".pyscene"]
write(out/"pyscene-static-inventory.json",pyscenes)
reports=[]
for variant,expected in (("bistrointerior",1043077),("bistroexterior",2829226)):
    root=baseline/variant; native=root/"warp-candidate"; dest=out/variant/"warp-candidate"
    report=read(root/"conversion-report.json")
    if report["triangles"]!=expected:raise RuntimeError("Wrong baseline "+variant)
    scene=read(native/"scene.json"); sec=scene["sectors"][0]
    mats=read(native/sec["materials"][0]); pbr=read(native/sec["pbr"][0]); sets={s["id"]:s for s in pbr["sets"]}
    bpy.ops.wm.open_mainfile(filepath=str(root/"MASTER.blend"))
    warnings=[]; author=[]; edits=[]; maps=0; unresolved=0; light_inventory=[]; lights=[]
    for mat in mats["materials"]:
        name=mat.get("sourceName"); obj=bpy.data.materials.get(name) if name else None
        if not obj or not obj.use_nodes:continue
        bs=next((n for n in obj.node_tree.nodes if n.type=="BSDF_PRINCIPLED"),None)
        if not bs:continue
        def scalar(name,default):
            s=bs.inputs.get(name)
            return finite(s.default_value,default) if s and not s.is_linked else default
        def rgb(name,default):
            s=bs.inputs.get(name)
            return [bounded(v) for v in s.default_value[:3]] if s and not s.is_linked else default
        channels={}
        for channel,names in {"baseColor":["Base Color"],"normal":["Normal"],"roughness":["Roughness"],"metallic":["Metallic"],"alpha":["Alpha"],"emission":["Emission","Emission Color"],"transmission":["Transmission","Transmission Weight"]}.items():
            entries=[]
            for socket_name in names:
                for img,wrap,interpolation in image_nodes(bs.inputs.get(socket_name)):
                    path=original_image(img,dest)
                    if path:maps+=1
                    else:unresolved+=1;warnings.append("Unresolved authoring map: "+name+" / "+channel+" / "+img.name)
                    entry={"image":img.name,"sourcePath":img.filepath,"asset":path,"colorSpace":img.colorspace_settings.name,"wrap":wrap,"interpolation":interpolation}
                    if entry not in entries:entries.append(entry)
            if entries:channels[channel]=entries
        alpha=bounded(scalar("Alpha",1.),default=1.)
        trans=bounded(scalar("Transmission Weight",scalar("Transmission",mat.get("transmission",0.))))
        change={}
        # Explicit transmission only. Alpha blend is not automatically physical glass.
        if trans!=mat.get("transmission"):change["transmission"]=trans
        if alpha<1 or "alpha" in channels:
            warnings.append("Alpha needs explicit opacity/cutout policy: "+name)
        es=bounded(scalar("Emission Strength",1.),0.,100.,1.)
        ec=rgb("Emission Color",rgb("Emission",[0.,0.,0.]))
        if "emission" not in channels and max(ec)>0 and es>0:
            change["emission"]={"color":ec,"intensity":es}
        mat.update(change);mat["surfaceModel"]="standard"
        if change:edits.append({"id":mat["id"],"sourceName":name,"changes":change})
        author.append({"id":mat["id"],"sourceName":name,"alpha":alpha,"blendMode":obj.blend_method,"maps":channels,"explicitTransmission":trans,"emissionColor":ec,"emissionStrength":es})
    for obj in sorted(bpy.context.scene.objects,key=lambda o:o.name):
        if obj.type!="LIGHT":continue
        d=obj.data; record={"id":"light_%04d"%len(light_inventory),"sourceName":obj.name,"type":d.type,"position":xyz(obj.matrix_world.translation),"direction":xyz(obj.matrix_world.to_quaternion()@Vector((0,0,-1))),"energy":finite(d.energy),"color":[bounded(v) for v in d.color],"shadowSoftSize":finite(getattr(d,"shadow_soft_size",0.)),"customDistance":bool(getattr(d,"use_custom_distance",False)),"cutoffDistance":finite(getattr(d,"cutoff_distance",0.)),"nativeStatus":"not_bound"}
        if d.type=="SPOT":record.update(spotSize=finite(d.spot_size),spotBlend=finite(d.spot_blend))
        if d.type=="AREA":record.update(shape=d.shape,size=finite(d.size),sizeY=finite(getattr(d,"size_y",0.)))
        # No arbitrary photometric scaling: retain real authored lights for calibration.
        # WARP currently has only point lights; source watts cannot be assumed to be its intensity.
        light_inventory.append(record)
    if light_inventory: warnings.append("FBX light inventory preserved; native photometric calibration and light-type mapping required")
    else: warnings.append("No Blender light objects found; inspect .pyscene static inventory for original sources")
    write(dest/sec["materials"][0],mats)
    write(dest/sec["pbr"][0],pbr)
    write(dest/"authoring/materials.json",{"schema":1,"materials":author})
    write(dest/"authoring/lights.json",{"schema":1,"lights":light_inventory})
    scene["revision"]="Bistro-002-candidate"
    write(dest/"scene.json",scene)
    r={"variant":variant,"triangles":expected,"materialCount":len(mats["materials"]),"nativeEdits":edits,"preservedMapReferences":maps,"unresolvedMapReferences":unresolved,"fbxLights":len(light_inventory),"nativeLightsAdded":len(lights),"warnings":sorted(set(warnings)),"status":"AUTHORING_OVERLAY_NOT_RUNTIME_VALIDATED"}
    write(out/variant/"fidelity-report.json",r);reports.append(r)
    print("BISTRO002",variant,"triangles",expected,"map_refs",maps,"unresolved",unresolved,"FBX_lights",len(light_inventory),"native_edits",len(edits),flush=True)
write(out/"fidelity-report.json",reports)
