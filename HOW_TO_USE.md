# How to Use `my-video-studio` (Google Colab — Zero Google Drive)

Complete step-by-step guide to run the full multi-genre AI 2.5D & 3D video pipeline on **Google Colab** (works for horror, mystery, fiction, mythology, sci-fi, kids, or mixed stories in the same video).

> **Important:** Because Google Drive is **not** connected, Colab VM storage (`/content/`) is temporary. **Always download `exports/final_video.mp4` and any approved assets you want to keep before disconnecting the runtime!**

---

## 0. One-Time Git Setup (On Your PC)

Push this repo to your private GitHub repository:

```bash
git add .
git commit -m "Initial my-video-studio setup"
git branch -M main
git remote add origin https://github.com/<YOUR_USERNAME>/my-video-studio.git
git push -u origin main
```

Also add your **`GEMINI_API_KEY`** in Google Colab:
1. Open Colab notebook → Left sidebar → **Secrets (key icon)**.
2. Add secret name: `GEMINI_API_KEY` and paste your key.
3. Toggle **Notebook access** ON.

---

## 1. Check Colab GPU, RAM & Disk

Set **Runtime → Change runtime type → Python 3 → GPU**, then run:

```python
!nvidia-smi
!df -h /content
!free -h
```

- **Free T4 (~15 GB VRAM, ~12.7 GB RAM):** Good for Phase A images + cautious **Wan 2.2 TI2V 5B** tests (low resolution, short frames).
- **Colab Pro (L4 24 GB / A100 40 GB+):** Smooth for Wan 2.2 5B and heavier workflows.
- Do **not** proceed if `nvidia-smi` shows no GPU.

---

## 2. Clone Your Repo & Install Dependencies

```python
%cd /content
!git clone https://github.com/<YOUR_USERNAME>/my-video-studio.git
%cd /content/my-video-studio
!pip install -q -r requirements.txt
!pip install -q "rembg[gpu]" onnxruntime-gpu
!which ffmpeg || (apt-get -qq update && apt-get -qq install -y ffmpeg)
```

*(If `rembg[gpu]` hits dependency conflicts on Colab, run `!pip install -q rembg onnxruntime` instead.)*

*(For private GitHub repos, use a fine-grained Personal Access Token in the clone URL or download via Colab Secret `GITHUB_TOKEN`.)*

---

## 3. Install & Launch ComfyUI + Private Cloudflare Tunnel

```python
import os, subprocess, time, re, requests
from pathlib import Path

os.chdir("/content")
if not os.path.exists("/content/ComfyUI"):
    !git clone https://github.com/Comfy-Org/ComfyUI.git
os.chdir("/content/ComfyUI")
!pip install -q -r requirements.txt

# Install cloudflared
if not os.path.exists("/usr/local/bin/cloudflared"):
    !wget -q https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64 -O /usr/local/bin/cloudflared
    !chmod +x /usr/local/bin/cloudflared

# Start ComfyUI in background
comfy_log = open("/content/comfyui.log", "w")
subprocess.Popen(
    ["python", "main.py", "--listen", "127.0.0.1", "--port", "8188", "--dont-print-server"],
    cwd="/content/ComfyUI",
    stdout=comfy_log,
    stderr=subprocess.STDOUT,
)

for _ in range(90):
    try:
        if requests.get("http://127.0.0.1:8188/system_stats", timeout=2).status_code == 200:
            print("ComfyUI is live on port 8188!")
            break
    except Exception:
        pass
    time.sleep(2)
else:
    raise RuntimeError("ComfyUI failed to start. Check /content/comfyui.log")

# Start private Cloudflare tunnel
tunnel_log = open("/content/cloudflared.log", "w")
subprocess.Popen(
    ["/usr/local/bin/cloudflared", "tunnel", "--url", "http://127.0.0.1:8188"],
    stdout=tunnel_log,
    stderr=subprocess.STDOUT,
)

url = None
for _ in range(30):
    text = Path("/content/cloudflared.log").read_text(errors="ignore")
    m = re.search(r"https://[a-z0-9-]+\.trycloudflare\.com", text)
    if m:
        url = m.group(0)
        break
    time.sleep(1)

print("Private ComfyUI URL (DO NOT SHARE):", url)
```

---

## 4. Phase A — Analyze Script, Generate Missing Assets & 2-Min Review

### Step 4.1: Download an Image Model (Example Folder)
Place your chosen image model directly into `/content/ComfyUI/models/checkpoints/` (e.g., SDXL checkpoint for fast T4 generation). Refresh ComfyUI browser tab so it shows up.

### Step 4.2: Export API Workflow Once
1. Open the ComfyUI tunnel URL in your browser.
2. Build/load a simple working Text-to-Image workflow and run 1 test image.
3. Open **Settings → Enable Dev Mode**.
4. Click **Save (API Format)** and upload/save it to:
   `/content/my-video-studio/workflows/image_api.json`
5. Open `config.py` and verify `COMFY_NODES` (`positive_prompt`, `seed`, `save_image`) match the exact node IDs inside `image_api.json`.

### Step 4.3: Run Script Analyzer
Edit `scripts/sample_script.txt` (or replace with your story), then run:

```python
%cd /content/my-video-studio
!python step1_analyze.py
```

Outputs:
- `output/storyboard.json` (detected genres, cohesive `global_visual_style`, per-scene moods/lighting/camera moves)
- `output/missing_assets.json` (only assets not already in `assets/`)

### Step 4.4: Generate Missing Assets → Review Queue
```python
%cd /content/my-video-studio
!python step2_generate.py
```

