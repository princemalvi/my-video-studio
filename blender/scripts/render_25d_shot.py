import bpy
import json
import math
import random
import sys
from pathlib import Path

# Project root auto-detect (blender/scripts/render_25d_shot.py -> 2 level upar)
BASE_DIR = Path(__file__).resolve().parents[2]
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from config import ASSETS_DIR, STORYBOARD_PATH, RENDERS_DIR, DEFAULT_MOOD, MOOD_PALETTE

FPS = 24
DEFAULT_DURATION_SEC = 3  # 72 frames (fast & crisp; storyboard/CLI se override kar sakte ho)
RES_X = 1280
RES_Y = 720
USE_ENGINE = "CYCLES"


def parse_cli_args():
    """Optional CLI args: -- --scene 1 --duration 5"""
    target_scene = None
    duration_override = None
    if "--" not in sys.argv:
        return target_scene, duration_override
    args = sys.argv[sys.argv.index("--") + 1:]
    if "--scene" in args:
        idx = args.index("--scene")
        if idx + 1 < len(args):
            target_scene = int(args[idx + 1])
    if "--duration" in args:
        idx = args.index("--duration")
        if idx + 1 < len(args):
            duration_override = float(args[idx + 1])
    return target_scene, duration_override


def clear_scene():
    """read_factory_settings() Blender 5.x mein kuch runtime codecs chhupa sakta hai, isliye safe clear."""
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    for block_collection in (
        bpy.data.meshes,
        bpy.data.materials,
        bpy.data.cameras,
        bpy.data.lights,
        bpy.data.images,
    ):
        for block in list(block_collection):
            if block.users == 0:
                block_collection.remove(block)


def find_asset_file(category: str, asset_id: str, prefer_cutout: bool = False):
    folder = ASSETS_DIR / category
    exts = (".png", ".jpg", ".jpeg", ".webp")
    if prefer_cutout:
        cutout = folder / f"{asset_id}_cutout.png"
        if cutout.exists():
            return cutout
    for ext in exts:
        p = folder / f"{asset_id}{ext}"
        if p.exists():
            return p
    return None


def configure_render_engine(scene):
    available = [e.identifier for e in scene.render.bl_rna.properties["engine"].enum_items]
    if USE_ENGINE == "EEVEE":
        if "BLENDER_EEVEE" in available:
            scene.render.engine = "BLENDER_EEVEE"
            return
        if "BLENDER_EEVEE_NEXT" in available:
            scene.render.engine = "BLENDER_EEVEE_NEXT"
            return

    scene.render.engine = "CYCLES"
    scene.cycles.samples = 4
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.max_bounces = 2
    scene.cycles.diffuse_bounces = 1
    scene.cycles.glossy_bounces = 1
    scene.cycles.transmission_bounces = 1
    scene.cycles.transparent_max_bounces = 4  # Alpha cutouts ke liye zaroori

    try:
        prefs = bpy.context.preferences.addons["cycles"].preferences
        selected_backend = None
        for backend in ("OPTIX", "CUDA"):
            try:
                prefs.compute_device_type = backend
                if hasattr(prefs, "refresh_devices"):
                    prefs.refresh_devices()
                else:
                    prefs.get_devices()
                gpu_devs = [d for d in prefs.devices if d.type == backend]
                if gpu_devs:
                    for d in prefs.devices:
                        d.use = (d.type == backend)
                    selected_backend = backend
                    break
            except Exception:
                continue

        if selected_backend:
            scene.cycles.device = "GPU"
            has_optix_weights = Path("/usr/share/nvidia/nvoptix.bin").exists()
            if selected_backend == "OPTIX" and has_optix_weights:
                scene.cycles.use_denoising = True
                scene.cycles.denoiser = "OPTIX"
                scene.cycles.samples = 4
            else:
                scene.cycles.use_denoising = False
                scene.cycles.samples = 8
            print(f"Cycles GPU active: {selected_backend} | denoise={scene.cycles.use_denoising} | samples={scene.cycles.samples}")
        else:
            scene.cycles.device = "CPU"
            scene.cycles.use_denoising = False
            print("WARNING: Koi CUDA/OPTIX GPU nahi mila -> CPU fallback (slow hoga).")
    except Exception as e:
        scene.cycles.device = "CPU"
        scene.cycles.use_denoising = False
        print(f"WARNING: GPU setup error ({e}) -> CPU fallback.")


