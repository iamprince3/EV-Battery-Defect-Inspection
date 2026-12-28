"""Original Blender 4.0+ procedural EV module + synthetic YOLO annotations.
Run in Blender Text Editor or via blender -b --python EV_Battery_YOLOv8.py.
Default 5 images. Synthetic engineering visualization, not a real detector or thermal model.
No third-party assets. Geometry units metres. Use a NEW output folder.
"""
import argparse, json, math, os, random, sys, tempfile
from pathlib import Path
import bpy
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view

SEED=20261228
CLASSES=["thermal_defect","loose_bolt"]
SCENE_NAME="EV_BATTERY_INSPECTION"
RES=640
CYL_CACHE={}
S=None
M={}
CELLS=[]
BOLTS=[]
LIGHTS=[]
DEVICE_INFO={}

def default_output():
    return "C:/EV_Battery_Dataset" if os.name=="nt" else os.path.abspath("EV_Battery_Dataset")

def material(name, rgba, metal=0., rough=.5):
    m=bpy.data.materials.new(name)
    m.diffuse_color=rgba;m.use_nodes=True
    p=m.node_tree.nodes.get("Principled BSDF")
    p.inputs["Base Color"].default_value=rgba
    p.inputs["Metallic"].default_value=metal
    p.inputs["Roughness"].default_value=rough
    return m,p

def textured(name,colors,metal,rough,scale,bump=.04,stretch=(1,1,1),emission=0):
    m,p=material(name,colors[0],metal,rough)
    n=m.node_tree.nodes;l=m.node_tree.links
    tex=n.new("ShaderNodeTexCoord");mapping=n.new("ShaderNodeVectorMath");mapping.operation="MULTIPLY";mapping.inputs[1].default_value=stretch
    noise=n.new("ShaderNodeTexNoise");noise.inputs["Scale"].default_value=scale;noise.inputs["Detail"].default_value=3
    ramp=n.new("ShaderNodeValToRGB");cr=ramp.color_ramp
    cr.elements[0].position=0;cr.elements[0].color=colors[0];cr.elements[1].position=1;cr.elements[1].color=colors[-1]
    if len(colors)>2:
        for i,col in enumerate(colors[1:-1],1):cr.elements.new(i/(len(colors)-1)).color=col
    bn=n.new("ShaderNodeBump");bn.inputs["Strength"].default_value=bump;bn.inputs["Distance"].default_value=.0002
    l.new(tex.outputs["Generated"],mapping.inputs[0]);l.new(mapping.outputs[0],noise.inputs["Vector"]);l.new(noise.outputs["Fac"],ramp.inputs[0]);l.new(ramp.outputs[0],p.inputs["Base Color"]);l.new(noise.outputs["Fac"],bn.inputs["Height"]);l.new(bn.outputs[0],p.inputs["Normal"])
    if emission:
        p.inputs["Emission Color"].default_value=(.70,.12,.008,1);p.inputs["Emission Strength"].default_value=emission
    return m

def materials():
    M.clear()
    M["aluminum"]=textured("Brushed anodized aluminium",[(.37,.42,.48,1),(.70,.73,.75,1)],.88,.44,95,.12,(1,13,2))
    M["copper"]=textured("Polished copper busbar",[(.50,.20,.07,1),(.83,.43,.19,1)],.92,.36,42,.03)
    M["plastic"]=textured("Glass filled holder polymer",[(.014,.018,.022,1),(.045,.05,.055,1)],.08,.65,35,.06)
    M["steel"]=material("Machined steel terminals",(.38,.43,.47,1),.92,.40)[0]
    M["green"]=material("Green cell sleeve",(.055,.24,.075,1),.28,.33)[0]
    M["silver"]=material("Silver cell sleeve",(.60,.64,.65,1),.74,.32)[0]
    M["insulator"]=material("Cream terminal insulating ring",(.76,.74,.60,1),.05,.58)[0]
    M["burn"]=textured("THERMAL BURN — synthetic brown soot orange",[(.012,.008,.006,1),(.075,.022,.008,1),(.26,.075,.016,1),(.50,.20,.035,1)],.1,.76,12,.21,(2,2,4),.035)
    M["corrosion"]=textured("CORRODED TERMINAL — synthetic pitting",[(.055,.032,.016,1),(.20,.085,.038,1),(.45,.18,.055,1),(.11,.28,.22,1)],.42,.72,31,.22)
    M["burn"].use_fake_user=True;M["corrosion"].use_fake_user=True
    # Thin laser grid lines; the transparent panel does not occlude objects.
    m,p=material("Optical scan light",(.01,.55,.65,1),0,.35)
    p.inputs["Emission Color"].default_value=(.005,.65,.85,1);p.inputs["Emission Strength"].default_value=.55
    M["laser"]=m
    M["floor"]=textured("Warehouse studio floor",[(.035,.045,.06,1),(.08,.10,.12,1)],.32,.65,24,.03)
    M["mark"]=material("Orientation labels",(.72,.78,.82,1),.05,.65)[0]

