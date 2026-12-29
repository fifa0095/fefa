"""Runs inside Blender: blender -b [file.blend] --python blender_job.py -- '<json>'"""
import json
import math
import sys

import bpy

job = json.loads(sys.argv[sys.argv.index("--") + 1])


def material(name, color, metallic=0.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value = (*color, 1)
    bsdf.inputs["Roughness"].default_value = 0.3
    bsdf.inputs["Metallic"].default_value = metallic
    return mat


def demo():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.fps = 24
    scene.frame_start, scene.frame_end = 1, round(job["seconds"] * 24)

    scene.world = bpy.data.worlds.new("World")
    scene.world.use_nodes = True
    background = next(n for n in scene.world.node_tree.nodes if n.type == "BACKGROUND")
    background.inputs["Color"].default_value = (0.25, 0.45, 0.9, 1)
    background.inputs["Strength"].default_value = 0.6

    bpy.ops.mesh.primitive_plane_add(size=60)
    bpy.context.object.data.materials.append(material("Floor", (0.08, 0.12, 0.3)))

    bpy.ops.mesh.primitive_monkey_add(size=2, location=(0, 0, 1.6))
    hero = bpy.context.object
    bpy.ops.object.shade_smooth()
    hero.data.materials.append(material("Hero", (1, 0.35, 0.05), 0.3))
    # The face points at the camera (-Y); swing left to right across the clip.
    for frame, angle in ((1, -40), (scene.frame_end, 40)):
        hero.rotation_euler.z = math.radians(angle)
        hero.keyframe_insert("rotation_euler", frame=frame)

    bpy.ops.object.light_add(type="AREA", location=(4, -5, 7))
    lamp = bpy.context.object
    lamp.data.energy, lamp.data.size = 900, 4

    bpy.ops.object.camera_add(location=(0, -8, 3))
    camera = scene.camera = bpy.context.object
    for obj in (lamp, camera):
        track = obj.constraints.new("TRACK_TO")
        track.target, track.track_axis, track.up_axis = hero, "TRACK_NEGATIVE_Z", "UP_Y"

    bpy.ops.wm.save_as_mainfile(filepath=job["output"])


def render():
    scene = bpy.context.scene
    if scene.camera is None:
        raise RuntimeError("ฉากนี้ไม่มีกล้อง (camera)")
    r = scene.render
    if job["samples"]:
        r.engine = "CYCLES"
        scene.cycles.samples = job["samples"]
    r.resolution_x, r.resolution_y, r.resolution_percentage = job["width"], job["height"], 100
    if hasattr(r.image_settings, "media_type"):  # Blender 5+
        r.image_settings.media_type = "IMAGE"
    r.image_settings.file_format = "PNG"
    r.filepath = job["frames"] + "/"
    if job["max_frames"]:
        scene.frame_end = min(scene.frame_end, scene.frame_start + job["max_frames"] - 1)
    scene.frame_step = 1
    r.use_overwrite = True
    bpy.ops.render.render(animation=True)
    with open(job["frames"] + "/info.json", "w") as f:
        json.dump({"fps": r.fps / r.fps_base, "start": scene.frame_start}, f)


{"demo": demo, "render": render}[job["action"]]()
