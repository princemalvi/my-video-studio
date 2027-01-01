# UI & End-to-End Execution Workflow (`my-video-studio`)

This document explains **every user-facing UI touchpoint** (Google Colab UI, ComfyUI visual node UI, Phase A review loop, and the planned web dashboard contract) plus the exact execution sequence from script to final MP4.

---

## 1. Interfaces Used Across the Pipeline

| Interface | Used For | Mode |
| :--- | :--- | :--- |
| **GitHub Web UI** | Hosting private `my-video-studio` code repository | Browser |
| **Google Colab Notebook UI** | Running setup cells, scripts, GPU checks, Secrets management, Files inspection & downloads | Browser |
| **ComfyUI Browser UI** (via Cloudflare Tunnel) | Visual node editing, exporting `image_api.json`, interactive Wan 2.2 TI2V 5B hero shot generation | Browser (private HTTPS URL) |
| **Colab Files Panel** | Phase A 2-minute visual review (`output/review_queue/`), uploading `image_api.json`, previewing/deleting PNGs | Browser sidebar |
| **Terminal / CLI inside Colab cells** | Running `step1_analyze.py`, `step2_generate.py`, `step3_approve.py`, `blender -b`, `assemble_video.py` | Code cells |
| *(Optional Planned)* **Custom Web Dashboard UI** | Visual storyboard editor, asset cards, one-click Approve/Reject gallery, prompt/manifest export | Future React/AI Studio UI |

---

## 2. Step-by-Step UI Workflow

### Phase 0 — Colab Setup UI
1. Open Google Colab → create/open notebook.
2. **Runtime → Change runtime type** → `Python 3` + **GPU** → Save.
3. **Left Sidebar → Secrets (Key icon)** → Add secret `GEMINI_API_KEY` → toggle **Notebook access** ON.
4. Run hardware check (`!nvidia-smi`, `!df -h /content`, `!free -h`).
5. Clone `my-video-studio`, install `requirements.txt`, `rembg[gpu]` (or CPU fallback), and confirm `ffmpeg`.
6. Clone `Comfy-Org/ComfyUI`, install its requirements, start `main.py` on `127.0.0.1:8188` in background, and launch `cloudflared` tunnel.
7. Copy the printed private **`https://*.trycloudflare.com`** link and open it in a new browser tab.

---

### Phase 1 — ComfyUI Visual UI (One-Time `image_api.json` Export)
Because `step2_generate.py` automates ComfyUI via HTTP API, you export the node graph once from the visual UI:

1. Download your image checkpoint (e.g., SDXL) into `/content/ComfyUI/models/checkpoints/`.
2. In the **ComfyUI Browser UI**, refresh the tab (`F5`) so the model appears in `Load Checkpoint`.
3. Load or build a basic **Text-to-Image** graph:
   - `CheckpointLoaderSimple` → `CLIPTextEncode` (Positive Prompt) + `CLIPTextEncode` (Negative Prompt) → `KSampler` → `VAEDecode` → `SaveImage`.
4. Click **Queue Prompt** once to verify a test image renders cleanly without errors.
5. Open **ComfyUI Settings (Gear Icon)** → enable **Dev Mode (Enable dev mode options)**.
6. In the workflow menu, click **Save (API Format)** (this exports node IDs + `inputs` JSON, *not* the visual layout JSON).
7. Upload the downloaded file to:
   `my-video-studio/workflows/image_api.json` (using Colab Files panel drag-and-drop).
8. Open `image_api.json` and note the exact string keys (node IDs) for:
   - Positive prompt `CLIPTextEncode` node (`"text"` input) → set `COMFY_NODES["positive_prompt"]` in `config.py`
   - `KSampler` (or `KSamplerAdvanced`) node (`"seed"` or `"noise_seed"` input) → set `COMFY_NODES["seed"]`
   - `SaveImage` node (`"filename_prefix"` input) → set `COMFY_NODES["save_image"]`

*UI Verification:* If any node ID is wrong, `step2_generate.py` aborts before queuing and prints the exact available node IDs.