def link(name,mesh,loc,mat):
    o=bpy.data.objects.new(name,mesh);S.collection.objects.link(o);o.location=loc
    if mat is not None: o.data.materials.append(mat)
    return o

def meshbox(name,loc,size,mat,bevel=0):
    x,y,z=(v/2 for v in size)
    vs=[(-x,-y,-z),(x,-y,-z),(x,y,-z),(-x,y,-z),(-x,-y,z),(x,-y,z),(x,y,z),(-x,y,z)]
    fs=[(3,2,1,0),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)]
    me=bpy.data.meshes.new(name);me.from_pydata(vs,[],fs);me.update();ob=link(name,me,loc,mat)
    if bevel:
        mod=ob.modifiers.new("Rounded manufactured edges","BEVEL");mod.width=bevel;mod.segments=2
        ob.modifiers.new("Weighted normals","WEIGHTED_NORMAL")
    return ob

def cylinder(name,loc,radius,height,mat,segments=24,inner=None):
    # Ring geometry has actual central hole; avoids a fake painted hole.
    rings=[]
    rad_list=[radius,radius] if inner is None else [radius,radius,inner,inner]
    zlist=[-height/2,height/2] if inner is None else [-height/2,height/2,-height/2,height/2]
    for r,z in zip(rad_list,zlist):rings.extend((r*math.cos(2*math.pi*i/segments),r*math.sin(2*math.pi*i/segments),z) for i in range(segments))
    f=[]
    n=segments
    for i in range(n):
        j=(i+1)%n;f.append((i,j,j+n,i+n))
        if inner is not None:
            f.extend([(i+n,j+n,j+3*n,i+3*n),(j,i,i+2*n,j+2*n),(j+2*n,i+2*n,i+3*n,j+3*n)])
    if inner is None:f.extend([tuple(reversed(range(n))),tuple(range(n,2*n))])
    me=bpy.data.meshes.new(name);me.from_pydata(rings,[],f);me.update()
    ob=link(name,me,loc,mat)
    if segments>8:
        for poly in me.polygons:poly.use_smooth=(len(poly.vertices)==4 and (inner is None or poly.index%4 in (0,3)))
    return ob

def text_object(name,word,loc,size):
    c=bpy.data.curves.new(name,"FONT");c.body=word;c.size=size;c.align_x="CENTER";c.extrude=.00003
    o=bpy.data.objects.new(name,c);S.collection.objects.link(o);o.location=loc;c.materials.append(M["mark"]);return o

def camera_at(loc):
    cam=S.camera;cam.location=loc
    cam.rotation_euler=(Vector((0,0,.041))-cam.location).to_track_quat("-Z","Y").to_euler()

def light(name,loc,watts,size,colour):
    data=bpy.data.lights.new(name,"AREA");data.energy=watts;data.shape="DISK";data.size=size;data.color=colour
    ob=bpy.data.objects.new(name,data);S.collection.objects.link(ob);ob.location=loc
    ob.rotation_euler=(Vector((0,0,.04))-ob.location).to_track_quat("-Z","Y").to_euler()
    LIGHTS.append((ob,watts))
    return ob

