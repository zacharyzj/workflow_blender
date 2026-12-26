"""Independent, CPU-only GLB inspection for Blender 5.3. Run via blender -b -P compare_glb.py -- file.glb [...]"""
import argparse, csv, hashlib, json, math, os, re, struct, sys, time
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector

HERE = Path(__file__).resolve().parent
STUDIO_VERSION = "1.0"
ANGLES = {"front": 0.0, "quarter": 38.0, "back": 180.0}
AXES = {"front": (0, -1, 0), "quarter": (-math.sin(math.radians(38)), -math.cos(math.radians(38)), 0),
        "back": (0, 1, 0), "left": (-1, 0, 0), "right": (1, 0, 0), "top": (0, 0, 1), "bottom": (0, 0, -1)}

def arguments():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("files", nargs="+", type=Path)
    for col in ("name", "yaw", "roll", "pitch"):
        p.add_argument("--"+col, action="append", type=(str if col=="name" else float),
                       help="Repeat once per model, in input order. Angles are Blender world axis degrees.")
    p.add_argument("--out", type=Path, default=HERE/"results")
    p.add_argument("--resolution", type=int)
    p.add_argument("--samples", type=int)
    p.add_argument("--preview", action="store_true", help="Small orientation probes, saved separately in each preview folder.")
    p.add_argument("--skip-render", action="store_true", help="Write .blend and measurements only.")
    p.add_argument("--fit", choices=["robust", "all"], default="robust")
    p.add_argument("--ortho", type=float, help="Override a whole batch's orthographic width in studio units.")
    p.add_argument("--output-only", action="store_true", help="Omit source filename from output metadata.")
    args = p.parse_args(sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else [])
    args.out = args.out.resolve()
    args.resolution = args.resolution or (402 if args.preview else 1200)
    args.samples = args.samples or (5 if args.preview else 18)
    if not (64 <= args.resolution <= 8192 and 1 <= args.samples <= 2048):
        p.error("Resolution must be 64–8192 and samples 1–2048.")
    if args.ortho is not None and (not math.isfinite(args.ortho) or args.ortho<=0):
        p.error("--ortho must be finite and positive.")
    for col in ("name", "yaw", "roll", "pitch"):
        if getattr(args, col) and len(getattr(args, col)) != len(args.files):
            p.error("Repeat --"+col+" for each input or omit it.")
    models=[]
    for k, source in enumerate(args.files):
        source=source.resolve(strict=True)
        if source.suffix.lower()!=".glb": p.error("Only .glb inputs are accepted.")
        key=args.name[k] if args.name else source.stem
        if not key or key.strip(" .")!=key or re.search(r'[\x00-\x1f<>:"/\\|?*]',key):
            p.error("Invalid output label: "+key)
        if key.casefold() in {m["label"].casefold() for m in models}: p.error("Output labels must be unique.")
        ang=[(getattr(args,col) or [0.0]*len(args.files))[k] for col in ("pitch","roll","yaw")]
        if not all(map(math.isfinite,ang)): p.error("Angles must be finite.")
        dst=args.out/key
        if args.preview: dst=dst/"preview"
        models.append(dict(label=key, source=source, directory=dst, rotation=ang))
    return args, models

def save_json(path, obj):
    path.write_text(json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False)+"\n",encoding="utf-8")

def glb_report(src):
    with src.open("rb") as stream:
        head = stream.read(20)
        magic,ver,size,meta_size,typ=struct.unpack("<4sIII4s",head)
        if magic!=b"glTF" or ver!=2 or typ!=b"JSON" or size!=src.stat().st_size:
            raise ValueError("Invalid binary glTF v2 header")
        g=json.loads(stream.read(meta_size).rstrip(b" \t\r\n\0"))
        stream.seek(0)
        sha=hashlib.file_digest(stream,"sha256").hexdigest()
    for item in g.get("images",[])+g.get("buffers",[]):
        u=item.get("uri","")
        if u and not u.lower().startswith("data:"): raise ValueError("Expected self-contained GLB. External resources disabled.")
    ac=g.get("accessors",[])
    prim=[p for m in g.get("meshes",[]) for p in m.get("primitives",[])]
    def count(p): return ac[p.get("indices",p["attributes"]["POSITION"])]["count"]
    def tris(p):
        mode=p.get("mode",4)
        return count(p)//3 if mode==4 else max(0,count(p)-2) if mode in (5,6) else 0
    def affected(attr):return sum(tris(p) for p in prim if attr in p["attributes"])
    keys=["meshes","materials","images","textures","nodes","skins","animations"]
    mats=g.get("materials",[])
    return dict(bytes=size,sha256=sha,**{k:len(g.get(k,[])) for k in keys},
                asset_generator=g.get("asset",{}).get("generator",""),
                extensions_used=g.get("extensionsUsed",[]),
                primitives=len(prim),triangles_per_unique_mesh=sum(map(tris,prim)),
                vertex_count_per_primitive_sum=sum(ac[p["attributes"]["POSITION"]]["count"] for p in prim),
                uv0_triangles=affected("TEXCOORD_0"),color0_triangles=affected("COLOR_0"),
                normal_triangles=affected("NORMAL"),tangent_triangles=affected("TANGENT"),
                material_maps={k:sum(k in m.get("pbrMetallicRoughness",m) if k in ("baseColorTexture","metallicRoughnessTexture")
                                      else k in m for m in mats) for k in ("baseColorTexture","metallicRoughnessTexture","normalTexture","occlusionTexture","emissiveTexture")})

