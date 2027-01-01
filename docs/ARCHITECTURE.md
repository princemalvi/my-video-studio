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

## 6. Asset Naming & Depth Conventions (Blender 2.5D)
- **Locations:** `assets/locations/<location_id>.png` — Z/Y plane placed at `(0.0, 8.0, 0.0)`, width `16.5`, `use_alpha=False`, `emission_strength=0.6`.
- **Characters:** Prefer `assets/characters/<character_id>_cutout.png` — placed at `(offset_x, 2.5, -0.35)`, width `3.8`, horizontal spacing `2.6`, `use_alpha=True` when cutout, `emission_strength=0.5`.
- **Props:** Prefer `assets/props/<prop_id>_cutout.png` — placed at `(-2.2 + idx * 4.4, 1.4, -0.9)`, width `1.6`, `use_alpha=True` when cutout, `emission_strength=0.55`.
- **Camera:** Placed along negative Y looking toward `+Y` (`rotation=(90°, 0°, 0°)`), `35mm` lens.
- **Audio:** `assets/audio/voiceover.{wav,mp3,m4a,ogg}` (volume `1.0`) and `assets/audio/bgm.{wav,mp3,m4a,ogg}` (looped, volume `0.18` when mixed with VO, `0.22` when solo).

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