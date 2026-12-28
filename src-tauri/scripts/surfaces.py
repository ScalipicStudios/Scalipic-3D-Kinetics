import json

# __MATERIALS__

WANTED = json.loads(r'''__INPUT__''')
missing = [n for n in WANTED["objects"] if n not in bpy.data.objects]
if missing:
    raise ValueError(f"There is no object {', '.join(missing)}. There is: {', '.join(o.name for o in bpy.context.scene.objects)}")
label = str(WANTED.get("name") or WANTED["surface"])
old = bpy.data.materials.get(label)
new = surface(
    label, WANTED["surface"], WANTED.get("color"), min(max(float(WANTED.get("wear", 0.35)), 0), 1), min(max(float(WANTED.get("dirt", 0.35)), 0), 1),
    WANTED.get("roughness"), min(max(float(WANTED.get("scale", 1)), 0.05), 50), str(WANTED.get("grain", "z")).lower(),
)
if old:
    # The same name again means a better version of it, everywhere.
    old.user_remap(new)
    bpy.data.materials.remove(old)
    new.name = label
bpy.context.view_layer.update()
only = WANTED.get("slot")
for name in WANTED["objects"]:
    thing = bpy.data.objects[name]
    if not hasattr(thing.data, "materials"):
        continue
    if only is not None and int(only) < len(thing.data.materials):
        thing.data.materials[int(only)] = new
    elif only is not None:
        thing.data.materials.append(new)
    else:
        thing.data.materials.clear()
        thing.data.materials.append(new)
    if thing.type == "MESH":
        fit_edges(thing)
print("KINETICS " + json.dumps({"material": new.name, "slots": {n: [m.name if m else None for m in bpy.data.objects[n].data.materials] for n in WANTED["objects"] if hasattr(bpy.data.objects[n].data, "materials")}}))