def rotation(angles):
    rx,ry,rz=angles
    return Matrix.Rotation(math.radians(rz),4,"Z") @ Matrix.Rotation(math.radians(ry),4,"Y") @ Matrix.Rotation(math.radians(rx),4,"X")

def reset_import(src):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.filepaths.save_version=0
    bpy.context.preferences.filepaths.file_preview_type="NONE"
    bpy.ops.import_scene.gltf(filepath=str(src),import_pack_images=True,merge_vertices=False,import_shading="NORMALS")
    bpy.context.view_layer.update()
    meshes=[o for o in bpy.context.scene.objects if o.type=="MESH" and len(o.data.polygons)]
    if not meshes:raise ValueError("GLB import returned no surface meshes")
    for ob in bpy.context.scene.objects:
        if ob.type=="LIGHT":ob.hide_render=True
    return meshes

def bounds(coords):
    low=coords.min(0);high=coords.max(0)
    return dict(min=low.tolist(),max=high.tolist(),dimensions=(high-low).tolist())

def topology(vertices,faces):
    """Weld only for analysis, remove collapsed triangles for welded incidence analysis, keep the imported mesh untouched."""
    low=vertices.min(0)
    width=float((vertices.max(0)-low).max())
    if width<=1e-14: raise ValueError("Input mesh has no measurable size.")
    # Quantize after world transforms, before orientation correction, so diagnostics are independent of yaw.
    scale=width/1_000_000
    code=np.zeros(len(vertices),np.uint64)
    for i in range(3):
        code=(code<<20)|np.rint((vertices[:,i]-low[i])/scale).astype(np.uint64)
    unique,keep,mapping=np.unique(code,return_index=True,return_inverse=True)
    n=len(unique)
    del unique,code
    mapping=mapping.ravel().astype(np.int32)
    wf=mapping[faces]
    a,b,c=wf.T
    valid=(a!=b)&(b!=c)&(c!=a)
    if not np.any(valid):raise ValueError("All faces collapse on the measurement grid.")
    collapsed=int(len(wf)-np.count_nonzero(valid))
    wf=wf[valid];del a,b,c
    # Raw-area and aspect-ratio checks on the original triangles, in chunks.
    areas=np.empty(len(faces),dtype=np.float64)
    very_thin=0
    for start in range(0,len(faces),150000):
        part=faces[start:start+150000]
        a,b,c=(vertices[idx] for idx in part.T)
        u=b-a;v=c-a
        area2=np.linalg.norm(np.cross(u,v),axis=1)
        longest2=np.maximum.reduce([np.einsum("ij,ij->i",e,e) for e in (u,v,b-c)])
        very_thin+=int(np.count_nonzero((longest2>100*area2)&(area2>0)))
        areas[start:start+len(part)]=area2*.5
    def edge_code(u,v):
        return (np.minimum(u,v).astype(np.uint64)<<32)|np.maximum(u,v).astype(np.uint64)
    packed=np.empty((3,len(wf)),dtype=np.uint64)
    for i in range(3):
        packed[i]=edge_code(wf[:,i],wf[:,(i+1)%3])
    edges,counts=np.unique(packed,return_counts=True)
    del packed
    left=(edges>>32).astype(np.int32);right=(edges&0xffffffff).astype(np.int32)
    border=counts==1
    border_length=0.0
    if np.any(border):
        border_length=float(np.linalg.norm(vertices[keep[left[border]]]-vertices[keep[right[border]]],axis=1).sum())
    boundary_edges=int(np.count_nonzero(border))
    multi_edges=int(np.count_nonzero(counts>2))
    edge_count=len(edges)
    del border,edges,counts
    # Simultaneous union by monotone parent hooks, pointer jumping after each pass.
    parent=np.arange(n,dtype=np.int32)
    for i in range(80):
        if not len(left):break
        child=np.maximum(left,right)
        np.minimum.at(parent,child,np.minimum(left,right))
        while True:
            tmp=parent[parent]
            if np.array_equal(tmp,parent):break
            parent=tmp
        left,right=parent[left],parent[right]
        different=left!=right
        left,right=left[different],right[different]
    if len(left):raise RuntimeError("Components did not converge")
    ids=parent[wf[:,0]]
    comp_count=np.bincount(ids,minlength=n)
    comp_area=np.bincount(ids,weights=areas[valid],minlength=n)
    total_area=float(comp_area.sum())
    if total_area<=0: raise ValueError("Zero total triangle area")
    active=np.flatnonzero(comp_count>0)
    main=active[comp_count[active].argmax()]
    # Keep all substantial parts and their neighbors. Only very small disconnected, remote islands are excluded from framing.
    core=((comp_count>=max(2,len(wf)*.0002)) & (comp_area>=total_area*.00005)) | (comp_area>=total_area*.001)
    core[comp_area.argmax()]=True
    if float(comp_area[core].sum()) < total_area*.995:
        # Many equally sized loose scales, hair cards, or shells may each fall below the single-part threshold.
        order=active[np.argsort(comp_area[active])[::-1]]
        count=int(np.searchsorted(np.cumsum(comp_area[order]),total_area*.995))+1
        core[order[:count]]=True
    base=vertices[core[parent[mapping]]]
    lo,hi=base.min(0),base.max(0)
    pad=np.linalg.norm(hi-lo)*.07
    inside=((vertices>=lo-pad)&(vertices<=hi+pad)).all(1)
    core[parent[mapping[inside]]]=True
    retained=(comp_count>0)&core
    selected=retained[parent[mapping]]
    top=active[np.argsort(comp_count[active])[::-1][:12]]
    info=dict(grid_unit=scale,position_count_after_weld=int(n),
        triangles_collapsed_on_grid=collapsed,zero_or_near_zero_area_triangles=int(np.count_nonzero(areas<=width**2*1e-14)),
        triangles_aspect_ratio_gt_100=very_thin,total_area_raw_world=float(areas.sum()),
        triangle_area_median=float(np.median(areas)),triangle_area_p99=float(np.quantile(areas,.99)),
        edge_count=edge_count,boundary_edges=boundary_edges,boundary_length_raw_world=border_length,
        edges_with_over_two_faces=multi_edges,edge_incidence_two_everywhere=(boundary_edges==0 and multi_edges==0),
        components=int(len(active)),components_under_ten_triangles=int(np.count_nonzero(comp_count[active]<10)),
        largest_component_triangle_fraction=float(comp_count[main]/len(wf)),
        largest_component_area_fraction=float(comp_area.max()/total_area),
        components_by_triangle_count=[dict(triangles=int(comp_count[i]),area_fraction=float(comp_area[i]/total_area)) for i in top],
        remote_island_triangles=int(comp_count[~retained].sum()),
        remote_island_count=int(np.count_nonzero(~retained[active])))
    return info,selected