def setup_world(scene, mood: dict):
    world = scene.world or bpy.data.worlds.new("DynamicWorld")
    scene.world = world
    if not world.use_nodes:
        world.use_nodes = True
    bg = next((n for n in world.node_tree.nodes if n.type == "BACKGROUND"), None)
    if bg:
        bg.inputs[0].default_value = mood["world_color"]
        bg.inputs[1].default_value = mood["world_strength"]


def add_image_plane(name, filepath: Path, location, width: float, use_alpha: bool, emission_strength: float):
    img = bpy.data.images.load(str(filepath), check_existing=True)
    aspect = img.size[0] / max(img.size[1], 1)
    height = width / aspect

    bpy.ops.mesh.primitive_plane_add(size=1, location=location, rotation=(math.radians(90), 0, 0))
    obj = bpy.context.active_object
    obj.name = name
    obj.scale = (width, height, 1.0)

    mat = bpy.data.materials.new(name=f"Mat_{name}")
    if not mat.use_nodes:
        mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = img
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Roughness"].default_value = 1.0
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.0
    if "Emission Strength" in bsdf.inputs:
        bsdf.inputs["Emission Strength"].default_value = emission_strength
    out = nt.nodes.new("ShaderNodeOutputMaterial")

    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    if "Emission Color" in bsdf.inputs:
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Emission Color"])
    if use_alpha:
        nt.links.new(tex.outputs["Alpha"], bsdf.inputs["Alpha"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    obj.data.materials.append(mat)
    return obj


def animate_camera(cam, move: str, total_frames: int):
    start_loc = (0.0, -6.8, 0.0)
    if move == "slow_zoom_in":
        cam.location = start_loc
        cam.keyframe_insert(data_path="location", frame=1)
        cam.location = (0.12, -4.7, 0.05)
        cam.keyframe_insert(data_path="location", frame=total_frames)
    elif move == "slow_pan_left":
        cam.location = (1.2, -5.8, 0.0)
        cam.keyframe_insert(data_path="location", frame=1)
        cam.location = (-1.2, -5.8, 0.0)
        cam.keyframe_insert(data_path="location", frame=total_frames)
    elif move == "slow_pan_right":
        cam.location = (-1.2, -5.8, 0.0)
        cam.keyframe_insert(data_path="location", frame=1)
        cam.location = (1.2, -5.8, 0.0)
        cam.keyframe_insert(data_path="location", frame=total_frames)
    elif move == "handheld_shake":
        rng = random.Random(42)
        for f in range(1, total_frames + 1, 6):
            cam.location = (
                rng.uniform(-0.14, 0.14),
                -5.6 + rng.uniform(-0.1, 0.1),
                rng.uniform(-0.1, 0.1),
            )
            cam.keyframe_insert(data_path="location", frame=f)
    else:
        cam.location = (0.0, -6.0, 0.0)


def render_scene(sc: dict, duration_override=None):
    sid = int(sc["scene_id"])
    mood_key = sc.get("mood", "")
    mood = MOOD_PALETTE.get(mood_key, DEFAULT_MOOD)
    duration = float(duration_override or sc.get("duration_sec", DEFAULT_DURATION_SEC))
    total_frames = max(1, int(FPS * duration))

    clear_scene()
    scene = bpy.context.scene
    scene.frame_start = 1
    scene.frame_end = total_frames
    scene.render.fps = FPS
    scene.render.resolution_x = RES_X
    scene.render.resolution_y = RES_Y
    scene.render.resolution_percentage = 100

    configure_render_engine(scene)
    setup_world(scene, mood)

    bg_id = sc.get("location_id")
    if bg_id:
        bg_file = find_asset_file("locations", bg_id, prefer_cutout=False)
        if bg_file:
            add_image_plane("BG", bg_file, (0.0, 8.0, 0.0), width=16.5, use_alpha=False, emission_strength=0.6)
        else:
            print(f"  [Scene {sid}] Missing location: {bg_id}")

    char_ids = sc.get("character_ids", [])
    n_chars = len(char_ids)
    for idx, cid in enumerate(char_ids):
        c_file = find_asset_file("characters", cid, prefer_cutout=True)
        if c_file:
            offset_x = (idx - (n_chars - 1) / 2.0) * 2.6 if n_chars > 1 else 0.0
            use_alpha = c_file.stem.endswith("_cutout")
            add_image_plane(f"Char_{cid}", c_file, (offset_x, 2.5, -0.35), width=3.8, use_alpha=use_alpha, emission_strength=0.5)
        else:
            print(f"  [Scene {sid}] Missing character: {cid}")

    prop_ids = sc.get("prop_ids", [])
    for idx, pid in enumerate(prop_ids):
        p_file = find_asset_file("props", pid, prefer_cutout=True)
        if p_file:
            offset_x = -2.2 + idx * 4.4
            use_alpha = p_file.stem.endswith("_cutout")
            add_image_plane(f"Prop_{pid}", p_file, (offset_x, 1.4, -0.9), width=1.6, use_alpha=use_alpha, emission_strength=0.55)

    bpy.ops.object.light_add(type="POINT", location=(1.8, 0.6, 2.2))
    light = bpy.context.active_object
    light.data.color = mood["light_color"]
    base_energy = mood["light_energy"]
    if mood.get("flicker"):
        for f in range(1, total_frames + 1, 8):
            light.data.energy = base_energy if (f % 32 != 9) else base_energy * 0.25
            light.data.keyframe_insert(data_path="energy", frame=f)
    else:
        light.data.energy = base_energy

    bpy.ops.object.camera_add(location=(0.0, -6.8, 0.0), rotation=(math.radians(90), 0, 0))
    cam = bpy.context.active_object
    cam.data.lens = 35.0
    scene.camera = cam
    animate_camera(cam, sc.get("camera_move", "slow_zoom_in"), total_frames)

    RENDERS_DIR.mkdir(parents=True, exist_ok=True)
    out_video = RENDERS_DIR / f"scene_{sid:03d}_25d.mp4"
    img_settings = scene.render.image_settings
    if hasattr(img_settings, "media_type"):
        img_settings.media_type = "VIDEO"
    img_settings.file_format = "FFMPEG"
    scene.render.ffmpeg.format = "MPEG4"
    scene.render.ffmpeg.codec = "H264"
    scene.render.ffmpeg.constant_rate_factor = "MEDIUM"
    scene.render.filepath = str(out_video)

    print(f"Rendering Scene {sid} [{mood_key}] ({sc.get('camera_move')}, {total_frames} frames) -> {out_video.name}")
    bpy.ops.render.render(animation=True)
    print(f"  Done: {out_video}")


def main():
    if not STORYBOARD_PATH.exists():
        raise FileNotFoundError(f"storyboard.json nahi mila: {STORYBOARD_PATH}. Pehle step1_analyze.py chalao.")

    sb = json.loads(STORYBOARD_PATH.read_text(encoding="utf-8"))
    target_scene, duration_override = parse_cli_args()

    scenes = sb.get("scenes", [])
    rendered = 0
    for sc in scenes:
        sid = int(sc["scene_id"])
        if target_scene is not None and sid != target_scene:
            continue
        if target_scene is None and sc.get("shot_type") != "2.5d_parallax":
            print(f"Skip Scene {sid} (shot_type={sc.get('shot_type')} -> Wan 2.2 hero clip)")
            continue
        render_scene(sc, duration_override=duration_override)
        rendered += 1

    print(f"\nFinished! Total rendered 2.5D scenes: {rendered}")


if __name__ == "__main__":
    main()