### Step 4.5: 2-Minute Human Review Checkpoint
- Inspect generated PNGs in `/content/my-video-studio/output/review_queue/<category>/` (using Colab's left Files panel).
- **Bad image?** Delete just that PNG and re-run `!python step2_generate.py` (only deleted images regenerate with fresh seeds!).
- **All good?** Run:

```python
%cd /content/my-video-studio
!python step3_approve.py
```

This moves approved files into `assets/`, automatically creates transparent `*_cutout.png` files for `characters/` and `props/`, and refreshes `assets/assets_index.json`.

---

## 5. Animate Hero Shots With Wan 2.2 (5B TI2V)

Download the official repackaged Wan 2.2 5B files directly onto Colab's fast local disk:

```python
from pathlib import Path

MODEL_ROOT = Path("/content/ComfyUI/models")
files = [
    (
        "https://huggingface.co/Comfy-Org/Wan_2.2_ComfyUI_Repackaged/resolve/main/split_files/diffusion_models/wan2.2_ti2v_5B_fp16.safetensors",
        MODEL_ROOT / "diffusion_models/wan2.2_ti2v_5B_fp16.safetensors",
    ),
    (
        "https://huggingface.co/Comfy-Org/Wan_2.2_ComfyUI_Repackaged/resolve/main/split_files/vae/wan2.2_vae.safetensors",
        MODEL_ROOT / "vae/wan2.2_vae.safetensors",
    ),
    (
        "https://huggingface.co/Comfy-Org/Wan_2.1_ComfyUI_repackaged/resolve/main/split_files/text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors",
        MODEL_ROOT / "text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors",
    ),
]

for url, dest in files:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if not dest.exists():
        print("Downloading:", dest.name)
        !wget -c -q --show-progress "{url}" -O "{dest}"
    else:
        print("Already exists:", dest.name)
```

In ComfyUI:
1. Refresh browser tab → **Workflow → Browse Templates → Wan 2.2 5B Video Generation**.
2. Enable **`LoadImage`** (Image-to-Video mode for consistent characters!).
3. Safe first test settings: `832×480` (or `640×368` on tight VRAM), `49`–`81` frames (`4n+1`), motion-only prompt from `storyboard.json`.
4. Save each hero clip as:
   `/content/my-video-studio/shots/shot_003/wan_motion.mp4` (matching its `scene_id` with 3 digits).
5. Save reusable loops (idle breathing, slow walk) under `assets/animations/`.

---

## 6. Render 2.5D Parallax Shots With Blender 5.2 LTS Headless

Install official portable Blender 5.2 LTS (do **not** use `apt-get install blender`):

```python
import os
BLENDER_VER = "5.2.3"  # Update patch number if newer on download.blender.org/release/Blender5.2/
BLENDER_BIN = f"/content/blender-{BLENDER_VER}-linux-x64/blender"

if not os.path.exists(BLENDER_BIN):
    url = f"https://download.blender.org/release/Blender5.2/blender-{BLENDER_VER}-linux-x64.tar.xz"
    !wget -c -q --show-progress "{url}" -O /content/blender.tar.xz
    !tar -xf /content/blender.tar.xz -C /content
    !rm -f /content/blender.tar.xz

!{BLENDER_BIN} --version
```

Render all `2.5d_parallax` scenes automatically from `storyboard.json`:

```python
!{BLENDER_BIN} -b --python /content/my-video-studio/blender/scripts/render_25d_shot.py
```

Or render **one specific scene** (for quick testing):

```python
!{BLENDER_BIN} -b --python /content/my-video-studio/blender/scripts/render_25d_shot.py -- --scene 1
```

Outputs are saved to `renders/scene_XXX_25d.mp4`.

---

## 7. Assemble Final Video With FFmpeg

*(Optional)* Drop audio files into `assets/audio/` named `voiceover.wav` (or `.mp3`) and/or `bgm.wav` (or `.mp3`), then run:

```python
%cd /content/my-video-studio
!python assemble_video.py
```

Output: `/content/my-video-studio/exports/final_video.mp4`

---

## 8. Save Your Work Before Closing Colab

```python
from google.colab import files
files.download("/content/my-video-studio/exports/final_video.mp4")
```

To keep approved assets & storyboard for your next episode, zip and download them:

```python
!cd /content/my-video-studio && zip -r /content/episode_backup.zip assets output/storyboard.json
from google.colab import files
files.download("/content/episode_backup.zip")
```

*(Never commit `.safetensors`, `.mp4`, or `.env` to Git.)*

---

## 9. Quick Troubleshooting

| Issue | Fix |
| :--- | :--- |
| `GEMINI_API_KEY nahi mili` | Add `GEMINI_API_KEY` in Colab Secrets and enable Notebook access |
| `image_api.json` node ID error | Check exact node keys printed by `step2_generate.py` and update `COMFY_NODES` in `config.py` |
| No ComfyUI browser URL | Inspect `!tail -n 30 /content/cloudflared.log` and `!tail -n 40 /content/comfyui.log` |
| `CUDA out-of-memory` (Wan 2.2) | Lower resolution (`640×368`), lower frames (`49`), restart runtime to clear image model VRAM |
| Solid square around character in Blender | Ensure `*_cutout.png` exists in `assets/characters/` (generated by `step3_approve.py`) |
| Blender `FFMPEG` error | Verify Blender 5.2+ uses `media_type = "VIDEO"` before `file_format = "FFMPEG"` (already handled in script) |
| Mixed clips fail to concat | Always merge via `assemble_video.py` (normalizes res/fps/codec first) |