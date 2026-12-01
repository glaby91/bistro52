"""Scene-wide material review. Only native WARP v16 fields and supported patterns."""
import collections, pathlib, re

def norm(s):
    s=re.sub(r"([a-z0-9])([A-Z])",r"\1 \2",str(s or ""))
    s=re.sub(r"([A-Za-z])([0-9])",r"\1 \2",s)
    s=re.sub(r"([0-9])([A-Za-z])",r"\1 \2",s)
    return re.sub(r"[^a-z0-9]+"," ",s.lower()).strip()
def match(s,p):return bool(re.search(r"\b(?:"+p+r")\b",s))
# (roughness, metallic, transmission, IOR, supported procedural pattern)
PROFILES={
 "glass":(.035,0,.98,1.52,"glass"),
 "frosted_glass":(.35,0,.80,1.52,"glass"),
 "mirror":(.025,1,0,1.5,"metal"),
 "polished_metal":(.16,1,0,1.5,"metal"),
 "brass_copper":(.28,1,0,1.5,"metal"),
 "metal":(.43,1,0,1.5,"metal"),
 "painted_metal":(.45,0,0,1.5,"smooth_plaster"),
 "varnished_wood":(.30,0,0,1.5,"wood"),
 "raw_wood":(.65,0,0,1.5,"wood"),
 "ceramic":(.20,0,0,1.5,"porcelain"),
 "glazed_tile":(.35,0,0,1.5,"porcelain"),
 "stone":(.67,0,0,1.52,"stone"),
 "brick":(.84,0,0,1.5,"brick"),
 "concrete":(.82,0,0,1.5,"concrete"),
 "plaster":(.84,0,0,1.5,"smooth_plaster"),
 "paint":(.52,0,0,1.5,"smooth_plaster"),
 "fabric":(.86,0,0,1.45,"fabric"),
 "leather":(.58,0,0,1.46,"fabric"),
 "rubber":(.83,0,0,1.5,"smooth_plaster"),
 "plastic":(.43,0,0,1.47,"smooth_plaster"),
 "paper":(.85,0,0,1.45,"smooth_plaster"),
 "foliage":(.83,0,0,1.45,"foliage"),
 "soil":(.94,0,0,1.5,"stone"),
 "asphalt":(.91,0,0,1.5,"roof"),
 "roof":(.83,0,0,1.5,"roof"),
 "water":(.07,0,.94,1.333,"water"),
 "food":(.72,0,0,1.45,"smooth_plaster"),
 "emitter":(.24,0,0,1.5,"smooth_plaster"),
}
def identify(s,owner=False):
    s=norm(s)
    if not s:return None
    # Prefer the material component to the containing object.
    if match(s,"label|sticker|poster|paper|cardboard|menu|newspaper|book|sign decal|decal"):return "paper"
    if match(s,"cork"):return "raw_wood"
    if match(s,"rubber|tire|tyre|gasket"):return "rubber"
    if match(s,"plastic|acrylic|vinyl|pvc|resin"):return "plastic"
    if match(s,"fabric|cloth|textile|linen|napkin|placemat|place mat|tablecloth|table cloth|curtain|carpet|rug|canvas|upholstery|velvet"):return "fabric"
    if match(s,"leather|suede"):return "leather"
    if match(s,"painted metal|metal painted|painted steel|steel painted|painted iron|iron painted|powder coat"):return "painted_metal"
    if match(s,"wood|wooden|timber|oak|walnut|plywood|parquet|mahogany|pine|teak"):
        return "raw_wood" if match(s,"raw|unfinished|bark|weathered|rough") else "varnished_wood"
    if match(s,"ceramic|porcelain|china|earthenware|pottery|terracotta|terracota"):return "ceramic"
    if match(s,"tile|tiles|tiling|carrelage|mosaic"):return "glazed_tile" if not match(s,"roof|slate|stone|concrete") else ("roof" if match(s,"roof") else "stone")
    if match(s,"mirror") and not match(s,"frame"):return "mirror"
    if match(s,"brass|copper|bronze"):return "brass_copper"
    if match(s,"stainless|chrome|silverware|cutlery|polished metal|polished steel"):return "polished_metal"
    if match(s,"metal|steel|iron|aluminium|aluminum|zinc|tin"):return "metal"
    if match(s,"glass|glassware|wineglass|wine glass|goblet|tumbler|champagne flute|bottleglass|windowglass|window glass|drinking glass") and not match(s,"frame|handle|liquid|dirt|stained|broken|wood|metal|cap"):
        return "frosted_glass" if match(s,"frosted|etched|opaque glass") else "glass"
    if match(s,"water|pool water|fountain water") and not match(s,"bottle|glass|label|pipe"):return "water"
    if match(s,"brick|bricks|brickwork"):return "brick"
    if match(s,"concrete|cement|mortar|stucco"):return "concrete"
    if match(s,"stone|marble|granite|slate|limestone|cobblestone|cobble|paving|pavement|rock"):return "stone"
    if match(s,"asphalt|tarmac|roadway"):return "asphalt"
    if match(s,"roof|shingles|roofing"):return "roof"
    if match(s,"plaster|drywall|gypsum|render|wallpaper|ceiling"):return "plaster"
    if match(s,"paint|painted|lacquer"):return "paint"
    if match(s,"foliage|leaf|leaves|grass|hedge|plant|ivy|bush|fern"):return "foliage"
    if match(s,"soil|earth|dirt|ground|sand|gravel"):return "soil"
    if match(s,"bread|food|fruit|apple|lemon|orange|cheese|meat|pastry"):return "food"
    if match(s,"emissive|lightbulb|light bulb|bulb filament|lamp filament|neon tube|light tube"):return "emitter"
    # Object-only inference for low-ambiguity articles.
    if match(s,"fork|spoon|knife") and not match(s,"handle|wood|plastic"):return "polished_metal"
    if match(s,"plate|dish|saucer|bowl|cup|mug") and not match(s,"glass|metal|wood|plastic|trophy"):return "ceramic"
    if not owner and match(s,"wall"):return "plaster"
    return None

