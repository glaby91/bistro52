"""Bistro 003 R3: pinned individual material registry, native WARP properties."""
import json, pathlib, math, collections
from bistro_material_policy import PROFILES, assess
REGISTRY=json.loads((pathlib.Path(__file__).with_name("bistro_003_material_registry.json")).read_text())
EXTRA={
 "painted_wood":(.48,0,0,1.5,"wood"),
 "tinted_glass":(.06,0,.92,1.52,"glass"),
 "dirty_glass":(.25,0,.82,1.52,"glass"),
 "emissive_glass":(.11,0,.78,1.52,"glass"),
 "wet_stone":(.24,0,0,1.52,"stone"),
 "ceramic_matte":(.58,0,0,1.5,"porcelain"),
 "mixed_dielectric":(.52,0,0,1.5,"smooth_plaster"),
}
COLORS={"emitter_warm":[1.,.79,.52],"emitter_orange":[1.,.34,.08],"emitter_red":[1.,.09,.05],"emitter_white":[1.,.95,.85],"emitter_pink":[1.,.16,.5],"emitter_blue":[.1,.35,1.],"emitter_green":[.12,1.,.25]}
ALL={**PROFILES,**EXTRA,**{k:(.2,0,0,1.5,"smooth_plaster") for k in COLORS}}
GLASS={"glass","frosted_glass","tinted_glass","dirty_glass","emissive_glass"}
def apply_exact(variant,m,s,owners,author):
    rec=REGISTRY[variant][m["id"]]
    assert rec["sourceName"]==m.get("sourceName"),("source material identity changed",variant,m["id"],m.get("sourceName"),rec)
    cat=rec["category"]
    rough,metal,trans,ior,pattern=ALL[cat]
    before=dict(m);oldtex=dict(s)
    m.update(roughness=rough,metallic=metal,transmission=trans,ior=ior,surfaceModel="standard")
    s.update(pattern=pattern,recipe=pattern)
    # Clear glass should use a neutral base and flat generated normal. Keep the
    # original image on disk; retain actual tinted/dirt images on those variants.
    if cat in ("glass","frosted_glass"):
        m["baseColor"]=[.96,.98,1.] if cat=="glass" else [.88,.91,.93]
        s.pop("imageFile",None)
        s["resolution"]=256
    if cat in ("tinted_glass","dirty_glass","emissive_glass") and not s.get("imageFile"):
        if cat=="dirty_glass":m["baseColor"]=[.85,.88,.86]
        elif cat=="emissive_glass":m["baseColor"]=[1.,.91,.73]
        # Otherwise preserve original source tint.
    # Retain exact original base-color bitmap for all non-clear-glass materials.
    if oldtex.get("imageFile") and cat not in ("glass","frosted_glass"):
        assert s.get("imageFile")==oldtex["imageFile"]
    # Preserve authored scalar emission when available; explicit emitters get
    # bounded estimated emissive color/intensity when the source uses a map
    # that cannot be sampled by current WARP.
    if cat.startswith("emitter") or cat=="emissive_glass":
        ec=(author or {}).get("emissionColor")
        es=(author or {}).get("emissionStrength")
        valid=isinstance(ec,list) and len(ec)==3 and all(isinstance(v,(int,float)) and math.isfinite(v) and 0<=v<=1 for v in ec) and max(ec)>0 and isinstance(es,(int,float)) and math.isfinite(es) and 0<es<=100
        if valid and not (author or {}).get("maps",{}).get("emission"):
            m["emission"]={"color":ec,"intensity":es}
            emode="source scalar"
        else:
            c=COLORS.get(cat,[1.,.84,.64])
            m["emission"]={"color":c,"intensity":1.5 if cat!="emissive_glass" else .85}
            emode="estimated native emissive scalar (source maps unsupported)"
    else:emode="unchanged"
    if cat=="water":m["surfaceModel"]="water"
    _,_,maps,mc=assess(before,owners,author,oldtex)
    return {"id":m["id"],"sourceName":m.get("sourceName"),"category":cat,
        "reason":rec["origin"],"confidence":"estimated scalar PBR; source textures retained where compatible",
        "mapNames":maps,"mapFamilies":mc,"objects":sorted(owners),"emissionMode":emode,
        "before":before,"after":dict(m),"textureBefore":oldtex,"textureAfter":dict(s),
        "changed":before!=m or oldtex!=s}
def selftest():
    assert set(REGISTRY)=={"bistrointerior","bistroexterior"}
    assert len(REGISTRY["bistrointerior"])==71 and len(REGISTRY["bistroexterior"])==132
    for v,rows in REGISTRY.items():
        for mid,rec in rows.items():
            assert rec["category"] in ALL and rec["category"]!="source_retained"
            m={"id":mid,"sourceName":rec["sourceName"],"baseColor":[.5,.4,.3],"roughness":.5,"metallic":0.,"transmission":0.,"ior":1.5}
            s={"imageFile":"original.png","pattern":"plaster","resolution":512}
            report=apply_exact(v,m,s,[],{})
            assert report["changed"] and all(0<=m[k]<=1 for k in ("roughness","metallic","transmission")) and m["ior"]>0
            if rec["category"] in GLASS:assert m["metallic"]==0 and m["transmission"]>=.78
            if rec["category"] not in ("glass","frosted_glass"):assert s.get("imageFile")=="original.png"
            if rec["category"].startswith("emitter") or rec["category"]=="emissive_glass":assert m["emission"]["intensity"]>0
    print("BISTRO003-R3 203 exact identity/profile fixture checks passed")
if __name__=="__main__":selftest()