def configure_device(scene):
    """Choose OptiX only when a real compatible GPU is exposed; otherwise CPU."""
    scene.render.engine="CYCLES";scene.cycles.samples=32;scene.cycles.use_denoising=True
    scene.cycles.device="CPU"
    oidn_available=True
    try:scene.cycles.denoiser="OPENIMAGEDENOISE"
    except (TypeError,ValueError):oidn_available=False;scene.cycles.use_denoising=False
    info={"requested":"OPTIX","selected":"CPU","device_names":[],"reason":"No compatible OptiX runtime detected","denoising_requested":True,"denoising_enabled":oidn_available, "denoising_fallback_reason":None if oidn_available else "No CPU denoiser enum exposed by this Blender build"}
    try:
        pref=bpy.context.preferences.addons["cycles"].preferences
        pref.compute_device_type="OPTIX"
        pref.refresh_devices()
        gpus=[d for d in pref.devices if d.type=="OPTIX"]
        if gpus:
            for d in pref.devices:d.use=d.type=="OPTIX"
            scene.cycles.device="GPU";scene.cycles.denoiser="OPTIX";scene.cycles.use_denoising=True
            info.update(selected="OPTIX",device_names=[d.name for d in gpus],reason="Detected actual Blender OptiX device(s)",denoising_enabled=True,denoising_fallback_reason=None)
    except Exception as e:info["reason"]=f"OptiX unavailable: {type(e).__name__}: {e}"
    DEVICE_INFO.clear();DEVICE_INFO.update(info)
    return info