def measure(meshes,angles,fit):
    vs=[];fs=[];start=0
    counts=dict(polygon_count=0,loops=0,edges=0,open_edges=0,loose_edges=0,edges_with_over_two_faces=0,
                isolated_vertices=0,meshes_with_uv=0,meshes_with_color=0,smooth_polygons=0)
    labels=set()
    for ob in meshes:
        me=ob.data
        pts=np.empty(len(me.vertices)*3,dtype=np.float32);me.vertices.foreach_get("co",pts)
        w=np.asarray(ob.matrix_world,dtype=np.float64)
        pts=pts.reshape(-1,3)@w[:3,:3].T+w[:3,3]
        vs.append(pts)
        tri=np.empty(len(me.loop_triangles)*3,dtype=np.int32);me.loop_triangles.foreach_get("vertices",tri)
        fs.append(tri.reshape(-1,3)+start);start+=len(pts)
        counts["isolated_vertices"]+=int((np.bincount(tri,minlength=len(pts))==0).sum())
        ind=np.empty(len(me.loops),dtype=np.int32);me.loops.foreach_get("edge_index",ind)
        degrees=np.bincount(ind,minlength=len(me.edges))
        sm=np.empty(len(me.polygons),dtype=bool);me.polygons.foreach_get("use_smooth",sm)
        counts["smooth_polygons"]+=int(sm.sum())
        counts["open_edges"]+=int((degrees==1).sum());counts["loose_edges"]+=int((degrees==0).sum())
        counts["edges_with_over_two_faces"]+=int((degrees>2).sum())
        counts["edges"]+=len(me.edges);counts["polygon_count"]+=len(me.polygons);counts["loops"]+=len(me.loops)
        counts["meshes_with_uv"]+=int(bool(me.uv_layers));counts["meshes_with_color"]+=int(bool(me.color_attributes))
        labels.update(c.name for c in me.color_attributes)
    v=np.vstack(vs);f=np.vstack(fs)
    del vs,fs
    if not np.isfinite(v).all():raise ValueError("Non-finite GLB vertex position")
    raw=bounds(v)
    info,mask=topology(v,f)
    rot=np.asarray(rotation(angles))[:3,:3]
    corrected=v@rot.T
    kept=corrected[mask] if fit=="robust" else corrected
    lo=kept.min(0);hi=kept.max(0)
    height=(hi[2]-lo[2])
    if height<=0:raise ValueError("No vertical height. Check source orientation.")
    center=(hi+lo)*.5
    norm=2.0/height
    pts=(kept-center)*norm
    screen=2.0
    for name in AXES:
        loc=Vector(AXES[name])
        q=(-loc).to_track_quat("-Z","Y").to_matrix()
        xy=pts@np.asarray(q)[:,:2]
        screen=max(screen,2*float(np.abs(xy).max()))
    report=dict(mesh_objects=len(meshes),vertices=len(v),triangles=len(f),raw_world_bounds=raw,corrected_bounds=bounds(corrected),
        imported_indices=counts,color_attributes=sorted(labels),geometric_topology=info,
        framing=dict(method=fit,corrected_fit_bounds=bounds(kept),rotation_xyz_degrees=angles,center_before_studio=center.tolist(),
                     normalization_scale=float(norm),normalized_height=2.0,recommended_ortho=screen*1.105))
    return report


