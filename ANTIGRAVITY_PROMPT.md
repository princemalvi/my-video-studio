# Antigravity Master Build Prompt — `my-video-studio`

You are a senior Python & AI video pipeline engineer. Build (or verify and upgrade) the complete `my-video-studio` repository inside the currently open workspace folder.

## Hard Requirements (DO NOT BREAK)
1. **No Google Drive dependency.** Resolve all paths dynamically from repository root using `Path(__file__).resolve().parent` so it runs identically on Google Colab, local PC, and RunPod.
2. **Genre-agnostic Auto-Hybrid Mode.** Do NOT lock the pipeline to horror only. Default `ACTIVE_STYLE_MODE = "auto"`: the LLM analyzes each script, detects all mixed genres (horror, mystery, fiction, mythology, sci-fi, kids, drama), outputs a cohesive `global_visual_style`, and assigns **per-scene `mood` & lighting** inside `output/storyboard.json`.
3. **Phase A Human Review Checkpoint.**
   - `step1_analyze.py`: scans `assets/` (ignoring `*_cutout` files and dotfiles), writes `assets/assets_index.json`, calls an OpenAI-compatible LLM endpoint (default Gemini: `https://generativelanguage.googleapis.com/v1beta/openai/`, model `gemini-3.8-flash`, reading `GEMINI_API_KEY` from env / `.env` / `google.colab.userdata`), writes `output/storyboard.json` and `output/missing_assets.json` (deduplicated and excluding existing asset IDs).
   - `step2_generate.py`: loads `workflows/image_api.json` (ComfyUI API format), validates `COMFY_NODES` keys exist with clear error messages, checks ComfyUI `/system_stats`, skips assets already present in `assets/` or `output/review_queue/`, queues only missing assets with `BASE_QUALITY_STYLE` + `global_visual_style` + asset prompt, appends plain dark-green background hint if `needs_bg_removal` is true, handles `seed` vs `noise_seed`, and saves PNGs to `output/review_queue/<category>/<id>.png`.
   - `step3_approve.py`: moves approved files from `output/review_queue/<category>/` to `assets/<category>/` (ignoring `.gitkeep`/dotfiles), generates transparent `*_cutout.png` via `rembg` (with graceful fallback if missing) for `characters` and `props`, and refreshes `assets/assets_index.json`.
4. **Blender 4.x & 5.2+ LTS Safe Headless Renderer (`blender/scripts/render_25d_shot.py`).**
   - Do NOT use `apt-get install blender` instructions anywhere. Target official portable Blender 5.2 LTS (`download.blender.org/release/Blender5.2/`).
   - Do NOT use `bpy.ops.wm.read_factory_settings(use_empty=True)` (clear objects/orphan data blocks manually instead).
   - Use **Cycles GPU (`CUDA` with denoising and CPU fallback)** as the default headless Colab render engine; dynamically check `scene.render.bl_rna.properties["engine"].enum_items` if `EEVEE` is enabled (`BLENDER_EEVEE` in 5.x vs `BLENDER_EEVEE_NEXT` in 4.2–4.5).
   - Always guard `if hasattr(img_settings, "media_type"): img_settings.media_type = "VIDEO"` BEFORE setting `img_settings.file_format = "FFMPEG"`.
   - Load background, character cutouts (prefer `*_cutout.png`), and props on layered Z-depth planes, apply per-scene `MOOD_PALETTE` lighting (+ flicker only when `mood["flicker"]` is True), animate camera (`slow_zoom_in`, `slow_pan_left`, `slow_pan_right`, `handheld_shake`, `static`), and support `-- --scene <ID>` CLI override.
5. **FFmpeg Final Assembler (`assemble_video.py`).**
   - Read `output/storyboard.json` sorted by `scene_id`.
   - Pick Wan 2.2 hero clips (`shots/shot_XXX/wan_motion.mp4` or `shots/scene_XXX.mp4`) vs Blender renders (`renders/scene_XXX_25d.mp4`) according to `shot_type` with safe fallback.
   - Normalize every clip to uniform `1280x720`, `24 fps`, `libx264`, `yuv420p` inside a temp directory before concat.
   - Automatically mix `assets/audio/voiceover.*` and/or looped `assets/audio/bgm.*` when present; otherwise export silent video to `exports/final_video.mp4`.
6. **Correct Upstream References in Docs (`README.md`, `HOW_TO_USE.md`).**
   - ComfyUI repo: `https://github.com/Comfy-Org/ComfyUI.git`
   - Wan 2.2 5B TI2V weights (local `/content/ComfyUI/models/`):
     - `Comfy-Org/Wan_2.2_ComfyUI_Repackaged`: `wan2.2_ti2v_5B_fp16.safetensors` -> `diffusion_models/`, `wan2.2_vae.safetensors` -> `vae/`
     - `Comfy-Org/Wan_2.1_ComfyUI_repackaged`: `umt5_xxl_fp8_e4m3fn_scaled.safetensors` -> `text_encoders/`
   - Include non-blocking Cloudflare Quick Tunnel (`cloudflared`) instructions with privacy warning.

## Repository Structure to Create/Verify
- `.gitignore` (ignore `.env`, `models/`, `*.safetensors`, `*.ckpt`, `*.gguf`, `*.mp4`, `*.webm`, `*.wav`, `*.mp3`, `*.blend`, media inside `assets/`/`output/review_queue/`/`shots/`/`renders/`/`exports/`, keeping `.gitkeep`)
- `requirements.txt` (`openai`, `requests`, `Pillow`, `python-dotenv`; keep `rembg` commented with GPU/CPU note)
- `extra_model_paths.yaml` (commented optional local override)
- `config.py`
- `step1_analyze.py`
- `step2_generate.py`
- `step3_approve.py`
- `blender/scripts/render_25d_shot.py`
- `assemble_video.py`
- `scripts/sample_script.txt` (multi-mood mix: fiction + mystery + sci-fi + horror)
- `README.md`
- `HOW_TO_USE.md`
- `.gitkeep` inside empty directories: `blender/projects/`, `workflows/`, `assets/{characters,locations,props,animations,audio}/`, `output/review_queue/{characters,locations,props}/`, `shots/`, `renders/`, `exports/`

## Verification Before Finishing
1. Run Python syntax check (`python -m py_compile config.py step1_analyze.py step2_generate.py step3_approve.py assemble_video.py blender/scripts/render_25d_shot.py`) and fix any syntax error.
2. Verify `git status` shows no secrets, models, or stray temporary files.
3. Give a concise summary of files created/updated and any optional next upgrades (e.g., automated Wan 2.2 API trigger `step4_animate.py` or TTS voiceover generator).