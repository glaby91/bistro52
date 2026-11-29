"""Bistro 5.2 FBX -> Blender MASTER + experimental WARP scene-v16 package.
Run within Blender background. This is an importer, NOT Z Scene Compiler.
"""
import bpy, sys, json, math, pathlib, collections, shutil, hashlib
from mathutils import Vector

src, out = map(pathlib.Path, sys.argv[sys.argv.index("--")+1:])
src, out = src.resolve(), out.resolve()
out.mkdir(parents=True, exist_ok=True)
def dump(p, data):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, separators=(",", ":"), allow_nan=False), encoding="utf-8")
def xyz(v):
    return [float(v.x), float(v.z), float(-v.y)]
def unit(v):
    return min(1., max(0., float(v)))
def safe_name(s):
    return "".join(c if c.isalnum() or c in "-_" else "_" for c in s)[:90]
files = collections.defaultdict(list)
for p in sorted(src.rglob("*")):
    if p.is_file():
        files[p.name.casefold()].append(p)
fbxs = {p.stem.casefold():p for p in src.rglob("*.fbx") if p.stem.casefold() in ("bistrointerior","bistroexterior")}
if set(fbxs) != {"bistrointerior","bistroexterior"}:
    raise RuntimeError("Expected BistroInterior and BistroExterior FBX; found "+str(list(fbxs)))
