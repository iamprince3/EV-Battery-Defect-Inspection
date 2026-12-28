import bpy,json,math
s=bpy.context.scene
cells=[o for o in s.objects if o.name.startswith("21700 Cell") and o.name.endswith(" sleeve")]
caps=[o for o in s.objects if o.name.startswith("21700 Cell") and o.name.endswith(" cap")]
bolts=[o for o in s.objects if o.name.startswith("Busbar terminal hex bolt")]
qa={}
def check(name,condition,details):
    qa[name]={"pass":bool(condition),"observed":details};assert condition,name
check("exact active working scene",s.name.startswith("EV_BATTERY_INSPECTION"),s.name)
check("96 sleeves",len(cells)==96,len(cells))
check("96 cell caps",len(caps)==96,len(caps))
check("unique IDs",len({o["cell_id"] for o in cells})==96,len({o["cell_id"] for o in cells}))
check("21700 diameter and height",all(abs(o.dimensions.x-.021)<1e-6 and abs(o.dimensions.z-.070)<1e-6 for o in cells),[list(cells[0].dimensions)])
check("module distribution",[sum(o["module_id"]==m for o in cells) for m in range(1,5)]==[24]*4,[sum(o["module_id"]==m for o in cells) for m in range(1,5)])
check("32 hex bolts",len(bolts)==32 and all(len(o.data.vertices)==12 for o in bolts),len(bolts))
check("normal restored",all(not o.hide_render and not o.hide_viewport for o in bolts) and all("THERMAL" not in o.data.materials[0].name for o in cells),True)
check("materials exist",all(bpy.data.materials.get(n) is not None for n in ["THERMAL BURN — synthetic brown soot orange","CORRODED TERMINAL — synthetic pitting","Brushed anodized aluminium","Polished copper busbar"]),True)
check("camera and lighting",s.camera is not None and len([o for o in s.objects if o.type=="LIGHT"])==3,[(o.name,o.data.type) for o in s.objects if o.type=="LIGHT"])
check("resolution and samples",s.render.resolution_x==640 and s.render.resolution_y==640 and s.cycles.samples==32,[s.render.resolution_x,s.render.resolution_y,s.cycles.samples])
print("REOPEN_QA "+json.dumps(qa))
