# Models, Tools & Hardware Matrix (`my-video-studio`)

## 1. Core Software Stack

| Tool | Role | Source / Version Notes |
| :--- | :--- | :--- |
| **Python 3.10+** | Orchestration & API glue | Standard Colab / local venv |
| **OpenAI Python SDK** (`openai>=1.30.0`) | OpenAI-compatible LLM client | Works with Gemini, OpenAI, Groq, DeepSeek, or local Ollama by changing `LLM_BASE_URL` |
| **ComfyUI** | Node-based image & video engine (browser UI + HTTP API) | Official repo: `https://github.com/Comfy-Org/ComfyUI.git` (avoid legacy `comfyanonymous` URL) |
| **Cloudflare Tunnel** (`cloudflared`) | Exposes Colab port `8188` as a private HTTPS URL | Official Linux release binary; Quick Tunnel creates ephemeral `https://*.trycloudflare.com` URL |
| **rembg** + `onnxruntime(-gpu)` + `Pillow` | Automated alpha background removal (`*_cutout.png`) | Kept commented in `requirements.txt` to avoid GPU/CPU wheel conflicts |
| **Blender 5.2 LTS** | Headless 2.5D layered scene & camera renderer (`bpy`) | Official portable `.tar.xz`: `https://download.blender.org/release/Blender5.2/blender-5.2.3-linux-x64.tar.xz` (LTS supported through July 2028; never `apt-get install blender`) |
| **FFmpeg** | Resolution/FPS/codec normalization, concat & audio mixing | System package (`apt-get install -y ffmpeg` on Colab/Linux) |

### Python Dependency Pins (`requirements.txt`)
```text
openai>=1.30.0
requests>=2.31.0
Pillow>=10.0.0
python-dotenv>=1.0.0
# Optional (kept commented to prevent GPU/CPU onnxruntime conflicts):
# rembg[gpu] + onnxruntime-gpu   (Colab GPU)
# rembg + onnxruntime            (CPU / conflict fallback)
```

## 2. LLM Models (Script Director — `step1_analyze.py`)

Configured in `config.py` via OpenAI-compatible endpoint:
- **Default Provider:** Google Gemini API (`https://generativelanguage.googleapis.com/v1beta/openai/`)
- **Default Model:** `gemini-3.8-flash` (strong structured JSON reasoning & multi-genre awareness)
- **Fast / Lower-Cost Alternative:** `gemini-3.5-flash-lite`
- **Secret Name:** `GEMINI_API_KEY` (resolved in order: `os.getenv` → `.env` via `python-dotenv` → `google.colab.userdata`)
- **Retired Model Warning:** Do **not** revert to `gemini-2.5-flash` (deprecated/retired late 2026: Vertex AI Oct 20, 2026; Gemini API cutover Dec 1, 2026, with legacy requests auto-rerouted to `gemini-3.5-flash-lite`).
- **Local Alternative (PC / high-RAM VM only):** Ollama (`http://localhost:11434/v1`, `api_key="ollama"`). Do **not** run local LLMs on free Colab (12.7 GB system RAM is too tight alongside ComfyUI/Wan).

## 3. Image Generation Models (ComfyUI — `step2_generate.py`)

Stored locally at `/content/ComfyUI/models/checkpoints/` (or `diffusion_models/` depending on architecture). Any model supported by your exported `workflows/image_api.json` works:

| Model Family | Typical Size | Best For | Colab Free T4 (~15 GB) | Colab L4 / A100 |
| :--- | :--- | :--- | :--- | :--- |
| **SDXL (realistic / stylized checkpoints)** | ~6.5 GB | Fastest asset generation, huge LoRA ecosystem | **Recommended** | Very fast |
| **Flux (FP8 / GGUF quantized)** | ~11–17 GB | Stronger prompt adherence & cinematic lighting | Tight (use GGUF/FP8 + offload) | **Recommended** |

### Consistency Strategy (Images)
- Generate **characters and props** on a **solid plain dark-green background** (`needs_bg_removal=true`) for cleaner `rembg` cutouts.
- Generate **locations** wide and **empty with no characters** (`needs_bg_removal=false`).
- For recurring series characters, build a **Master Character Sheet** (front, side, 3/4, back) and upgrade `workflows/image_api.json` to use reference/editing workflows (e.g., Flux Kontext / IP-Adapter) or a trained Character LoRA.

