import json
import shutil
import subprocess
import tempfile
from pathlib import Path
from config import ASSETS_DIR, STORYBOARD_PATH, SHOTS_DIR, RENDERS_DIR, EXPORTS_DIR

TARGET_W = 1280
TARGET_H = 720
TARGET_FPS = 24
OUT_FILE = EXPORTS_DIR / "final_video.mp4"


def find_scene_clip(sc: dict):
    sid = int(sc["scene_id"])
    shot_type = sc.get("shot_type", "2.5d_parallax")

    blender_clip = RENDERS_DIR / f"scene_{sid:03d}_25d.mp4"
    wan_candidates = [
        SHOTS_DIR / f"shot_{sid:03d}" / "wan_motion.mp4",
        SHOTS_DIR / f"scene_{sid:03d}.mp4",
    ]

    candidates = (
        wan_candidates + [blender_clip]
        if shot_type == "hero_clip"
        else [blender_clip] + wan_candidates
    )
    for p in candidates:
        if p.exists():
            return p
    return None


def find_audio_file(stem: str):
    audio_dir = ASSETS_DIR / "audio"
    for ext in (".wav", ".mp3", ".m4a", ".ogg"):
        p = audio_dir / f"{stem}{ext}"
        if p.exists():
            return p
    return None


def run_cmd(cmd: list):
    subprocess.run(cmd, check=True)


def normalize_clip(src: Path, dst: Path):
    """Blender aur Wan 2.2 clips ko same res/fps/codec par laata hai taaki concat crash na ho."""
    vf = (
        f"scale={TARGET_W}:{TARGET_H}:force_original_aspect_ratio=decrease,"
        f"pad={TARGET_W}:{TARGET_H}:(ow-iw)/2:(oh-ih)/2,"
        f"fps={TARGET_FPS}"
    )
    cmd = [
        "ffmpeg", "-y", "-i", str(src),
        "-vf", vf,
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20",
        "-an",
        str(dst),
    ]
    run_cmd(cmd)


def main():
    if not shutil.which("ffmpeg"):
        raise RuntimeError("ffmpeg installed nahi hai! Install karo: apt-get install -y ffmpeg")
    if not STORYBOARD_PATH.exists():
        raise FileNotFoundError(f"storyboard.json nahi mila: {STORYBOARD_PATH}")

    sb = json.loads(STORYBOARD_PATH.read_text(encoding="utf-8"))
    scenes = sorted(sb.get("scenes", []), key=lambda s: int(s["scene_id"]))

    EXPORTS_DIR.mkdir(parents=True, exist_ok=True)
    clip_pairs = []
    for sc in scenes:
        clip = find_scene_clip(sc)
        if clip:
            clip_pairs.append((sc["scene_id"], clip))
        else:
            print(f"SKIP Scene {sc['scene_id']}: koi clip nahi mili")

    if not clip_pairs:
        raise FileNotFoundError("Merge karne ke liye koi bhi clip nahi mili (renders/ ya shots/ check karo).")

    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        norm_paths = []

        for sid, src in clip_pairs:
            dst = tmp_dir / f"norm_{int(sid):03d}.mp4"
            print(f"Normalizing Scene {sid}: {src.name}")
            normalize_clip(src, dst)
            norm_paths.append(dst)

        concat_list = tmp_dir / "concat_list.txt"
        concat_list.write_text(
            "\n".join(f"file '{p.as_posix()}'" for p in norm_paths),
            encoding="utf-8",
        )

        visual_only = tmp_dir / "visual_only.mp4"
        run_cmd([
            "ffmpeg", "-y", "-f", "concat", "-safe", "0",
            "-i", str(concat_list),
            "-c", "copy",
            str(visual_only),
        ])

        vo = find_audio_file("voiceover")
        bgm = find_audio_file("bgm")

        if vo and bgm:
            print(f"Mixing voiceover ({vo.name}) + BGM ({bgm.name}) ...")
            run_cmd([
                "ffmpeg", "-y",
                "-i", str(visual_only),
                "-i", str(vo),
                "-stream_loop", "-1", "-i", str(bgm),
                "-filter_complex",
                "[1:a]volume=1.0[vo];[2:a]volume=0.18[bgm];"
                "[vo][bgm]amix=inputs=2:duration=first:dropout_transition=2[aout]",
                "-map", "0:v", "-map", "[aout]",
                "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                "-shortest",
                str(OUT_FILE),
            ])
        elif vo:
            print(f"Adding voiceover ({vo.name}) ...")
            run_cmd([
                "ffmpeg", "-y",
                "-i", str(visual_only),
                "-i", str(vo),
                "-map", "0:v", "-map", "1:a",
                "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                "-shortest",
                str(OUT_FILE),
            ])
        elif bgm:
            print(f"Adding BGM ({bgm.name}) ...")
            run_cmd([
                "ffmpeg", "-y",
                "-i", str(visual_only),
                "-stream_loop", "-1", "-i", str(bgm),
                "-filter_complex", "[1:a]volume=0.22[aout]",
                "-map", "0:v", "-map", "[aout]",
                "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                "-shortest",
                str(OUT_FILE),
            ])
        else:
            print("Koi audio file nahi mili (assets/audio/voiceover.* ya bgm.*) -> silent video export.")
            shutil.copy2(visual_only, OUT_FILE)

    print(f"\nFinal video ready: {OUT_FILE}")


if __name__ == "__main__":
    main()