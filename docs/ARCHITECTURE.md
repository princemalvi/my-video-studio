# System Architecture & Data Contracts (`my-video-studio`)

## 1. High-Level Architecture

`my-video-studio` follows a **decoupled, file-contract pipeline**. Every stage communicates via predictable folders and JSON manifests so any stage can be re-run, inspected, replaced, or automated independently without breaking downstream stages.

```text
+-----------------------------------------------------------------------+
|                         scripts/sample_script.txt                     |
+-----------------------------------+-----------------------------------+
                                    |
                                    v
+-----------------------------------------------------------------------+
|  STAGE 1: Script Director & Asset Checker (step1_analyze.py)          |
|  - Scans assets/{characters,locations,props,animations}/              |
|  - Calls OpenAI-compatible LLM API (Gemini default)                   |
|  - Detects mixed genres & assigns per-scene mood/lighting             |
|  Outputs:                                                             |
|    • assets/assets_index.json                                         |
|    • output/storyboard.json                                           |
|    • output/missing_assets.json                                       |
+-----------------------------------+-----------------------------------+
                                    |
                                    v
+-----------------------------------------------------------------------+
|  STAGE 2: Missing-Asset Generator (step2_generate.py)                 |
|  - Loads ComfyUI API workflow (workflows/image_api.json)              |
|  - Validates COMFY_NODES keys against workflow                        |
|  - Calls ComfyUI HTTP API (/prompt, /history, /view)                  |
|  - Writes ONLY missing assets to output/review_queue/<category>/      |
+-----------------------------------+-----------------------------------+
                                    |
                                    v
+-----------------------------------------------------------------------+
|  CHECKPOINT: Phase A — 2-Minute Human Visual Review                   |
|  - User inspects output/review_queue/<category>/                      |
|  - Delete bad PNGs -> re-run step2_generate.py (regenerates only bad) |
+-----------------------------------+-----------------------------------+
                                    |
                                    v
+-----------------------------------------------------------------------+
|  STAGE 3: Asset Promoter & Alpha Cutout (step3_approve.py)            |
|  - Moves approved files to assets/<category>/ (skips dotfiles)        |
|  - Generates *_cutout.png via rembg for characters/ and props/        |
|  - Refreshes assets/assets_index.json                                 |
+-------------------+-----------------------------------+---------------+
                    |                                   |
        (20–25% hero_clip scenes)           (75–80% 2.5d_parallax scenes)
                    v                                   v
+-----------------------------------+   +-------------------------------+
|  STAGE 4A: Wan 2.2 TI2V 5B        |   |  STAGE 4B: Blender 5.2 LTS    |
|  (ComfyUI Browser UI / Template)  |   |  blender/scripts/             |
|  - Image-to-Video (I2V) 3–5 sec   |   |    render_25d_shot.py         |
|  - Output:                        |   |  - Layered Z-depth planes     |
|    shots/shot_XXX/wan_motion.mp4  |   |  - Per-scene MOOD_PALETTE     |
|    (reusable -> assets/animations)|   |  - Keyframed camera moves     |
|                                   |   |  - Output:                    |
|                                   |   |    renders/scene_XXX_25d.mp4  |
+-------------------+---------------+   +---------------+---------------+
                    |                                   |
                    +----------------+------------------+
                                     v
+-----------------------------------------------------------------------+
|  STAGE 5: Final Video Assembler (assemble_video.py + FFmpeg)          |
|  - Reads output/storyboard.json sorted by scene_id                    |
|  - Prefers Wan clip for hero_clip, Blender render for 2.5d_parallax   |
|  - Normalizes all clips to 1280x720, 24fps, H.264, yuv420p            |
|  - Mixes optional assets/audio/voiceover.* and looped bgm.*           |
|  Output: exports/final_video.mp4                                      |
+-----------------------------------------------------------------------+
```