def basic_mat(name,color=(.34,.34,.34,1),roughness=.64):
    mat=bpy.data.materials.new(name)
    mat.use_nodes=True;mat.diffuse_color=color;mat.roughness=roughness
    p=next(n for n in mat.node_tree.nodes if n.type=="BSDF_PRINCIPLED")
    p.inputs["Base Color"].default_value=color;p.inputs["Roughness"].default_value=roughness
    return mat

def active_nodes(mat):
    if not mat or not mat.node_tree:return []
    ns=mat.node_tree.nodes
    outputs=[n for n in ns if n.type=="OUTPUT_MATERIAL" and n.is_active_output]
    cyc=set();todo=outputs[:]
    while todo:
        n=todo.pop()
        if n in cyc:continue
        cyc.add(n)
        todo.extend(l.from_node for i in n.inputs for l in i.links)
    return list(cyc)

def reconcile(meshes):
    """Never replace an existing, correctly linked graph. Retain any original replaced material as a fake user."""
    added=[];seen=set();variants={};modes=set()
    for ob in meshes:
        me=ob.data
        if me in seen:continue
        seen.add(me)
        if not len(me.materials):me.materials.append(None)
        names=list(me.color_attributes.keys())
        active="COLOR_0" if "COLOR_0" in names else (me.color_attributes.active_color.name if me.color_attributes.active_color else (names[0] if names else ""))
        for i in range(len(me.materials)):
            original=me.materials[i];nodes=active_nodes(original)
            uses_vc=any(n.type in ("VERTEX_COLOR","ATTRIBUTE") and (getattr(n,"layer_name","") or getattr(n,"attribute_name","")) in ([""]+names) for n in nodes)
            uses_image=any(n.type=="TEX_IMAGE" and n.image for n in nodes)
            if uses_vc:modes.add("vertex_colors")
            if uses_image:modes.add("image_texture")
            if original and (not active or uses_vc):
                if not uses_image and not uses_vc:modes.add("solid_material")
                continue
            key=(original,active)
            if key in variants:
                me.materials[i]=variants[key]
                continue
            old_name=original.name if original else None
            if original:original.use_fake_user=True
            if active:
                old_surface=next((n for n in nodes if n.type=="BSDF_PRINCIPLED"),None)
                mat=original.copy() if old_surface else basic_mat("Studio • Vertex colors")
                mat.name="Studio • "+active+" "+(old_name or "Default")
                bsdf=mat.node_tree.nodes.get(old_surface.name) if old_surface else next(n for n in mat.node_tree.nodes if n.type=="BSDF_PRINCIPLED")
                base=bsdf.inputs["Base Color"]
                t=mat.node_tree;vc=t.nodes.new("ShaderNodeVertexColor");vc.layer_name=active
                vc.location=bsdf.location+Vector((-620,-170))
                if base.is_linked and uses_image:
                    socket=base.links[0].from_socket
                    m=t.nodes.new("ShaderNodeMixRGB");m.blend_type="MULTIPLY";m.inputs[0].default_value=1.0
                    m.location=bsdf.location+Vector((-270,0));t.links.new(socket,m.inputs[1]);t.links.new(vc.outputs["Color"],m.inputs[2])
                    t.links.new(m.outputs["Color"],base)
                    action="linked vertex colors multiplied with base texture"
                else:
                    t.links.new(vc.outputs["Color"],base);action="linked vertex colors"
                modes.add("vertex_colors")
            else:
                mat=basic_mat("Studio • No source material")
                action="neutral fallback, no source material";modes.add("neutral_fallback")
            me.materials[i]=mat;variants[key]=mat
            added.append(dict(source_material=old_name,studio_material=mat.name,action=action,attribute=active or None))
    return dict(display_modes=sorted(modes),review_materials=added)