def build_scene():
    global S
    # Do not destroy an existing user's scene. A new empty scene clears default objects
    # from the working scene while preserving all other scenes in the opened file.
    S=bpy.data.scenes.new(SCENE_NAME)
    if bpy.context.window is None:raise RuntimeError("A Blender window context is required (normal GUI or -b).")
    bpy.context.window.scene=S
    CELLS.clear();BOLTS.clear();LIGHTS.clear();materials()
    S.unit_settings.system="METRIC";S.unit_settings.length_unit="METERS"
    # Open tray structure: 2x2 submodules, each 6 columns x4 rows, 21x70mm cells.
    pitch=.028;sep=.029
    sx=6*pitch+sep;sy=4*pitch+sep
    outer_x=sx+6*pitch+.055;outer_y=sy+4*pitch+.037
    floor_z=.004;cell_z=.045;cell_top=.080
    meshbox("Enclosure floor",(0,0,.001),(outer_x,outer_y,.010),M["aluminum"],.0015)
    for sign in (-1,1):
        meshbox("Enclosure longitudinal wall",(0,sign*(outer_y/2-.005),.039),(outer_x,.010,.077),M["aluminum"],.001)
        meshbox("Enclosure end wall",(sign*(outer_x/2-.005),0,.039),(.010,outer_y-.016,.077),M["aluminum"],.001)
        meshbox("Machined upper flange",(0,sign*(outer_y/2-.005),.081),(outer_x,.016,.006),M["aluminum"],.001)
        # Exterior longitudinal cooling fins.
        for j in range(9):
            x=-outer_x/2+.023+j*(outer_x-.046)/8
            meshbox("Cooling fin",(x,sign*(outer_y/2+.008),.038),(.006,.020,.066),M["aluminum"],.0009)
        for xx in (-outer_x/2+.015,outer_x/2-.015):
            cylinder("Mounting lug", (xx,sign*(outer_y/2+.018),.006),.012,.009,M["aluminum"],24,inner=.005)
    for module in range(4):
        mx=(-.5 if module%2==0 else .5)*sx;my=(-.5 if module//2==0 else .5)*sy
        meshbox("Submodule %d base holder"%(module+1),(mx,my,.011),(6*pitch+.008,4*pitch+.008,.010),M["plastic"],.002)
        for row in range(4):
            y=my+(row-1.5)*pitch
            # Narrow copper strip across cell terminals; exposed cap shoulders/sleeves remain visible.
            meshbox("Module %d copper row %d"%(module+1,row+1),(mx,y,.0838),(5*pitch+.031,.0055,.003),M["copper"],.0006)
            for col in range(6):
                x=mx+(col-2.5)*pitch;idx=module*24+row*6+col
                holder=cylinder("Holder ring %03d"%idx,(x,y,.016),.0127,.008,M["plastic"],24,inner=.0106)
                sleeve=cylinder("21700 Cell %03d sleeve"%idx,(x,y,cell_z),.0105,.070,M["green"] if (row+col+module)%3 else M["silver"],32)
                cap=cylinder("21700 Cell %03d cap"%idx,(x,y,.0802),.01045,.0012,M["steel"],32)
                ins=cylinder("Terminal insulation %03d"%idx,(x,y,.0814),.0067,.0011,M["insulator"],24,inner=.0047)
                terminal=cylinder("Positive terminal %03d"%idx,(x,y,.0824),.0045,.0021,M["steel"],24)
                for o in (sleeve,cap,holder,ins,terminal):
                    o["cell_id"]=idx;o["module_id"]=module+1
                CELLS.append({"id":idx,"module":module+1,"xy":(x,y),"parts":[sleeve,cap],"normal":[sleeve.data.materials[0],cap.data.materials[0]]})
            # Busbar fasteners, positive modeling clearance from cell envelope.
            for sign in (-1,1):
                bx=mx+sign*(2.5*pitch+.0129)
                # Seat ring and hex head sit on independent copper tab.
                meshbox("Fastener copper tab",(bx,y,.0832),(.016,.015,.003),M["copper"],.00055)
                seat=cylinder("Bolt seat",(bx,y,.086),.0049,.0016,M["steel"],24,inner=.0030)
                # Hole is dark recessed mesh, at bottom of actual washer ring.
                bore=cylinder("Bolt seat dark recess",(bx,y,.08515),.00295,.00025,M["plastic"],20)
                bolt=cylinder("Busbar terminal hex bolt %02d"%len(BOLTS),(bx,y,.0896),.0040,.0054,M["steel"],6)
                bolt.rotation_euler.z=(row%2)*math.pi/6
                bolt["bolt_id"]=len(BOLTS);seat["seat_for"]=len(BOLTS)
                BOLTS.append({"id":len(BOLTS),"bolt":bolt,"seat":seat,"bore":bore,"home":bolt.location.copy(),"rot":bolt.rotation_euler.copy(),"normal":bolt.data.materials[0],"seat_normal":seat.data.materials[0]})
        text_object("Module label","M%d"%(module+1),(mx,my-2.23*pitch,.016),.005)
    # Laser scan overlay: transparent plane represented by sparse glowing line segments
    # around the actual grid perimeter; actual transparent surface in viewport.
    plane_mat,pp=material("Scan glass transparent",(.01,.65,.8,.05),0,.1)
    plane_mat.node_tree.nodes.clear();nn=plane_mat.node_tree.nodes;ll=plane_mat.node_tree.links
    t=nn.new("ShaderNodeBsdfTransparent");out=nn.new("ShaderNodeOutputMaterial");ll.new(t.outputs[0],out.inputs["Surface"])
    plane_mat.diffuse_color=(.01,.7,.9,.12)
    grid=meshbox("Transparent optical scan plane",(0,0,.122),(outer_x+.022,outer_y+.025,.0001),plane_mat)
    grid.hide_render=True # transparent marker stays in viewport; emitters provide actual visible grid
    for sign in (-1,1):
        meshbox("Scanner luminous perimeter",(0,sign*(outer_y/2+.009),.122),(outer_x+.025,.00065,.00065),M["laser"])
        meshbox("Scanner luminous perimeter",(sign*(outer_x/2+.010),0,.122),(.00065,outer_y+.02,.00065),M["laser"])
    for j in range(7):
        xx=-outer_x/2+j*outer_x/6
        line=meshbox("Optical scan grid thin",(xx,0,.122),(.00024,outer_y+.015,.00024),M["laser"])
        line.visible_shadow=False
    for j in range(5):
        yy=-outer_y/2+j*outer_y/4
        line=meshbox("Optical scan grid thin",(0,yy,.122),(outer_x+.015,.00024,.00024),M["laser"])
        line.visible_shadow=False
    meshbox("Studio surface",(0,0,-.011),(2.4,2.4,.018),M["floor"])
    # Procedural warehouse-like ambient world (not HDRI).
    w=bpy.data.worlds.new("Procedural warehouse ambient");S.world=w;w.use_nodes=True
    n=w.node_tree.nodes;l=w.node_tree.links;bg=n.get("Background")
    tex=n.new("ShaderNodeTexCoord");noise=n.new("ShaderNodeTexNoise");noise.inputs["Scale"].default_value=2.7
    ramp=n.new("ShaderNodeValToRGB");ramp.color_ramp.elements[0].color=(.09,.12,.16,1);ramp.color_ramp.elements[1].color=(.43,.47,.52,1)
    l.new(tex.outputs["Normal"],noise.inputs["Vector"]);l.new(noise.outputs["Fac"],ramp.inputs[0]);l.new(ramp.outputs[0],bg.inputs["Color"]);bg.inputs["Strength"].default_value=.30
    light("Key broad studio",(-.32,-.33,.48),4.0,.32,(1,.93,.82))
    light("Cool fill",(.32,-.12,.38),2.6,.28,(.76,.88,1))
    light("Rim overhead",(.02,.38,.44),5.0,.26,(.88,.94,1))
    d=bpy.data.cameras.new("Dataset Camera");cam=bpy.data.objects.new("Dataset Camera",d);S.collection.objects.link(cam);S.camera=cam
    d.type="PERSP";d.lens=48;d.sensor_width=36;d.clip_start=.01;d.clip_end=5
    camera_at((.005,-.09,.74))
    S.render.resolution_x=RES;S.render.resolution_y=RES;S.render.resolution_percentage=100
    S.render.image_settings.file_format="PNG";S.render.image_settings.color_mode="RGB";S.render.film_transparent=False
    S.view_settings.view_transform="AgX";S.view_settings.exposure=-.2;S.cycles.max_bounces=6;S.cycles.diffuse_bounces=3;S.cycles.glossy_bounces=3;S.cycles.sample_clamp_indirect=3.;S.render.threads_mode="FIXED";S.render.threads=2
    configure_device(S)
    S["cell_count"]=len(CELLS);S["bolt_count"]=len(BOLTS);S["dataset_scope"]="Synthetic labels only. Missing bolt labels expected visible seat, not invisible geometry."
    bpy.context.view_layer.update()
    return S

def reset_defects():
    for c in CELLS:
        for ob,mat in zip(c["parts"],c["normal"]):ob.data.materials[0]=mat
    for b in BOLTS:
        ob=b["bolt"];ob.location=b["home"];ob.rotation_euler=b["rot"];ob.hide_render=False;ob.hide_viewport=False
        ob.data.materials[0]=b["normal"];b["seat"].data.materials[0]=b["seat_normal"]
    bpy.context.view_layer.update()

def projected_points(objects):
    return [ob.matrix_world @ Vector(v) for ob in objects for v in ob.bound_box]

def yolo_box(points):
    # Blender coordinates: x rightward, y upward, unlike YOLO y downward.
    coords=[world_to_camera_view(S,S.camera,p) for p in points]
    if not coords or any(v.z<=0 for v in coords):return None
    lo_x,hi_x=min(v.x for v in coords),max(v.x for v in coords)
    lo_y,hi_y=min(v.y for v in coords),max(v.y for v in coords)
    # Reject truncated objects rather than clipping silently.
    if min(lo_x,lo_y)<.005 or max(hi_x,hi_y)>.995:return None
    w,h=hi_x-lo_x,hi_y-lo_y
    if min(w,h)*RES<6:return None
    return ((lo_x+hi_x)/2,1-(lo_y+hi_y)/2,w,h)

def ray_visible(point,target_names):
    # Ray through exact surface point; ignore sparse scan overlay and transparent marker,
    # which does not form a defect target. Other geometry is an occluder.
    deps=bpy.context.evaluated_depsgraph_get()
    origin=S.camera.matrix_world.translation.copy();vec=point-origin;distance=vec.length
    direction=vec.normalized()
    for _ in range(8):
        hit,loc,normal,index,obj,matrix=S.ray_cast(deps,origin,direction,distance=distance+.0005)
        if not hit:return False
        if obj.name in target_names:return True
        if obj.name.startswith(("Optical scan","Transparent optical","Scanner luminous")):
            step=(loc-origin).length+.00015;origin=loc+direction*.00015;distance-=step
            if distance<=0:return False
            continue
        return False
    return False

def thermal_visible(c):
    x,y=c["xy"];names={o.name for o in c["parts"]}
    samples=[Vector((x+dx,y+dy,.0808)) for dx,dy in [(0,.008),(0,-.008),(.005,.006),(-.005,-.006),(.006,-.005),(-.006,.005)]]
    return sum(ray_visible(p,names) for p in samples)>=4

def bolt_visible(b,missing):
    ob=b["bolt"]
    if missing:
        names={b["seat"].name,b["bore"].name}
        x,y,z=b["home"];samples=[Vector((x+dx,y+dy,.0868)) for dx,dy in [(0,0),(.004,0),(-.004,0),(0,.004),(0,-.004)]]
    else:
        names={ob.name};samples=[ob.matrix_world @ Vector((dx,dy,.0027)) for dx,dy in [(0,0),(.0018,0),(-.0018,0),(0,.0018),(0,-.0018)]]
    return sum(ray_visible(p,names) for p in samples)>=3

def select_defects(rng):
    # Retry alternate camera/selection if occluded, undersized, or outside frame.
    for attempt in range(60):
        reset_defects()
        # Mild oblique top-down viewpoint keeps dense cylindrical cell shoulders visible.
        ang=rng.uniform(-math.pi/2-.11,-math.pi/2+.11);r=rng.uniform(.075,.115)
        camera_at((r*math.cos(ang),r*math.sin(ang),rng.uniform(.72,.77)))
        S.camera.data.lens=rng.uniform(45.,46.5)
        for light_obj,base in LIGHTS:light_obj.data.energy=base*rng.uniform(.84,1.16)
        chosen_cells=rng.sample(CELLS,rng.randint(2,5));chosen_bolts=rng.sample(BOLTS,rng.randint(1,3))
        # Save nominal bolt seat box before moving/hiding the bolt.
        bpy.context.view_layer.update()
        expected={b["id"]:projected_points([b["seat"],b["bolt"]]) for b in chosen_bolts}
        for c in chosen_cells:
            for ob in c["parts"]:ob.data.materials[0]=M["burn"]
        variants={}
        for b in chosen_bolts:
            ob=b["bolt"];missing=rng.random()<.45;variants[b["id"]]=missing
            b["seat"].data.materials[0]=M["corrosion"]  # corrosion confined to labeled fastener fault
            if missing:ob.hide_render=True;ob.hide_viewport=True
            else:
                ob.location.z+=rng.uniform(.0035,.0060)
                ob.rotation_euler.x=rng.choice((-1,1))*rng.uniform(.12,.23);ob.rotation_euler.y=rng.uniform(-.10,.10)
        bpy.context.view_layer.update()
        anns=[];ok=True
        for c in chosen_cells:
            box=yolo_box(projected_points(c["parts"]))
            if box is None or not thermal_visible(c):ok=False;break
            anns.append(dict(class_id=0,object_id=c["id"],module=c["module"],variant="thermal_burn",box=box))
        if not ok:continue
        for b in chosen_bolts:
            missing=variants[b["id"]]
            box=yolo_box(expected[b["id"]] if missing else projected_points([b["bolt"],b["seat"]]))
            if box is None or not bolt_visible(b,missing):ok=False;break
            anns.append(dict(class_id=1,object_id=b["id"],variant="missing_expected_seat" if missing else "loose_tilted",box=box))
        if not ok:continue
        # Exclude labels whose image boxes overlap significantly, reducing ambiguous dense labels.
        def iou(a,b):
            ax,ay,aw,ah=a;bx,by,bw,bh=b
            iw=max(0,min(ax+aw/2,bx+bw/2)-max(ax-aw/2,bx-bw/2))
            ih=max(0,min(ay+ah/2,by+bh/2)-max(ay-ah/2,by-bh/2));inter=iw*ih
            return inter/(aw*ah+bw*bh-inter) if inter else 0
        if any(iou(a["box"],b["box"])>.25 for i,a in enumerate(anns) for b in anns[i+1:]):continue
        return anns,attempt+1
    reset_defects();raise RuntimeError("Could not find an unoccluded valid defect sample in 60 attempts.")

def assert_structure():
    assert len(CELLS)==96 and len(BOLTS)==32
    assert [sum(c["module"]==m for c in CELLS) for m in range(1,5)]==[24]*4
    points=[Vector((*c["xy"],0)) for c in CELLS]
    assert min((p-q).length for i,p in enumerate(points) for q in points[i+1:])>.021
    assert all(abs(c["parts"][0].dimensions.x-.021)<1e-6 and abs(c["parts"][0].dimensions.z-.070)<1e-6 for c in CELLS)
    assert S.render.resolution_x==640 and S.render.resolution_y==640 and S.cycles.samples==32
    return {"cells":96,"submodules":[24]*4,"bolts":32,"minimum_cell_pitch_m":min((p-q).length for i,p in enumerate(points) for q in points[i+1:]),"sample_resolution":[640,640],"samples":32}

def output_root(output_dir):
    raw=os.fspath(output_dir)
    if os.name!="nt" and len(raw)>2 and raw[1]==":":
        if raw.replace("\\","/").rstrip("/")=="C:/EV_Battery_Dataset":raw=default_output()
        else:raise ValueError("Windows drive path is not valid on this operating system")
    return Path(os.path.abspath(os.path.expanduser(raw)))

def publish_exclusive(temp_path,target):
    # Atomic new-name publication without overwriting any existing file (same filesystem).
    os.link(temp_path,target);os.unlink(temp_path)

def render_pair(root,index,anns):
    name=f"battery_{index:06d}";image=root/"images"/(name+".png");label=root/"labels"/(name+".txt")
    if image.exists() or label.exists():raise FileExistsError(f"Refusing overwrite: {name}")
    # mkstemp reserves own files in destination dirs, then Blender writes the PNG.
    fd,tmp_image=tempfile.mkstemp(prefix=".battery_",suffix=".png",dir=image.parent);os.close(fd)
    fd,tmp_label=tempfile.mkstemp(prefix=".battery_",suffix=".txt",dir=label.parent);os.close(fd)
    created_img=False
    try:
        S.render.filepath=tmp_image
        for render_attempt in range(3):
            try:
                bpy.ops.render.render(write_still=True,scene=S.name)
                break
            except RuntimeError as e:
                if S.cycles.device=="GPU":
                    # Actual detected GPU can fail on driver/memory at render.
                    S.cycles.device="CPU"
                    try:S.cycles.denoiser="OPENIMAGEDENOISE"
                    except (TypeError,ValueError):S.cycles.use_denoising=False
                    DEVICE_INFO.update(selected="CPU",reason=f"OptiX render failed; CPU fallback: {e}",device_names=[],denoising_enabled=bool(S.cycles.use_denoising))
                    continue
                # Some distro Blender builds omit OIDN. Never claim denoising if disabled.
                msg=str(e).lower()
                if S.cycles.use_denoising and any(k in msg for k in ("denois","oidn","openimage")):
                    S.cycles.use_denoising=False;DEVICE_INFO.update(denoising_enabled=False,denoising_fallback_reason=str(e))
                    continue
                raise
        else:raise RuntimeError("Render failed after bounded GPU/denoiser fallback attempts")
        with open(tmp_image,"rb") as file:
            if file.read(8)!=b"\x89PNG\r\n\x1a\n":raise RuntimeError("Expected valid PNG signature")
        with open(tmp_label,"w",encoding="ascii",newline="\n") as f:
            for ann in anns:
                f.write(str(ann["class_id"])+" "+" ".join(f"{v:.7f}" for v in ann["box"])+"\n")
        publish_exclusive(tmp_image,image);created_img=True
        publish_exclusive(tmp_label,label)
    except Exception:
        if created_img and not label.exists():image.unlink(missing_ok=True)
        raise
    finally:
        for temp in (tmp_image,tmp_label):
            if os.path.exists(temp):os.unlink(temp)
    return image,label

def generate_dataset(num_images=50, output_dir="C:/EV_Battery_Dataset", seed=SEED, validate_only=False):
    """Generate paired PNG/TXT files. Existing names are never overwritten."""
    if not isinstance(num_images,int) or num_images<1:raise ValueError("num_images must be a positive integer")
    if S is None:build_scene()
    root=output_root(output_dir)
    rng=random.Random(seed)
    structure=assert_structure()
    names=[f"battery_{i:06d}" for i in range(num_images)]
    if not validate_only:
        for d in ("images","labels"):(root/d).mkdir(parents=True,exist_ok=True)
        for n in names:
            if (root/"images"/(n+".png")).exists() or (root/"labels"/(n+".txt")).exists():raise FileExistsError(f"Refusing existing output {n}; choose a fresh directory")
        for f in ("dataset_manifest.json","class_names.json"):
            if (root/f).exists():raise FileExistsError(f"Refusing existing metadata {f}; choose a fresh directory")
        # Reserve class list as ownership marker, no overwrite.
        with open(root/"class_names.json","x",encoding="utf8") as f:json.dump(dict(enumerate(CLASSES)),f,indent=2)
    rows=[]
    try:
        for i in range(num_images):
            anns,attempt=select_defects(rng)
            n0=sum(a["class_id"]==0 for a in anns);n1=sum(a["class_id"]==1 for a in anns)
            assert 2<=n0<=5 and 1<=n1<=3
            for a in anns:
                x,y,w,h=a["box"]
                assert min(x-w/2,y-h/2,w,h)>=0 and max(x+w/2,y+h/2)<=1
            image=label=None
            if not validate_only:image,label=render_pair(root,i,anns)
            rows.append(dict(index=i,attempts=attempt,image=str(image.relative_to(root)) if image else None,label=str(label.relative_to(root)) if label else None,camera_location=list(S.camera.location),camera_rotation=list(S.camera.rotation_euler),lens_mm=S.camera.data.lens,lights_w=[l.data.energy for l,_ in LIGHTS],annotations=anns))
            print(f"DATASET {i+1}/{num_images}: {n0} thermal, {n1} fastener, attempts {attempt}")
    finally:reset_defects()
    report=dict(scope="Synthetic geometry, not camera or real-world detector validation",seed=seed,validate_only=validate_only,structure=structure,device=DEVICE_INFO.copy(),classes=CLASSES,missing_convention="Class 1 missing_expected_seat: expected nominal bolt/visible seat region, never a claim of visible missing bolt",samples=rows)
    if not validate_only:
        with open(root/"dataset_manifest.json","x",encoding="utf8") as f:json.dump(report,f,indent=2)
    return report

def main():
    # Blender's own arguments are not parsed; only script arguments after --.
    argv=sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else []
    p=argparse.ArgumentParser();p.add_argument("--num-images",type=int,default=5);p.add_argument("--output-dir",default=default_output());p.add_argument("--seed",type=int,default=SEED);p.add_argument("--validate-only",action="store_true");p.add_argument("--save-scene",default="");args=p.parse_args(argv)
    build_scene()
    report=generate_dataset(args.num_images,args.output_dir,args.seed,args.validate_only)
    if args.save_scene:
        dest=Path(os.path.abspath(args.save_scene))
        if dest.exists():raise FileExistsError(f"Refusing scene overwrite: {dest}")
        dest.parent.mkdir(parents=True,exist_ok=True)
        # Embed the exact script for self-contained editing/re-execution.
        source_path=globals().get("__file__")
        if source_path and os.path.isfile(source_path):
            existing=bpy.data.texts.get("EV_Battery_YOLOv8.py")
            if existing is None:bpy.data.texts.load(source_path)
        bpy.ops.wm.save_as_mainfile(filepath=str(dest),compress=True)
    print("EV_DATASET_QA "+json.dumps({"structure":report["structure"],"seed":report["seed"],"device":report["device"],"validate_only":report["validate_only"],"count":len(report["samples"]),"samples":[{"index":r["index"],"attempts":r["attempts"],"annotations":r["annotations"]} for r in report["samples"]]}))

if __name__=="__main__":main()