def assess(m,owners,author,texture):
    name=m.get("sourceName")
    direct=identify(name)
    mapnames=[]
    for channel,entries in (author or {}).get("maps",{}).items():
        if channel not in ("baseColor","normal","roughness","metallic","transmission","emission"):continue
        for e in entries:
            for k in ("image","sourcePath"):
                if e.get(k):
                    basename=pathlib.PurePosixPath(e[k].replace("\\","/")).stem
                    if basename not in mapnames:mapnames.append(basename)
    mc={c for s in mapnames if (c:=identify(s))}
    oc=[identify(x,owner=True) for x in owners]
    unanimous=oc[0] if oc and oc[0] and all(c==oc[0] for c in oc) else None
    # Do not let a generic owner override the name or conflicting texture evidence.
    if direct:
        cat=direct;why="source material name"
    elif len(mc)==1:
        cat=next(iter(mc));why="consistent original map names"
    elif not mc and unanimous:
        cat=unanimous;why="all assigned objects indicate same material family"
    else:
        cat=None;why="ambiguous or unclassified; retain original scalar values"
    # Retain deliberate source transmission instead of forcing opacity on a
    # material inferred as nontransparent only by an ambiguous map/object name.
    if cat and cat not in ("glass","frosted_glass","water") and m.get("transmission",0)>.05 and not direct:
        cat=None;why="original transmission conflicts with inferred opaque family"
    return cat,why,mapnames,sorted(mc)

def apply(m,s,owners,author):
    old=dict(m);oldtex=dict(s)
    cat,reason,mapnames,mc=assess(m,owners,author,s)
    if cat:
        rough,metal,trans,ior,pattern=PROFILES[cat]
        m.update(roughness=rough,metallic=metal,transmission=trans,ior=ior)
        # Native generation uses the pattern for roughness and normal as well as color;
        # original albedo remains bound for every opaque family.
        s.update(pattern=pattern,recipe=pattern)
        if cat in ("glass","frosted_glass"):
            m.update(baseColor=[.96,.98,1.],surfaceModel="standard")
            # This engine cannot interpret the source alpha map as glass transmission.
            # Preserve the old texture file on disk and record the displaced binding.
            s.pop("imageFile",None)
            s["resolution"]=256
        elif cat=="water":
            m["surfaceModel"]="water"
        else:
            m["surfaceModel"]="standard"
        if cat=="emitter":
            # Use explicit original nonzero emission only, not an arbitrary luminous sign.
            ec=(author or {}).get("emissionColor")
            es=(author or {}).get("emissionStrength")
            if isinstance(ec,list) and len(ec)==3 and all(isinstance(v,(float,int)) and 0<=v<=1 for v in ec) and max(ec)>0 and isinstance(es,(float,int)) and 0<es<=100 and not (author or {}).get("maps",{}).get("emission"):
                m["emission"]={"color":ec,"intensity":es}
    elif s.get("imageFile") and s.get("pattern")=="plaster":
        # Importer used plaster for every texture. Avoid imposing fictitious bumps
        # on unknown photographic materials; retain original scalar and image.
        s.update(pattern="smooth_plaster",recipe="smooth_plaster")
        reason+="; neutral generated normal in place of universal plaster"
    return {"id":m["id"],"sourceName":m.get("sourceName"),"category":cat or "source_retained","reason":reason,
            "mapNames":mapnames,"mapFamilies":mc,"objects":sorted(owners),
            "before":old,"after":dict(m),"textureBefore":oldtex,"textureAfter":dict(s),
            "changed":old!=m or oldtex!=s}

def selftest():
    cases={"WineGlass_01":"glass","Glass_Wood_Frame":"varnished_wood","Glass_Frosted":"frosted_glass","Wood_Varnished":"varnished_wood","Metal_Painted":"painted_metal","PaintedSteel":"painted_metal","Porcelain_Plate":"ceramic","Cloth_Napkin":"fabric","Floor_Tile":"glazed_tile","Roof_Tile":"roof","ChromeFork":"polished_metal","BrickWall":"brick","Plastic_Cup":"plastic","Leaf_Alpha":"foliage","WineBottle_Label":"paper","Concrete_Wall":"concrete","UnknownSurface":None}
    # Metal_Painted has reversed token order; support both conventions below.
    for s,c in cases.items():assert identify(s)==c,(s,identify(s),c)
    a={"id":"a","sourceName":"Unknown","baseColor":[.4,.5,.6],"roughness":.4,"metallic":0.,"transmission":0.,"ior":1.5}
    tex={"id":"ta","pattern":"plaster","recipe":"plaster","resolution":512,"imageFile":"original.png"}
    for i in range(1000):
        m=dict(a);s=dict(tex)
        d=apply(m,s,["WoodTable","GlassGoblet"],{})
        assert d["category"]=="source_retained" and m==a and s["imageFile"]=="original.png"
        assert s["pattern"]=="smooth_plaster"
        m=dict(a,sourceName="WineGlass");s=dict(tex);d=apply(m,s,["Goblet"],{})
        assert d["category"]=="glass" and m["transmission"]==.98 and m["ior"]==1.52 and "imageFile" not in s
        m=dict(a,sourceName="Steel");s=dict(tex);d=apply(m,s,[],{})
        assert d["category"]=="metal" and m["metallic"]==1 and s["imageFile"]=="original.png"
    print("BISTRO003 material policy: 17 classification checks and 3000 application checks passed",flush=True)
if __name__=="__main__":selftest()