## 2. Core Design Principles
- **80/20 Hybrid Rendering Rule:** Render ~75–80% atmospheric/storytelling scenes as fast 2.5D parallax layers in Blender (consistent faces, exact camera motion, low GPU cost). Reserve Wan 2.2 I2V clips (~20–25%) for close-ups, dramatic reveals, and subtle organic motion.
- **Asset Reuse First:** Never regenerate characters/locations/props that already exist in `assets/`. Maintain visual continuity across videos using the same approved PNGs and cutouts.
- **Local-First, Cloud-Ready:** Zero Google Drive coupling. Models live on fast local disk (`/content/ComfyUI/models/` on Colab). Git stores code, configs, docs, and `.gitkeep` scaffolding only.
- **Idempotent Reruns:** `step2_generate.py` skips any file already present in `assets/` or `output/review_queue/`. Deleting a single defective image and rerunning regenerates only that image with a fresh seed.

## 3. Repository Structure
```text
my-video-studio/
├── AGENTS.md                        # Coding agent guardrails & index
├── ANTIGRAVITY_PROMPT.md            # Original master build spec
├── README.md                        # Project overview
├── HOW_TO_USE.md                    # Step-by-step Colab run guide
├── .gitignore                       # Blocks secrets, models, generated media
├── requirements.txt                 # Core Python deps (rembg commented)
├── extra_model_paths.yaml           # Optional commented local ComfyUI path map
├── config.py                        # Central config, paths, MOOD_PALETTE, API/nodes
├── step1_analyze.py                 # Asset scan + LLM script analyzer
├── step2_generate.py                # ComfyUI HTTP API missing-asset generator
├── step3_approve.py                 # Queue promoter + rembg cutout + index refresh
├── assemble_video.py                # FFmpeg normalizer, concat & audio mixer
├── docs/
│   ├── ARCHITECTURE.md
│   ├── MODELS_AND_TOOLS.md
│   └── UI_AND_WORKFLOW.md
├── blender/
│   ├── scripts/render_25d_shot.py   # Headless multi-mood 2.5D parallax renderer
│   └── projects/.gitkeep
├── scripts/
│   └── sample_script.txt            # Mixed-genre test script
├── workflows/.gitkeep               # Drop exported image_api.json here
├── assets/
│   ├── characters/.gitkeep
│   ├── locations/.gitkeep
│   ├── props/.gitkeep
│   ├── animations/.gitkeep
│   └── audio/.gitkeep               # Optional voiceover.* & bgm.*
├── output/review_queue/
│   ├── characters/.gitkeep
│   ├── locations/.gitkeep
│   └── props/.gitkeep
├── shots/.gitkeep                   # shot_XXX/wan_motion.mp4 or scene_XXX.mp4
├── renders/.gitkeep                 # scene_XXX_25d.mp4
└── exports/.gitkeep                 # final_video.mp4
```

## 4. Module Responsibilities

| File | Responsibility | Inputs | Outputs |
| :--- | :--- | :--- | :--- |
| `config.py` | Central constants, auto-resolved paths, `ACTIVE_STYLE_MODE`, `BASE_QUALITY_STYLE`, `MOOD_PALETTE`, `DEFAULT_MOOD`, `get_api_key()`, `LLM_*`, `COMFYUI_URL`, `COMFY_NODES` | `.env`, env vars, Colab Secrets | Python module constants |
| `step1_analyze.py` | `scan_assets()`, `clean_json_text()`, `analyze_script()` — indexes existing assets, asks LLM for multi-mood storyboard & deduplicated missing asset list | `scripts/sample_script.txt`, `assets/*/` | `assets/assets_index.json`, `output/storyboard.json`, `output/missing_assets.json` |
| `step2_generate.py` | `validate_workflow_nodes()`, `queue_prompt()`, `wait_for_image()` — generates only missing assets via ComfyUI API | `output/missing_assets.json`, `output/storyboard.json`, `workflows/image_api.json`, ComfyUI API | `output/review_queue/<category>/<id>.png` |
| `step3_approve.py` | `make_cutout()` — moves approved non-hidden files into `assets/`, generates `*_cutout.png` for `characters`/`props`, re-indexes | `output/review_queue/*/` | `assets/<category>/*`, `*_cutout.png`, refreshed `assets/assets_index.json` |
| `blender/scripts/render_25d_shot.py` | Clears scene safely, configures Cycles GPU (or EEVEE), builds Z-depth image planes (preferring `*_cutout.png`), applies per-scene mood lighting & camera animation, supports `-- --scene <ID>` | `output/storyboard.json`, `assets/*/` | `renders/scene_XXX_25d.mp4` |
| `assemble_video.py` | Finds clip per scene based on `shot_type` with fallback, normalizes to `1280×720 24fps H.264`, concats, mixes optional `voiceover.*` + looped `bgm.*` | `output/storyboard.json`, `renders/`, `shots/`, `assets/audio/` | `exports/final_video.mp4` |