reports=[]
for variant, fbx in sorted(fbxs.items()):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.fbx(filepath=str(fbx), use_image_search=True)
    root=out/variant
    native=root/"warp-candidate"
    native.mkdir(parents=True,exist_ok=True)
    warnings=[]
    for img in bpy.data.images:
        if img.source != "FILE" or img.packed_file:
            continue
        old=pathlib.Path(bpy.path.abspath(img.filepath))
        if not old.is_file():
            candidates=files.get(img.filepath.replace("\\","/").split("/")[-1].casefold(),[])
            if len(candidates)==1:
                img.filepath=str(candidates[0])
                try: img.reload()
                except Exception as e: warnings.append("Image reload: "+img.name+": "+str(e))
            else:
                warnings.append("Unresolved or ambiguous image: "+img.name+" "+img.filepath)
    # Preserve authored scene as imported, including original material node graphs.
    try: bpy.ops.file.pack_all()
    except Exception as e: warnings.append("Pack images: "+str(e))
    bpy.ops.wm.save_as_mainfile(filepath=str(root/"MASTER.blend"))
    print("BISTRO_MASTER_SAVED",variant,flush=True)
    for f in src.rglob("*.pyscene"):
        dest=root/"source-pyscene"/f.relative_to(src)
        dest.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(f,dest)
    matlist=[]; sets=[]; matmap={}; texturemap={}
    def texture(img):
        if img.name in texturemap: return texturemap[img.name]
        if not img.has_data or min(img.size)<=0:
            warnings.append("Undecodable albedo: "+img.name)
            return None
        path="textures/"+hashlib.sha256(img.name.encode()).hexdigest()[:20]+".png"
        dest=native/path
        dest.parent.mkdir(parents=True,exist_ok=True)
        oldpath,oldformat=img.filepath_raw,img.file_format
        try:
            img.filepath_raw=str(dest)
            img.file_format="PNG"
            img.save()
            if not dest.is_file() or dest.stat().st_size==0:
                raise RuntimeError("empty PNG")
            texturemap[img.name]=path
            return path
        except Exception as e:
            warnings.append("Albedo conversion failed: "+img.name+": "+str(e))
            return None
        finally:
            img.filepath_raw=oldpath
            # Blender exposes DDS as an empty/unsupported output format enum.
            # The MASTER was saved before exporting; never assign an invalid
            # output enum back to an imported DDS image.
            if oldformat and oldformat != "PNG":
                try:
                    img.file_format=oldformat
                except (TypeError, ValueError):
                    warnings.append("Original output format cannot be restored: "+img.name+" / "+str(oldformat))
    def material(mat):
        key=mat.name if mat else None
        if key in matmap: return matmap[key]
        mid="mat_%04d"%len(matlist)
        matmap[key]=mid
        base=[.7,.7,.7]; rough=.5; metallic=0.; transmission=0.; ior=1.5
        pbr={"id":"tex_"+mid,"material":mid,"pattern":"plaster","recipe":"plaster","resolution":256}
        info={"id":mid,"sourceName":key}
        if mat:
            base=list(mat.diffuse_color[:3])
            if mat.use_nodes:
                nodes=mat.node_tree.nodes
                bs=next((n for n in nodes if n.type=="BSDF_PRINCIPLED"),None)
                if bs:
                    def val(name, default):
                        s=bs.inputs.get(name)
                        return s.default_value if s else default
                    base=list(val("Base Color",(*base,1))[:3])
                    rough=unit(val("Roughness",.5)); metallic=unit(val("Metallic",0))
                    transmission=unit(val("Transmission Weight",val("Transmission",0)))
                    ior=float(val("IOR",1.5))
                    socket=bs.inputs.get("Base Color")
                    if socket and socket.is_linked:
                        node=socket.links[0].from_node
                        if node.type=="TEX_IMAGE" and node.image:
                            rel=texture(node.image)
                            if rel:
                                pbr["imageFile"]=rel
                                pbr["resolution"]=min(2048,max(64,2**int(math.floor(math.log2(max(node.image.size))))))
                        else: warnings.append("Unsupported albedo graph: "+mat.name)
                    for name in ("Normal","Roughness","Metallic","Alpha","Emission","Emission Color","Transmission","Transmission Weight"):
                        s=bs.inputs.get(name)
                        if s and s.is_linked:
                            warnings.append("Native map not bound: "+mat.name+" / "+name)
                else: warnings.append("No Principled shader: "+mat.name)
        if not math.isfinite(ior) or ior<=0:
            warnings.append("Invalid source IOR replaced in native candidate: "+str(key))
            ior=1.5
        info.update(baseColor=[unit(v) for v in base],roughness=rough,metallic=metallic,transmission=transmission,ior=ior,textureSet=pbr["id"])
        matlist.append(info); sets.append(pbr)
        return mid
    geometry=[]; instances=[]; cameras=[]; lights=[]; stats=[]; box_min=[math.inf]*3; box_max=[-math.inf]*3
    deps=bpy.context.evaluated_depsgraph_get()
    total=0
    for obj in sorted(bpy.context.scene.objects,key=lambda o:o.name):
        if obj.type=="CAMERA":
            pos=obj.matrix_world.translation
            target=pos+obj.matrix_world.to_quaternion()@Vector((0,0,-1))
            cameras.append({"id":"cam_%04d"%len(cameras),"name":obj.name,"position":xyz(pos),"target":xyz(target),"fovDegrees":math.degrees(obj.data.angle)})
        if obj.type!="MESH": continue
        evaluated=obj.evaluated_get(deps)
        mesh=evaluated.to_mesh()
        try:
            mesh.calc_loop_triangles()
            if not mesh.loop_triangles: continue
            if hasattr(mesh,"calc_normals_split"): mesh.calc_normals_split()
            uv=mesh.uv_layers.active
            if uv is None: warnings.append("Missing UV: "+obj.name)
            matrix=evaluated.matrix_world
            mirrored=matrix.to_3x3().determinant()<0
            normal_matrix=matrix.to_3x3().inverted_safe().transposed()
            points=[xyz(matrix@v.co) for v in mesh.vertices]
            for pt in points:
                if not all(math.isfinite(x) for x in pt): raise RuntimeError("Nonfinite vertex "+obj.name)
                for a in range(3):
                    box_min[a]=min(box_min[a],pt[a]);box_max[a]=max(box_max[a],pt[a])
            grouped=collections.defaultdict(list)
            for tri in mesh.loop_triangles: grouped[tri.material_index].append(tri.index)
            object_count=0
            bad_uv=0; bad_normal=0; degenerate_normal=0
            for slot, ids in sorted(grouped.items()):
                mat=evaluated.material_slots[slot].material if slot<len(evaluated.material_slots) else None
                mid=material(mat)
                for start in range(0,len(ids),50000):
                    vertices=[]; tex=[]; normals=[]; faces=[]; index={}
                    for ti in ids[start:start+50000]:
                        tri=mesh.loop_triangles[ti]
                        face=[]
                        loop_ids=list(reversed(tri.loops)) if mirrored else list(tri.loops)
                        face_normal=None
                        for li in loop_ids:
                            loop=mesh.loops[li]
                            uvv=tuple(float(v) for v in uv.data[li].uv) if uv else (0.,0.)
                            if not all(math.isfinite(v) for v in uvv):
                                bad_uv+=1
                                uvv=tuple(v if math.isfinite(v) else 0. for v in uvv)
                            n=xyz((normal_matrix@loop.normal).normalized())
                            if not all(math.isfinite(v) for v in n) or sum(v*v for v in n)<1.e-20:
                                bad_normal+=1
                                if face_normal is None:
                                    a,b,c=(Vector(points[mesh.loops[k].vertex_index]) for k in loop_ids)
                                    q=(b-a).cross(c-a)
                                    if all(math.isfinite(v) for v in q) and q.length_squared>1.e-20:
                                        face_normal=list(q.normalized())
                                    else:
                                        degenerate_normal+=1
                                        face_normal=[0.,1.,0.]
                                n=face_normal
                            key=(loop.vertex_index,uvv,tuple(n))
                            if key not in index:
                                index[key]=len(vertices);vertices.append(points[loop.vertex_index]);tex.append(uvv);normals.append(n)
                            face.append(index[key])
                        faces.append(face)
                    assert len(vertices)<=150000 and len(faces)<=50000
                    gid="mesh_%06d"%len(geometry)
                    rel="geometry/"+gid+".json"
                    dump(native/rel,{"format":"m3d-geometry-v1","units":"m","meshes":[{"id":gid,"type":"triangle_mesh","vertices":vertices,"faces":faces,"uv":tex,"normals":normals}]})
                    geometry.append(rel)
                    instances.append({"id":"obj_"+gid,"parent":obj.name,"geometry":gid,"material":mid,"position":[0,0,0],"size":[1,1,1],"rotationY":0})
                    object_count+=len(faces)
            if object_count!=len(mesh.loop_triangles): raise RuntimeError("Triangle count mismatch "+obj.name)
            if bad_uv or bad_normal:
                warnings.append("Repaired invalid native vertex attributes: "+obj.name+" UV corners="+str(bad_uv)+" normal corners="+str(bad_normal)+" degenerate triangles="+str(degenerate_normal))
            total+=object_count;stats.append({"object":obj.name,"triangles":object_count,"invalid_uv_corners_repaired":bad_uv,"invalid_normal_corners_repaired":bad_normal,"degenerate_normal_triangles":degenerate_normal})
        finally:
            evaluated.to_mesh_clear()
    if not total: raise RuntimeError("No triangles")
    if not cameras:
        center=[(a+b)/2 for a,b in zip(box_min,box_max)]
        span=max(b-a for a,b in zip(box_min,box_max))
        cameras=[{"id":"overview_generated","name":"Generated overview (not authored)","position":[center[0]+span,center[1]+span*.5,center[2]+span],"target":center,"fovDegrees":55}]
        warnings.append("No FBX cameras; generated overview only")
    warnings.append("Native candidate: FBX lights and external .pyscene lighting not translated; smooth normal consumption and full PBR maps not validated.")
    dump(native/"instances/objects.json",{"format":"m3d-instances-v1","instances":instances})
    dump(native/"materials/surfaces.json",{"format":"m3d-materials-v1","materials":matlist})
    dump(native/"pbr/surfaces.json",{"format":"m3d-pbr-v1","sets":sets})
    dump(native/"cameras/views.json",{"format":"m3d-cameras-v1","cameras":cameras})
    dump(native/"lighting/day.json",{"format":"m3d-lighting-v1","hour":14.75,"lights":[]})
    dump(native/"scene.json",{"format":"m3d-scene-v16","name":"Bistro 5.2 "+variant+" - experimental","version":1,"units":"m","sectors":[{"id":variant,"geometry":geometry,"instances":["instances/objects.json"],"materials":["materials/surfaces.json"],"pbr":["pbr/surfaces.json"],"cameras":["cameras/views.json"],"lighting":["lighting/day.json"],"environment":[]}]})
    report={"variant":variant,"source":str(fbx.relative_to(src)),"triangles":total,"objects":len(stats),"chunks":len(geometry),"materials":len(matlist),"bounds":[box_min,box_max],"material_limit_256_exceeded":len(matlist)>256,"warnings":sorted(set(warnings)),"objects_detail":stats,"status":"EXPERIMENTAL_NOT_RUNTIME_VALIDATED"}
    report["attribute_repairs"]={k:sum(o[k] for o in stats) for k in ("invalid_uv_corners_repaired","invalid_normal_corners_repaired","degenerate_normal_triangles")}
    dump(root/"conversion-report.json",report)
    reports.append(report)
    print("BISTRO_CONVERTED",variant,total,len(matlist),flush=True)
dump(out/"conversion-report.json",reports)