## 4. Video Generation Models — Wan 2.2 (ComfyUI)

### Default Verified Model: **Wan 2.2 TI2V 5B**
Place directly in `/content/ComfyUI/models/` (Colab local disk — zero Google Drive):

| Component | Target Folder | Verified Hugging Face URL |
| :--- | :--- | :--- |
| Diffusion model (`wan2.2_ti2v_5B_fp16.safetensors`, ~10 GB) | `diffusion_models/` | `https://huggingface.co/Comfy-Org/Wan_2.2_ComfyUI_Repackaged/resolve/main/split_files/diffusion_models/wan2.2_ti2v_5B_fp16.safetensors` |
| VAE (`wan2.2_vae.safetensors`, ~1.4 GB) | `vae/` | `https://huggingface.co/Comfy-Org/Wan_2.2_ComfyUI_Repackaged/resolve/main/split_files/vae/wan2.2_vae.safetensors` |
| Text Encoder (`umt5_xxl_fp8_e4m3fn_scaled.safetensors`) | `text_encoders/` | `https://huggingface.co/Comfy-Org/Wan_2.1_ComfyUI_repackaged/resolve/main/split_files/text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors` |

### Wan 2.2 Usage Guidelines
- **Always prefer Image-to-Video (I2V)** for shots containing recurring characters (use approved `assets/` PNG as input frame). Reserve T2V for empty atmospheric B-roll only.
- **Frame count formula:** Always use `4n + 1` values (e.g., `49`, `81`, `121`).
- **Keep clips short (2–5 sec):** Longer clips increase face drift and VRAM usage.
- **Resolution Ladder:** Start at `640×368` or `832×480` on T4; scale up to `1280×704` only on L4/A100.
- **14B Upgrade Path (L4 24 GB / A100 40 GB+ only):** Wan 2.2 14B T2V/I2V/FLF2V/Animate/VACE workflows offer higher fidelity and camera control (including Blender depth-pass control), but require FP8 quantization + offloading and should **never** share VRAM with image models.

## 5. Blender Version & Render Engine Compatibility

| Blender Version | EEVEE Enum Identifier | Video Output API Requirement | Headless Linux Status |
| :--- | :--- | :--- | :--- |
| 3.x / 4.0 (Ubuntu `apt`) | `BLENDER_EEVEE` | `file_format = "FFMPEG"` | **Unsupported / outdated — do not use** |
| 4.2 – 4.5 | `BLENDER_EEVEE_NEXT` | `file_format = "FFMPEG"` | EEVEE needs EGL; Cycles CUDA safe |
| **5.0 – 5.2+ LTS (Target)** | **`BLENDER_EEVEE`** | **`media_type = "VIDEO"` BEFORE `file_format = "FFMPEG"`** | **Cycles GPU (`CUDA` + denoise) recommended default** |

*Note:* `blender/scripts/render_25d_shot.py` handles both 4.x and 5.x automatically via runtime introspection (`hasattr(img_settings, "media_type")` and `enum_items` lookup).

## 6. Colab Hardware Matrix

| Environment | GPU / VRAM | System RAM | Recommended Strategy |
| :--- | :--- | :--- | :--- |
| **Colab Free** | T4 (~15 GB) | ~12.7 GB | SDXL images + rembg + Wan 2.2 5B (`640×368` / `832×480`, `49–81` frames) + Blender Cycles CUDA (`16` samples). Run **one heavy model family at a time**. |
| **Colab Pro (L4)** | L4 (24 GB) | Higher | SDXL or Flux FP8 + Wan 2.2 5B (`1280×704`) + cautious 14B FP8 tests + fast Blender renders. |
| **Colab Pro+ / A100** | A100 (40–80 GB) | High | Full Flux + Wan 2.2 14B I2V/FLF2V/VACE workflows + batch rendering. |
| **Local PC (Future)** | 12–24 GB NVIDIA | 32 GB+ | Full persistent setup; optional Ollama local LLM. |

## 7. Security & Storage Rules
- **ComfyUI HTTP API** listens on `127.0.0.1:8188` inside Colab so only local Python calls and your private Cloudflare tunnel can reach it.
- Never publish or commit the ephemeral `trycloudflare.com` URL.
- Model files stay out of Git and Google Drive (downloaded to Colab VM local disk per session).
- **Backup before runtime disconnect:** Download `exports/final_video.mp4` and zip `assets/` + `output/storyboard.json` if continuing a series.