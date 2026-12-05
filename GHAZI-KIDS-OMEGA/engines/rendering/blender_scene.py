"""Blender 4.x benchmark scene: 3D Nuri (bible palette) hopping with squash & stretch, toon-ish look.

blender -b --factory-startup -P engines/rendering/blender_scene.py -- <out_dir> <engine EEVEE|CYCLES> <seconds> <samples>
Writes PNG frames to <out_dir>/frames and scene.blend (editable project).
"""
import math
import sys

import bpy

argv = sys.argv[sys.argv.index("--") + 1:]
OUT, ENGINE, SECS, SAMPLES = argv[0], argv[1], float(argv[2]), int(argv[3])
FPS = 30


def hexrgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)) + (1,)


def mat(name, color, rough=0.6):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = hexrgb(color)
    b.inputs["Roughness"].default_value = rough
    return m


bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.resolution_x, sc.render.resolution_y, sc.render.fps = 1080, 1920, FPS
sc.frame_start, sc.frame_end = 1, int(SECS * FPS)
sc.render.engine = "BLENDER_EEVEE" if ENGINE == "EEVEE" else "CYCLES"
if ENGINE == "CYCLES":
    sc.cycles.device = "CPU"
    sc.cycles.samples = SAMPLES
    sc.cycles.use_denoising = False  # Ubuntu build lacks OpenImageDenoise
sc.render.use_freestyle = False  # Freestyle crashes headless here (no lineset in empty factory scene)
sc.view_settings.view_transform = "Standard"
sc.render.image_settings.file_format = "PNG"
sc.render.filepath = f"{OUT}/frames/f_"

world = bpy.data.worlds.new("w")
world.use_nodes = True
world.node_tree.nodes["Background"].inputs[0].default_value = hexrgb("#BFE6FF")
world.node_tree.nodes["Background"].inputs[1].default_value = 0.9
sc.world = world

P = {"body": "#2EC4B6", "outline": "#1A8F84", "screen": "#FFF8E7", "accent": "#FF9F1C", "bulb": "#FFD23F", "ink": "#2B2D42"}
# ground
bpy.ops.mesh.primitive_plane_add(size=30, location=(0, 0, 0))
bpy.context.object.data.materials.append(mat("ground", "#76C062", 0.9))
bpy.ops.mesh.primitive_uv_sphere_add(radius=6, location=(4, 14, -3))
bpy.context.object.data.materials.append(mat("hill", "#8CD178", 0.9))

# character root (empty) -> squash & stretch on the body via scale, keeping volume
bpy.ops.object.empty_add(location=(0, 0, 0))
root = bpy.context.object
root.name = "NuriRoot"
bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 1.25))
body = bpy.context.object
body.scale = (1.4, 1.0, 1.8)
bev = body.modifiers.new("bevel", "BEVEL")
bev.width, bev.segments = 0.38, 8
body.data.materials.append(mat("body", P["body"], 0.45))
bpy.ops.object.shade_smooth()
body.parent = root
# screen face
bpy.ops.mesh.primitive_cube_add(size=1, location=(0, -0.52, 1.6))
scr = bpy.context.object
scr.scale = (1.05, 0.05, 0.85)
scr.modifiers.new("b", "BEVEL").width = 0.18
scr.data.materials.append(mat("screen", P["screen"], 0.3))
scr.parent = body
eyes = []
for x in (-0.22, 0.22):
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.11, location=(x, -0.58, 1.7))
    e = bpy.context.object
    e.scale = (0.8, 0.4, 1.0)
    e.data.materials.append(mat("ink", P["ink"], 0.2))
    e.parent = body
    eyes.append(e)
bpy.ops.mesh.primitive_torus_add(major_radius=0.14, minor_radius=0.03, location=(0, -0.58, 1.42), rotation=(math.pi / 2, 0, 0))
mouth = bpy.context.object
mouth.scale = (1, 0.5, 1)
mouth.data.materials.append(mat("mouth", P["ink"], 0.3))
mouth.parent = body
bpy.ops.mesh.primitive_cylinder_add(radius=0.04, depth=0.5, location=(0, 0, 2.45))
ant = bpy.context.object
ant.data.materials.append(mat("outline", P["outline"]))
ant.parent = body
bpy.ops.mesh.primitive_uv_sphere_add(radius=0.16, location=(0, 0, 2.75))
bulb = bpy.context.object
bulb.data.materials.append(mat("bulb", P["bulb"], 0.2))
bulb.parent = body
for x in (-0.3, 0.3):
    bpy.ops.mesh.primitive_cylinder_add(radius=0.16, depth=0.5, location=(x, 0, 0.25))
    leg = bpy.context.object
    leg.data.materials.append(mat("leg", P["outline"]))
    leg.parent = root
for x, r in ((-0.85, 0.5), (0.85, -0.5)):
    bpy.ops.mesh.primitive_cylinder_add(radius=0.1, depth=0.8, location=(x, 0, 1.2), rotation=(0, r, 0))
    arm = bpy.context.object
    arm.data.materials.append(mat("arm", P["outline"]))
    arm.parent = body

# animation: idle -> anticipation squash -> stretch up -> land squash -> settle; blink
def key(f, z, sx, sz):
    root.location.z = z
    body.scale = (1.4 * sx, 1.0 * sx, 1.8 * sz)
    root.keyframe_insert("location", index=2, frame=f)
    body.keyframe_insert("scale", frame=f)


hop = [(1, 0, 1, 1), (18, 0, 1, 1), (24, 0, 1.12, 0.82), (34, 1.3, 0.92, 1.15), (44, 1.4, 0.98, 1.03),
       (54, 0, 1.0, 1.0), (58, 0, 1.15, 0.8), (66, 0, 0.97, 1.05), (74, 0, 1, 1), (int(SECS * FPS), 0, 1, 1)]
for f, z, sx, sz in hop:
    key(f, z, sx, sz)
for fc in list(root.animation_data.action.fcurves) + list(body.animation_data.action.fcurves):
    for kp in fc.keyframe_points:
        kp.interpolation = "BEZIER"
for e in eyes:
    for f, s in ((80, 1.0), (82, 0.1), (86, 1.0)):
        e.scale.z = s
        e.keyframe_insert("scale", index=2, frame=f)

# lights + camera (vertical framing, slight push-in)
bpy.ops.object.light_add(type="SUN", location=(3, -4, 6))
bpy.context.object.data.energy = 3.5
bpy.context.object.rotation_euler = (math.radians(50), math.radians(10), math.radians(30))
bpy.ops.object.light_add(type="AREA", location=(-3, -3, 3))
bpy.context.object.data.energy = 300
bpy.ops.object.camera_add(location=(0, -9.5, 2.2), rotation=(math.radians(86), 0, 0))
cam = bpy.context.object
cam.data.lens = 40
sc.camera = cam
cam.keyframe_insert("location", frame=1)
cam.location.y = -8.8
cam.keyframe_insert("location", frame=int(SECS * FPS))

bpy.ops.wm.save_as_mainfile(filepath=f"{OUT}/scene.blend")
bpy.ops.render.render(animation=True)