**Prompt Assembly Flow (`step2_generate.py` → `COMFY_NODES["positive_prompt"]`):**
```text
BASE_QUALITY_STYLE   (genre-neutral anchor from config.py)
  + global_visual_style   (from output/storyboard.json)
  + asset["prompt"]       (from output/missing_assets.json)
  + "isolated subject on solid plain dark green background, clean sharp edges"
      (appended ONLY when asset["needs_bg_removal"] is true)
------------------------------------------------------------------
  -> injected into wf[COMFY_NODES["positive_prompt"]]["inputs"]["text"]
  -> random seed injected into wf[COMFY_NODES["seed"]]["inputs"]["seed" | "noise_seed"]
  -> filename_prefix set to "auto_<asset_id>" on wf[COMFY_NODES["save_image"]]
```

---

### Phase 2 — Script Analysis & Missing Asset Generation (Phase A)

```text
[Edit scripts/sample_script.txt]
            |
            v
  [Run: python step1_analyze.py]
    -> Read printed Genre/Mood/Scene summary + Missing list
    -> Inspect output/storyboard.json (optional manual edits)
            |
            v
  [Run: python step2_generate.py]
    -> Generates ONLY missing assets via ComfyUI API
    -> Saves PNGs to output/review_queue/<category>/<id>.png
            |
            v
  [2-MINUTE VISUAL REVIEW IN COLAB FILES PANEL]
    -> Open /content/my-video-studio/output/review_queue/{characters,locations,props}/
    -> Inspect each PNG: face quality? extra fingers? clean background? matches mood?
    -> IF BAD: Delete ONLY the bad PNG(s) -> re-run python step2_generate.py
               (good PNGs are skipped; bad PNGs regenerate with new random seeds!)
    -> Repeat until every asset looks clean
            |
            v
  [Run: python step3_approve.py]
    -> Moves approved files into assets/<category>/
    -> Automatically generates *_cutout.png for characters/ and props/
    -> Updates assets/assets_index.json
```

*Cutout Quality Check:* After `step3_approve.py`, quickly preview `*_cutout.png` files in `assets/characters/` and `assets/props/` to confirm clean transparent edges (no green/background halo left behind).

---

### Phase 3 — Wan 2.2 TI2V 5B Visual UI Workflow (Hero Clips)
Run this **only** for scenes marked `"shot_type": "hero_clip"` in `output/storyboard.json` (~20–25% of shots).

1. Download the 3 verified Wan 2.2 5B model files into `/content/ComfyUI/models/{diffusion_models,vae,text_encoders}/`.
2. Restart ComfyUI (or press `F5` / Refresh Models) so new weights appear.
3. In **ComfyUI Browser UI**:
   - Open **Workflow → Browse Templates → Wan 2.2 5B Video Generation** (`video_wan2_2_5B_ti2v`).
4. Verify loader nodes:
   - `UNETLoader` → `wan2.2_ti2v_5B_fp16.safetensors`
   - `VAELoader` → `wan2.2_vae.safetensors`
   - `CLIPLoader` → `umt5_xxl_fp8_e4m3fn_scaled.safetensors` (with `type: wan`)
5. **Switch to Image-to-Video (I2V) mode:**
   - Enable/unbypass the **`LoadImage`** node.
   - Upload the approved reference PNG from `assets/characters/` or composed shot frame.
6. Set conservative test parameters:
   - Resolution: `640×368` or `832×480` (T4) | `1280×704` (L4/A100)
   - Frames: `49`–`81` (always `4n+1`, at `24 fps` ≈ 2–3.5 sec)
   - Prompt: paste the scene's **`motion_prompt`** from `output/storyboard.json` (describe *movement & camera only*; preserve face/outfit/environment).
7. Click **Queue Prompt**, preview output video inside ComfyUI.
   - If face drifts or hands distort: re-roll seed, shorten frames, or simplify motion prompt.
8. Save/download approved clip into:
   `/content/my-video-studio/shots/shot_XXX/wan_motion.mp4` (3-digit zero-padded `scene_id`, e.g., `shot_003/wan_motion.mp4`).
9. Save generic reusable clips (idle breathing, slow walk, flickering shadow) to `assets/animations/`.

---

### Phase 4 — Blender Headless 2.5D Rendering (No GUI)
1. Install official portable Blender 5.2 LTS (`blender-5.2.3-linux-x64.tar.xz`).
2. Test a single scene first:
   `!{BLENDER_BIN} -b --python /content/my-video-studio/blender/scripts/render_25d_shot.py -- --scene 1`
