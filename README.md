# my-video-studio

A reusable, **genre-agnostic** (Auto-Hybrid) AI 2.5D & 3D YouTube video pipeline built around:
- **LLM Script Director** (Gemini / any OpenAI-compatible API) — auto-detects mixed genres (horror, mystery, fiction, mythology, sci-fi, kids) and assigns **per-scene mood & lighting**
- **Asset Library + Phase A Review Queue** — reuses existing assets, generates *only* missing ones, pauses for a 2-minute human review, and creates transparent `*_cutout.png` files via `rembg`
- **ComfyUI + Wan 2.2 (5B TI2V)** — image generation + Image-to-Video hero clips
- **Blender (4.x / 5.2 LTS Headless)** — automated multi-layer 2.5D parallax rendering with per-scene mood lighting & camera moves
- **FFmpeg** — normalizes mixed clips and merges voiceover + background music into `exports/final_video.mp4`

No Google Drive required — paths auto-detect from the repository root (`Path(__file__).resolve().parent`), so the same repo runs on **Google Colab**, **local PC**, or **RunPod**.

---

## Project Structure

```text
my-video-studio/
├── .gitignore
├── AGENTS.md                    # Coding agent guardrails & documentation index
├── ANTIGRAVITY_PROMPT.md        # Original master build specification
├── README.md
├── HOW_TO_USE.md
├── requirements.txt
├── extra_model_paths.yaml       # Optional local ComfyUI path override
├── config.py                    # Auto-hybrid style mode, moods, API & node IDs
├── step1_analyze.py             # Script -> storyboard.json + missing_assets.json
├── step2_generate.py            # Missing assets -> ComfyUI API -> review_queue/
├── step3_approve.py             # Approve -> assets/ + auto rembg cutouts + index
├── assemble_video.py            # Normalize + concat clips + optional audio -> final_video.mp4
├── docs/
│   ├── ARCHITECTURE.md          # System architecture, API/CLI contracts & JSON schemas
│   ├── MODELS_AND_TOOLS.md      # Models, verified URLs, Blender/ComfyUI & VRAM matrix
│   └── UI_AND_WORKFLOW.md       # Colab UI, ComfyUI visual node UI & Phase A review loop
├── blender/
│   ├── scripts/
│   │   └── render_25d_shot.py   # Multi-mood 2.5D parallax renderer (Blender 4.x / 5.2+)
│   └── projects/
├── scripts/
│   └── sample_script.txt        # Mixed-mood test script (fiction/mystery/scifi/horror)
├── workflows/                   # Place exported ComfyUI image_api.json here
├── assets/
│   ├── characters/
│   ├── locations/
│   ├── props/
│   ├── animations/              # Reusable Wan 2.2 loops
│   └── audio/                   # Optional: voiceover.wav/mp3/m4a/ogg & bgm.*
├── output/
│   └── review_queue/            # 2-minute human inspection before approving
├── shots/                       # Wan 2.2 hero clips (shot_XXX/wan_motion.mp4)
├── renders/                     # Blender 2.5D outputs (scene_XXX_25d.mp4)
└── exports/                     # Final merged MP4 video
```

---

## Pipeline Flow

1. **Analyze** (`step1_analyze.py`) → Scans `assets/`, breaks script into scenes, detects genres & moods, lists only missing assets.
2. **Generate** (`step2_generate.py`) → Sends missing prompts to ComfyUI API and saves outputs to `output/review_queue/`.
3. **2-Minute Review** → Delete any bad images and re-run `step2_generate.py` (only deleted assets regenerate).
4. **Approve & Cutout** (`step3_approve.py`) → Moves approved assets into `assets/`, generates `*_cutout.png` for characters/props, updates `assets_index.json`.
5. **Animate Hero Shots** → Generate 20–25% key motion shots with **Wan 2.2 TI2V 5B** (I2V mode) into `shots/shot_XXX/wan_motion.mp4`.
6. **Render 2.5D Shots** (`blender/scripts/render_25d_shot.py`) → Renders 75–80% scenes with layered depth, dynamic mood lighting, and camera motion into `renders/`.
7. **Assemble** (`assemble_video.py`) → Normalizes resolution/fps/codec and exports `exports/final_video.mp4`.

For exact step-by-step Google Colab & local commands, see **[HOW_TO_USE.md](HOW_TO_USE.md)**.

## Documentation (Humans & Coding Agents)
- **[AGENTS.md](AGENTS.md)** — Non-negotiable guardrails, verification checklist, and doc map for coding agents.
- **[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)** — End-to-end architecture, exact JSON schemas, ComfyUI API contract, Blender parameters, FFmpeg pipeline, and current vs planned features.
- **[docs/MODELS_AND_TOOLS.md](docs/MODELS_AND_TOOLS.md)** — Software stack, LLM/image/video models, verified Hugging Face URLs, Blender compatibility, and Colab GPU VRAM matrix.
- **[docs/UI_AND_WORKFLOW.md](docs/UI_AND_WORKFLOW.md)** — Colab UI, ComfyUI visual node UI (`image_api.json` export + Wan 2.2 template), Phase A review loop, future web dashboard contract, and troubleshooting.

---

## Notes
- **Git safety:** `.gitignore` blocks AI model weights (`.safetensors`, `.ckpt`, `.gguf`), API keys (`.env`), and generated media so your repository stays lightweight.
- **Colab ephemeral storage:** Remember to download `exports/final_video.mp4` (and any approved assets you want to keep) before disconnecting a Colab runtime.