## 5. Exact JSON Data Contracts

### 5.1 `assets/assets_index.json`
```json
{
  "characters": ["aarav_curious", "shadow_double"],
  "locations": ["old_station_evening", "rainy_alley_night"],
  "props": ["rusty_key", "glowing_diary"],
  "animations": ["aarav_idle_breathing"]
}
```
*Rules:* `snake_case` stems without file extensions; `*_cutout` files and dotfiles are excluded.

### 5.2 `output/storyboard.json`
```json
{
  "title": "Short video title",
  "detected_genres": ["fiction", "mystery", "scifi", "horror"],
  "global_visual_style": "Cohesive art-style prompt anchoring all generated assets",
  "scenes": [
    {
      "scene_id": 1,
      "narration": "Exact narration line(s) for this shot",
      "shot_type": "2.5d_parallax",
      "mood": "fiction",
      "mood_note": "Warm sunset nostalgia lighting",
      "location_id": "old_station_evening",
      "character_ids": ["aarav_curious"],
      "prop_ids": [],
      "motion_prompt": "Subtle natural motion prompt for Wan 2.2 I2V",
      "camera_move": "slow_zoom_in",
      "sfx": ["distant_train", "warm_breeze"]
    }
  ],
  "missing_assets": [
    {
      "id": "old_station_evening",
      "category": "locations",
      "description": "Short description",
      "mood": "fiction",
      "needs_bg_removal": false,
      "prompt": "Detailed environment prompt with no characters"
    }
  ]
}
```
*Optional field supported by `render_25d_shot.py`:* `duration_sec` (float, defaults to `5`).  
*Valid `shot_type` values:* `"2.5d_parallax"` | `"hero_clip"`.  
*Valid `mood` keys in `MOOD_PALETTE`:* `"horror"` | `"mystery"` | `"mythology"` | `"fiction"` | `"kids"` | `"scifi"` (unknown falls back to `DEFAULT_MOOD`).  
*Valid `camera_move` values:* `"slow_zoom_in"` | `"slow_pan_left"` | `"slow_pan_right"` | `"handheld_shake"` | `"static"`.

### 5.3 `output/missing_assets.json`
Exact JSON array matching `storyboard.json["missing_assets"]`. Contains only deduplicated IDs absent from `assets_index.json`.

## 6. Runtime, API & Rendering Contracts

### 6.1 CLI Invocations
| Stage | Command | Preconditions |
| :--- | :--- | :--- |
| Analyze | `python step1_analyze.py` | `scripts/sample_script.txt` exists; `GEMINI_API_KEY` set |
| Generate | `python step2_generate.py` | `output/missing_assets.json` + `workflows/image_api.json` exist; ComfyUI running on `COMFYUI_URL` |
| Approve | `python step3_approve.py` | Reviewed PNGs inside `output/review_queue/<category>/` |
| Render (all) | `<BLENDER_BIN> -b --python blender/scripts/render_25d_shot.py` | `output/storyboard.json` exists; renders `shot_type == "2.5d_parallax"` only |
| Render (single) | `<BLENDER_BIN> -b --python blender/scripts/render_25d_shot.py -- --scene <ID>` | Renders matching `scene_id` regardless of `shot_type` |
| Assemble | `python assemble_video.py` | `ffmpeg` on `PATH`; `output/storyboard.json` exists; at least one clip in `renders/` or `shots/` |