3. Preview `renders/scene_001_25d.mp4` in Colab (check framing, alpha cutout edges, camera speed, mood lighting).
4. Once satisfied, render all `2.5d_parallax` scenes:
   `!{BLENDER_BIN} -b --python /content/my-video-studio/blender/scripts/render_25d_shot.py`

*Optional Manual Polish:* If a scene needs custom framing, open the rendered assets locally in Blender Desktop GUI; otherwise keep everything automated via `storyboard.json`.

---

### Phase 5 — Final Assembly & Export UI
1. *(Optional)* Upload audio files into `/content/my-video-studio/assets/audio/`:
   - `voiceover.wav` (or `.mp3`/`.m4a`/`.ogg`)
   - `bgm.wav` (or `.mp3`/`.m4a`/`.ogg`) — automatically looped & ducked to `0.18` under voiceover
2. Run `!python assemble_video.py`.
3. Download **`exports/final_video.mp4`** via Colab Files panel (right-click → Download) or `google.colab.files.download(...)`.
4. *(Recommended Backup)* Download a zip of `assets/` + `output/storyboard.json` before ending the Colab session so you can reuse approved assets in Episode 2.

---

## 3. UI Contract for Any Future Web Dashboard / Review App

> **Status:** No standalone web dashboard exists today. Current UI surfaces are Google Colab Notebook + Colab Files panel + ComfyUI Browser UI (via Cloudflare Quick Tunnel).

If a coding agent is later asked to build a **frontend UI / dashboard** (e.g., React, Gradio, Streamlit, or AI Studio app) on top of `my-video-studio`, it should interact strictly with these repository contracts:

1. **Script Editor View:** Reads/writes `scripts/<name>.txt`, triggers `step1_analyze.py`, displays `detected_genres`, `global_visual_style`, and per-scene cards (`mood`, `shot_type`, `camera_move`, `location_id`, `character_ids`, `prop_ids`, `motion_prompt`, `sfx`).
2. **Asset Library Browser:** Reads `assets/assets_index.json` and previews `assets/<category>/<id>.png` side-by-side with `*_cutout.png`.
3. **Phase A Review Gallery:** Lists `output/review_queue/<category>/*.png` with two actions:
   - **Reject (Delete):** Removes file from `review_queue/` so rerunning `step2_generate.py` regenerates only rejected IDs.
   - **Approve:** Runs `step3_approve.py` (moves to `assets/`, creates cutouts, updates `assets_index.json`).
4. **Render & Export Monitor:** Shows status badges per scene (`missing_asset` → `ready_to_render` → `wan_clip_present` / `blender_rendered` → `assembled`), triggers single-scene Blender re-renders (`-- --scene <ID>`), and exposes download button for `exports/final_video.mp4`.
5. **Security Constraint:** Never expose an unauthenticated ComfyUI endpoint or hardcode API keys in frontend state.

---

## 4. Common UI & Workflow Failure Points

| Symptom | Root Cause | Exact Fix |
| :--- | :--- | :--- |
| Tunnel prints no URL | ComfyUI crashed or `cloudflared` blocked | Check `!tail -n 40 /content/comfyui.log` and `!tail -n 30 /content/cloudflared.log` |
| `image_api.json` missing `positive_prompt` node | Visual graph exported instead of API Format, or wrong ID | Re-export via Settings → Dev Mode → **Save (API Format)** and match `COMFY_NODES` in `config.py` |
| Character shows solid rectangle in Blender | `rembg` skipped or cutout missing | Re-run `rembg` install and verify `assets/characters/<id>_cutout.png` exists |
| Wan 2.2 OOM error on T4 | Image model still in VRAM or resolution/frames too high | Restart runtime or unload models; drop to `640×368`, `49` frames |
| Scene missing in `final_video.mp4` | Wrong filename/padding in `shots/` or `renders/` | Match exact 3-digit names: `renders/scene_001_25d.mp4` or `shots/shot_003/wan_motion.mp4` |
| Work lost after Colab timeout | Ephemeral VM storage reset | Always download `final_video.mp4` and zip `assets/` before disconnecting |