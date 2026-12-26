"""Import a local GLB mesh into a separate Blender scene, frame, save and inspect it without editing the input."""
from pathlib import Path
import sys,bpy as b,math,json,time
from mathutils import Vector
argv=sys.argv[sys.argv.index('--')+1:]
src=Path(argv[0]).resolve(strict=True)
assert src.suffix.lower()=='.glb'
out=(Path(argv[1]).resolve() if len(argv)>1 else src.parent/'Blender_Check')/(src.stem+'_'+time.strftime('%Y%m%d_%H%M%S'))
out.mkdir(exist_ok=False,parents=True)
b.ops.wm.read_factory_settings(use_empty=True)
b.ops.import_scene.gltf(filepath=str(src))
scene=b.context.scene
obs=[o for o in scene.objects if o.type=='MESH' and len(o.data.vertices)]
assert len(obs)>0
pts=[o.matrix_world@Vector(v) for o in obs for v in o.bound_box]
mn=Vector([min(p[i] for p in pts) for i in range(3)])
mx=Vector([max(p[i] for p in pts) for i in range(3)])
center=(mn+mx)*.5;w=(mx-mn).length;assert math.isfinite(w) and w>0
data=dict(source=src.name,mesh_objects=len(obs),triangles=sum(len(o.data.loops)-2*len(o.data.polygons) for o in obs),size_blender_units=list(mx-mn),meshes_with_uv=sum(bool(o.data.uv_layers) for o in obs),materials=len(b.data.materials))
(out/'mesh_stats.json').write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
def point(name,dat,offset):
    obj=b.data.objects.new(name,dat);scene.collection.objects.link(obj);obj.location=center+w*Vector(offset)
    obj.rotation_euler=(center-obj.location).to_track_quat('-Z','Y').to_euler()
    return obj
for o in scene.objects:
    if o.type=='LIGHT':o.hide_render=True
for name,offset,en in [('Softbox',(-.71,-1,1.24),49),('Edge',(1,.51,.9),60),('Fill',(.8,-1,.04),15)]:
    dat=b.data.lights.new(name,'AREA');dat.energy=en*w*w;dat.size=.76*w
    point(name,dat,offset)
cameras=[]
for n,v in [('View_A',(0,-3,0)),('View_B',(-2.2,-2.4,.42)),('View_C',(0,3,0))]:
    dat=b.data.cameras.new(n);dat.type='ORTHO';dat.ortho_scale=w*1.03;dat.clip_start=w*.001;dat.clip_end=w*11
    cameras.append(point(n,dat,v))
scene.world=b.data.worlds.new('Soft Grey');scene.world.color=(.064,.069,.08)
scene.render.engine='CYCLES';scene.cycles.samples=8;scene.cycles.use_denoising=True
scene.render.resolution_x=scene.render.resolution_y=850;scene.render.resolution_percentage=100
scene.camera=cameras[0];scene.render.filepath='//view.png'
for area in b.context.screen.areas:
    if area.type=='VIEW_3D':
        space=area.spaces.active;space.overlay.show_overlays=False;space.region_3d.view_location=center;space.region_3d.view_distance=w*1.05;space.region_3d.view_rotation=cameras[1].rotation_euler.to_quaternion()
b.context.preferences.filepaths.file_preview_type='NONE'
b.ops.file.pack_all()
b.ops.wm.save_as_mainfile(filepath=str(out/(src.stem+'.blend')),compress=True)
# Override is only for the three inspection pictures, preserving imported materials in .blend.
mat=b.data.materials.new('Clay');mat.use_nodes=True;mat.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value=(.38,.346,.313,1)
scene.view_layers[0].material_override=mat
for cam in cameras:
    scene.camera=cam;scene.render.filepath=str(out/(cam.name+'.png'));b.ops.render.render(write_still=True)
print('GLB_CHECK_OK',data)