def import_textures():
    return [dict(name=i.name,width=int(i.size[0]),height=int(i.size[1]),packed=bool(i.packed_file),space=i.colorspace_settings.name)
            for i in bpy.data.images if i.source=="FILE" and (i.filepath or i.packed_file or i.has_data)]

def setup_world(scene):
    world=bpy.data.worlds.new("Studio | Grey slate");world.use_nodes=True;scene.world=world
    tree=world.node_tree;tree.nodes.clear()
    def node(kind,x,y):
        n=tree.nodes.new(kind);n.location=(x,y);return n
    L=tree.links.new
    tc=node("ShaderNodeTexCoord",-1140,-130);dist=node("ShaderNodeVectorMath",-900,-150)
    dist.operation="DISTANCE";dist.inputs[1].default_value=(.51,.56,0)
    L(tc.outputs["Window"],dist.inputs[0])
    ramp=node("ShaderNodeValToRGB",-685,-150)
    ramp.color_ramp.interpolation="EASE"
    ramp.color_ramp.elements[0].color=(.128,.134,.145,1)
    ramp.color_ramp.elements[1].position=.71
    ramp.color_ramp.elements[1].color=(.021,.025,.031,1)
    L(dist.outputs["Value"],ramp.inputs[0])
    back=node("ShaderNodeBackground",-338,-102);L(ramp.outputs[0],back.inputs[0])
    fill=node("ShaderNodeBackground",-340,93);fill.inputs[0].default_value=(.37,.38,.40,1);fill.inputs[1].default_value=.43
    lp=node("ShaderNodeLightPath",-377,458)
    mix=node("ShaderNodeMixShader",-70,130)
    L(lp.outputs["Is Camera Ray"],mix.inputs[0]);L(fill.outputs[0],mix.inputs[1]);L(back.outputs[0],mix.inputs[2])
    out=node("ShaderNodeOutputWorld",145,130);L(mix.outputs[0],out.inputs[0])

