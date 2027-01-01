# AGENTS.md — Coding Agent Instructions for `my-video-studio`

Read this file and the `docs/` specifications **before** modifying, extending, or refactoring any code in this repository.

## Project Summary
`my-video-studio` is a **genre-agnostic, Auto-Hybrid AI 2.5D & 3D YouTube video production pipeline**. It combines:
1. **LLM Script Director** (breaks script into scenes, detects mixed genres, assigns per-scene mood/lighting, diffs against existing assets).
2. **ComfyUI** (local/Colab API + browser node UI for image asset generation and **Wan 2.2 TI2V 5B** video generation).
3. **Phase A Human Review Checkpoint** (`output/review_queue/` 2-minute approve/reject loop before moving assets to `assets/` and generating transparent cutouts via `rembg`).
4. **Blender 5.2 LTS (Headless Python `bpy`)** (layered 2.5D parallax scenes with dynamic per-scene mood lighting and camera moves).
5. **FFmpeg** (normalizes mixed Blender + Wan 2.2 clips and muxes optional voiceover/BGM into `exports/final_video.mp4`).

## Documentation Map
- `docs/ARCHITECTURE.md` — System architecture, directory layout, module responsibilities, exact JSON schemas, ComfyUI/Blender/FFmpeg contracts, current vs planned features.
- `docs/MODELS_AND_TOOLS.md` — Exact tools, LLM/image/video models, verified Hugging Face URLs, Blender/ComfyUI compatibility rules, Colab GPU VRAM matrix.
- `docs/UI_AND_WORKFLOW.md` — End-to-end execution workflow, Colab UI workflow, ComfyUI visual node UI workflow (API export + Wan 2.2 template), Phase A Review UI loop, backup/troubleshooting.
- `README.md` / `HOW_TO_USE.md` — Human quick-start and step-by-step Colab commands.
- `ANTIGRAVITY_PROMPT.md` — Original master build specification (living reference docs are `docs/*.md`).

## Non-Negotiable Rules (DO NOT VIOLATE)
1. **No Google Drive dependency.** Always derive paths from repository root via `Path(__file__).resolve().parent`. Do NOT reintroduce `/content/drive/MyDrive/...`.
2. **Do NOT lock the pipeline to a single niche/genre.** Keep `ACTIVE_STYLE_MODE = "auto"` as default. Stories can freely mix horror, mystery, fiction, mythology, sci-fi, kids, and drama inside the same video; lighting/mood must stay per-scene.
3. **Keep Phase A human review intact.** `step2_generate.py` must write to `output/review_queue/<category>/` and skip assets already in `assets/` or `review_queue/`. Only `step3_approve.py` promotes assets into `assets/` and creates `*_cutout.png`.
4. **Ignore dotfiles (`.gitkeep`) and `*_cutout` suffixes** when scanning/counting/moving asset IDs.
5. **Blender 4.x & 5.2+ LTS rules (`blender/scripts/render_25d_shot.py`):**
   - Never instruct `apt-get install blender` (Ubuntu installs outdated 3.x/4.0 builds). Use official portable Blender 5.2 LTS (`download.blender.org/release/Blender5.2/`).
   - Never use `bpy.ops.wm.read_factory_settings(use_empty=True)` (can hide codecs/addons in 5.x). Clear objects and orphan datablocks explicitly.
   - Always guard `if hasattr(img_settings, "media_type"): img_settings.media_type = "VIDEO"` **before** setting `img_settings.file_format = "FFMPEG"`.
   - Default to `CYCLES` GPU (`CUDA`) with denoising and automatic CPU fallback for headless Linux. If `EEVEE` is requested, detect `BLENDER_EEVEE` (5.x) vs `BLENDER_EEVEE_NEXT` (4.2–4.5) dynamically via `enum_items`.
6. **ComfyUI upstream URL & Wan 2.2 safety:**
   - Use `https://github.com/Comfy-Org/ComfyUI.git` (not the legacy `comfyanonymous/ComfyUI` URL).
   - Default to **Wan 2.2 TI2V 5B** for Colab compatibility; do not assume 14B models fit on a 15 GB T4 GPU.
   - Keep `rembg` commented in `requirements.txt` so GPU/CPU `onnxruntime` installation does not break across environments.
7. **Git hygiene:** Never commit `.env`, API keys, model weights (`.safetensors`, `.ckpt`, `.gguf`, `.pt`, `.bin`), or generated media (`.mp4`, `.wav`, `.mp3`, `.blend`, generated PNGs).
8. **Current vs Planned:** Do NOT assume `step4_animate.py` (automated Wan 2.2 API trigger), TTS voiceover generation, or a standalone web review dashboard already exist—check `docs/ARCHITECTURE.md` before referencing them.

## Verification Checklist After Changes
```bash
python -m py_compile config.py step1_analyze.py step2_generate.py step3_approve.py assemble_video.py blender/scripts/render_25d_shot.py
git status
```
Always confirm no secrets, large binaries, or temporary artifacts are staged.