### 6.2 ComfyUI HTTP API Contract (`step2_generate.py`)
Base URL: `COMFYUI_URL` (default `http://127.0.0.1:8188`).
1. `GET /system_stats` (`timeout=5`) — health check before queueing any job.
2. `POST /prompt` (`timeout=30`) — body `{"prompt": <workflow_dict>}`; returns `{"prompt_id": "..."}`.
   - Injects `full_prompt` into `wf[COMFY_NODES["positive_prompt"]]["inputs"]["text"]`.
   - Injects random `int` (`1..2^31-1`) into `wf[COMFY_NODES["seed"]]["inputs"]["seed"]` or `["noise_seed"]`.
   - Sets `wf[COMFY_NODES["save_image"]]["inputs"]["filename_prefix"] = f"auto_{asset_id}"`.
3. `GET /history/{prompt_id}` (`timeout=30`, polled every `2s`, max `300s`) — checks `status.status_str == "error"`, then reads `outputs.<node>.images[]` where `type == "output"`.
4. `GET /view?filename=...&subfolder=...&type=output` (`timeout=60`) — downloads PNG bytes and writes `output/review_queue/<category>/<id>.png`.
5. **Skip Rule:** Checks `(assets/<cat>/<id>.{png,jpg,jpeg,webp})` and `(output/review_queue/<cat>/<id>.{png,jpg,jpeg,webp})` before queueing.

### 6.3 Asset Naming, Depth & Mood Lighting (`render_25d_shot.py`)
- **Render Defaults:** `FPS=24`, `DEFAULT_DURATION_SEC=5`, `RES_X=1280`, `RES_Y=720`, `USE_ENGINE="CYCLES"`, `samples=16`, `use_denoising=True`, `compute_device_type="CUDA"` (auto-falls back to `CPU` if no `CUDA`/`OPTIX` device).
- **Locations:** `assets/locations/<location_id>.{png,jpg,jpeg,webp}` — plane at `(0.0, 8.0, 0.0)`, width `16.5`, `use_alpha=False`, `emission_strength=0.6`.
- **Characters:** Prefer `assets/characters/<character_id>_cutout.png` — plane at `(offset_x, 2.5, -0.35)`, width `3.8`, horizontal spacing `2.6`, `use_alpha=True` when cutout, `emission_strength=0.5`.
- **Props:** Prefer `assets/props/<prop_id>_cutout.png` — plane at `(-2.2 + idx * 4.4, 1.4, -0.9)`, width `1.6`, `use_alpha=True` when cutout, `emission_strength=0.55`.
- **Camera:** `35mm` lens, `rotation=(90°, 0°, 0°)` looking along `+Y`:
  - `slow_zoom_in`: `(0.0, -6.8, 0.0)` → `(0.12, -4.7, 0.05)`
  - `slow_pan_left`: `(1.2, -5.8, 0.0)` → `(-1.2, -5.8, 0.0)`
  - `slow_pan_right`: `(-1.2, -5.8, 0.0)` → `(1.2, -5.8, 0.0)`
  - `handheld_shake`: seeded (`Random(42)`) keyframes every `6` frames around `(±0.14, -5.6±0.1, ±0.1)`
  - `static`: fixed at `(0.0, -6.0, 0.0)`
- **Point Light:** At `(1.8, 0.6, 2.2)`. Flicker keyframes every `8` frames (`energy * 0.25` when `f % 32 == 9`) only when `mood["flicker"]` is `True`.
- **MOOD_PALETTE (`config.py`):**