def workshop(run,scene,meshes,args,width):
    # Only an outer neutral parent moves. Native glTF nodes retain their transforms and proportions.
    imported=list(scene.objects)
    rig=bpy.data.collections.new("90 • Studio");scene.collection.children.link(rig)
    normalized=bpy.data.objects.new("00 • Studio alignment",None)
    scene.collection.objects.link(normalized);normalized.empty_display_size=.08
    for ob in imported:
        if not ob.parent:ob.parent=normalized
    spec=run["mesh"]["framing"]
    normalized.matrix_world=Matrix.Scale(spec["normalization_scale"],4) @ Matrix.Translation(-Vector(spec["center_before_studio"])) @ rotation(spec["rotation_xyz_degrees"])
    world_origin=Vector((0,0,0))
    def fixture(data,location):
        ob=bpy.data.objects.new(data.name,data);rig.objects.link(ob);ob.location=location
        ob.rotation_euler=(world_origin-Vector(location)).to_track_quat("-Z","Y").to_euler()
        return ob
    cameras={}
    for key,offset in AXES.items():
        data=bpy.data.cameras.new("View • "+key);data.type="ORTHO";data.ortho_scale=width;data.display_size=.10
        data.clip_start=.001;data.clip_end=128
        cameras[key]=fixture(data,Vector(offset)*max(width*2.5,5))
    scene.camera=cameras["front"]
    def light(name,loc,power,size,height,col):
        d=bpy.data.lights.new(name,"AREA");d.shape="RECTANGLE";d.energy=power;d.size=size;d.size_y=height;d.color=col
        fixture(d,loc)
    light("01 • Key",(-2.5,-3.4,3.15),405,2.9,2.52,(1,.966,.922))
    light("02 • Fill",(3.2,-2.23,1.2),226,2.64,2.48,(.878,.946,1))
    light("03 • Rim",(2.5,2.08,2.65),359,1.24,3.25,(.92,.955,1))
    light("04 • Return",(-2.78,2.86,1.42),272,2.55,2.12,(1,.974,.936))
    light("05 • Overhead",(0,.43,4.2),186,2.45,1.66,(1,.98,.96))
    setup_world(scene)
    scene.render.engine="CYCLES";scene.cycles.device="CPU";scene.cycles.seed=53
    scene.cycles.use_denoising=True;scene.cycles.use_adaptive_sampling=False
    scene.cycles.samples=args.samples;scene.cycles.max_bounces=5;scene.cycles.diffuse_bounces=2;scene.cycles.glossy_bounces=3
    scene.cycles.sample_clamp_indirect=5
    scene.render.resolution_x=scene.render.resolution_y=args.resolution;scene.render.resolution_percentage=100
    scene.render.image_settings.file_format="PNG";scene.render.image_settings.color_mode="RGB";scene.render.image_settings.color_depth="8"
    scene.render.film_transparent=False;scene.render.use_compositing=False
    scene.view_settings.view_transform="AgX";scene.view_settings.look="AgX - Medium High Contrast";scene.view_settings.exposure=0.0
    scene.render.filepath="//front.png"
    scene.view_layers[0].material_override=None
    bpy.ops.object.select_all(action="DESELECT")
    bpy.context.view_layer.update()
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type=="VIEW_3D":
                space=area.spaces.active
                space.overlay.show_overlays=False
                space.shading.type="SOLID";space.shading.light="STUDIO"
                mode=run["display"]["display_modes"]
                if "image_texture" in mode:space.shading.color_type="TEXTURE"
                elif "vertex_colors" in mode:space.shading.color_type="VERTEX"
                else:space.shading.color_type="MATERIAL"
                space.clip_start=.001
                space.region_3d.view_rotation=cameras["front"].rotation_euler.to_quaternion()
                space.region_3d.view_perspective="ORTHO";space.region_3d.view_location=world_origin;space.region_3d.view_distance=width*1.08
    mat=basic_mat("Studio • Clay",(.368,.363,.352,1),.635);mat.use_fake_user=True
    guide=bpy.data.texts.new("00 • 检查说明")
    guide.write("统一对照  |  "+run["label"]+"\n\n"
        "F12 在 CPU 上用 Cycles 渲染。实体视图只用于查看网格，材质以渲染为准。\n"
        "主镜头位于 -Y。quarter 斜视偏转 38°，back 为背面。相机和灯光位于 90 • Studio。\n"
        "在视图层的材质覆盖中选 Studio • Clay 可查看白模。初始场景使用导入材质或必要的色彩兼容处理。\n"
        "外层 00 • Studio alignment 只负责坐标校正和等高归一化，原始 GLB 不变。\n"
        "源模型较小的断开碎片可能未参与取景，但没有删除。具体数值见同目录 metrics.json。\n")
    return cameras,mat