| Mood Key | `world_color` (RGBA) | `world_strength` | `light_color` (RGB) | `light_energy` | `flicker` |
| :--- | :--- | :---: | :--- | :---: | :---: |
| `horror` | `(0.01, 0.012, 0.02, 1.0)` | `0.25` | `(0.7, 0.82, 1.0)` | `120.0` | `True` |
| `mystery` | `(0.02, 0.025, 0.03, 1.0)` | `0.35` | `(0.95, 0.85, 0.65)` | `140.0` | `False` |
| `mythology` | `(0.06, 0.035, 0.015, 1.0)` | `0.55` | `(1.0, 0.82, 0.55)` | `180.0` | `False` |
| `fiction` | `(0.04, 0.045, 0.06, 1.0)` | `0.5` | `(1.0, 0.94, 0.84)` | `160.0` | `False` |
| `kids` | `(0.12, 0.16, 0.22, 1.0)` | `0.8` | `(1.0, 0.96, 0.88)` | `200.0` | `False` |
| `scifi` | `(0.01, 0.015, 0.04, 1.0)` | `0.35` | `(0.45, 0.9, 1.0)` | `160.0` | `False` |
| *(fallback `DEFAULT_MOOD`)* | `(0.03, 0.035, 0.045, 1.0)` | `0.45` | `(0.95, 0.92, 0.88)` | `140.0` | `False` |

### 6.4 FFmpeg Normalization & Audio Mix (`assemble_video.py`)
- **Clip Priority:**
  - `hero_clip`: `shots/shot_XXX/wan_motion.mp4` → `shots/scene_XXX.mp4` → fallback `renders/scene_XXX_25d.mp4`
  - `2.5d_parallax`: `renders/scene_XXX_25d.mp4` → fallback `shots/shot_XXX/wan_motion.mp4` → `shots/scene_XXX.mp4`
- **Normalization:** `scale=1280:720:force_original_aspect_ratio=decrease,pad=1280:720:(ow-iw)/2:(oh-ih)/2,fps=24`, `-c:v libx264 -pix_fmt yuv420p -crf 20 -an`.
- **Concat:** `ffmpeg -f concat -safe 0 -i concat_list.txt -c copy visual_only.mp4`.
- **Audio (`assets/audio/{voiceover,bgm}.{wav,mp3,m4a,ogg}`):**
  - Both VO + BGM: VO `volume=1.0`, looped BGM `volume=0.18`, `amix=inputs=2:duration=first:dropout_transition=2`, `-c:a aac -b:a 192k -shortest`.
  - VO only: copied video + AAC `192k` VO `-shortest`.
  - BGM only: looped BGM `volume=0.22`, AAC `192k` `-shortest`.
  - Neither: silent copy to `exports/final_video.mp4`.

## 7. Current Status vs Planned Extensions

### Implemented Today
- Full Phase A (`step1_analyze.py`, `step2_generate.py`, `step3_approve.py`)
- Multi-mood dynamic `config.py` + `MOOD_PALETTE`
- Blender 4.x / 5.2+ headless multi-layer 2.5D renderer (`render_25d_shot.py`)
- FFmpeg normalizer, concat & VO/BGM mixer (`assemble_video.py`)
- Documentation & Colab setup guides (`README.md`, `HOW_TO_USE.md`, `docs/*.md`)

### Planned / Not Yet Implemented
- `step4_animate.py` — automated Wan 2.2 TI2V 5B API trigger via ComfyUI (`workflows/wan_api.json`) reading `hero_clip` scenes from `storyboard.json`
- Automated TTS voiceover generator + Whisper timestamp alignment (`duration_sec` auto-fill)
- Automated SFX track mixing based on `scene["sfx"]` tags
- Optional web Review Dashboard UI (local/AI Studio frontend) consuming `output/storyboard.json` and `output/review_queue/`
- Foreground layer plane (`*_fg_cutout.png`) and volumetric fog cube toggle in `render_25d_shot.py`