def prepare(model,args):
    dst=model["directory"];dst.mkdir(exist_ok=True,parents=True)
    src=model["source"];t0=time.perf_counter()
    print("MEASURE",model["label"],flush=True)
    report=dict(version=STUDIO_VERSION,label=model["label"],blender=bpy.app.version_string,source=glb_report(src))
    if not args.output_only:report["source"]["filename"]=src.name
    start=time.perf_counter();meshes=reset_import(src)
    report["import_seconds"]=round(time.perf_counter()-start,3)
    report["textures"]=import_textures()
    report["mesh"]=measure(meshes,model["rotation"],args.fit)
    report["measurement_seconds_including_import"]=round(time.perf_counter()-t0,3)
    model["report"]=report
    save_json(dst/"metrics.json",report)
    print("MEASURED",model["label"],report["mesh"]["triangles"],"recommended_ortho",report["mesh"]["framing"]["recommended_ortho"],flush=True)

def render_outputs(model,args,width,already_open=False):
    dst=model["directory"];report=model["report"]
    if already_open:
        meshes=[o for o in bpy.context.scene.objects if o.type=="MESH" and len(o.data.polygons)]
    else:meshes=reset_import(model["source"])
    scene=bpy.context.scene
    report["display"]=reconcile(meshes)
    cameras,clay=workshop(report,scene,meshes,args,width)
    report["studio"]=dict(engine="Cycles",device="CPU",ortho_width=width,resolution=[args.resolution]*2,
        samples=args.samples,color_transform=scene.view_settings.view_transform,look=scene.view_settings.look,
        preview=args.preview,target_height=2.0,may_crop=width<report["mesh"]["framing"]["recommended_ortho"]/1.105,
        camera_offsets_xyz=AXES,render_seconds={})
    if not args.preview:
        bpy.ops.file.pack_all()
        bpy.ops.wm.save_as_mainfile(filepath=str(dst/(model["label"]+".blend")),compress=True)
    if not args.skip_render:
        scene.render.use_persistent_data=True
        for key in (AXES if args.preview else ANGLES):
            scene.camera=cameras[key]
            for override in ([False] if args.preview else [False,True]):
                scene.view_layers[0].material_override=clay if override else None
                tag=key+("_clay" if override else "")
                scene.render.filepath=str(dst/(tag+".png"))
                t0=time.perf_counter()
                bpy.ops.render.render(write_still=True)
                if not (dst/(tag+".png")).is_file():raise RuntimeError("Render failed: "+tag)
                report["studio"]["render_seconds"][tag]=round(time.perf_counter()-t0,3)
                save_json(dst/"metrics.json",report)
        scene.render.use_persistent_data=False
    save_json(dst/"metrics.json",report)
    print("COMPLETE",model["label"],dst,flush=True)

def overview(args,models):
    output="preview_batch" if args.preview else "batch"
    rows=[]
    for model in models:
        item=model["report"];raw=item["source"];mesh=item["mesh"];geo=mesh["geometric_topology"]
        rows.append(dict(model=item["label"],sha256=raw["sha256"],bytes=raw["bytes"],triangles=mesh["triangles"],
            vertices=mesh["vertices"],mesh_objects=mesh["mesh_objects"],materials=raw["materials"],images=raw["images"],
            uv_triangles=raw["uv0_triangles"],vertex_color_triangles=raw["color0_triangles"],
            color_delivery="+".join(item["display"]["display_modes"]),
            open_edges_raw=mesh["imported_indices"]["open_edges"],open_edges_welded=geo["boundary_edges"],
            edge_fanout_gt_two_welded=geo["edges_with_over_two_faces"],surface_components=geo["components"],
            main_component_fraction=geo["largest_component_triangle_fraction"],tiny_components=geo["components_under_ten_triangles"],
            degenerate_triangles=geo["zero_or_near_zero_area_triangles"],thin_triangles=geo["triangles_aspect_ratio_gt_100"],
            ortho_width=item["studio"]["ortho_width"],preview=item["studio"]["preview"]))
    basename=output if len(models)>1 else output+"_"+models[0]["label"]
    with (args.out/(basename+".csv")).open("w",encoding="utf-8-sig",newline="") as f:
        wr=csv.DictWriter(f,fieldnames=list(rows[0]));wr.writeheader();wr.writerows(rows)
    save_json(args.out/(basename+".json"),[m["report"] for m in models])

if __name__=="__main__":
    args,models=arguments()
    for model in models:prepare(model,args)
    needed=max(m["report"]["mesh"]["framing"]["recommended_ortho"] for m in models)
    width=args.ortho or max(2.24,math.ceil(needed*50)/50)
    for model in models:render_outputs(model,args,width,len(models)==1)
    overview(args,models)
