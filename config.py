import os
from pathlib import Path

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

# Auto-detect project root (Colab, PC, RunPod — kahin bhi bina edit kiye chalega)
BASE_DIR = Path(__file__).resolve().parent
ASSETS_DIR = BASE_DIR / "assets"
OUTPUT_DIR = BASE_DIR / "output"
REVIEW_DIR = OUTPUT_DIR / "review_queue"
SCRIPTS_DIR = BASE_DIR / "scripts"
WORKFLOW_IMAGE_PATH = BASE_DIR / "workflows" / "image_api.json"
SCRIPT_PATH = SCRIPTS_DIR / "sample_script.txt"
SHOTS_DIR = BASE_DIR / "shots"
RENDERS_DIR = BASE_DIR / "renders"
EXPORTS_DIR = BASE_DIR / "exports"

STORYBOARD_PATH = OUTPUT_DIR / "storyboard.json"
MISSING_PATH = OUTPUT_DIR / "missing_assets.json"
ASSET_INDEX_PATH = ASSETS_DIR / "assets_index.json"

CATEGORIES = ["characters", "locations", "props", "animations"]

# --- STYLE MODE ---
# "auto" = AI khud script ke hisaab se genres mix karega & har scene ka alag mood/lighting set karega!
# Chaaho to optional override bhi de sakte ho: "horror", "mystery", "mythology", "kids", "scifi", "fiction"
ACTIVE_STYLE_MODE = "auto"

# Base quality anchor (genre-neutral — har mix ke saath consistent feel deta hai)
BASE_QUALITY_STYLE = (
    "cinematic 2.5d illustrated storytelling, cohesive visual quality, "
    "rich depth, atmospheric lighting, subtle film grain, high detail, "
)

# Default mood fallback (agar kisi scene mein custom mood na diya ho)
DEFAULT_MOOD = {
    "label": "cinematic_neutral",
    "world_color": (0.03, 0.035, 0.045, 1.0),
    "world_strength": 0.45,
    "light_color": (0.95, 0.92, 0.88),
    "light_energy": 140.0,
    "flicker": False,
}

# Reusable lighting/mood palette — AI har scene ke liye isme se choose ya custom RGB bana sakta hai
MOOD_PALETTE = {
    "horror": {
        "world_color": (0.01, 0.012, 0.02, 1.0),
        "world_strength": 0.25,
        "light_color": (0.7, 0.82, 1.0),
        "light_energy": 120.0,
        "flicker": True,
    },
    "mystery": {
        "world_color": (0.02, 0.025, 0.03, 1.0),
        "world_strength": 0.35,
        "light_color": (0.95, 0.85, 0.65),
        "light_energy": 140.0,
        "flicker": False,
    },
    "mythology": {
        "world_color": (0.06, 0.035, 0.015, 1.0),
        "world_strength": 0.55,
        "light_color": (1.0, 0.82, 0.55),
        "light_energy": 180.0,
        "flicker": False,
    },
    "fiction": {
        "world_color": (0.04, 0.045, 0.06, 1.0),
        "world_strength": 0.5,
        "light_color": (1.0, 0.94, 0.84),
        "light_energy": 160.0,
        "flicker": False,
    },
    "kids": {
        "world_color": (0.12, 0.16, 0.22, 1.0),
        "world_strength": 0.8,
        "light_color": (1.0, 0.96, 0.88),
        "light_energy": 200.0,
        "flicker": False,
    },
    "scifi": {
        "world_color": (0.01, 0.015, 0.04, 1.0),
        "world_strength": 0.35,
        "light_color": (0.45, 0.9, 1.0),
        "light_energy": 160.0,
        "flicker": False,
    },
}

def get_api_key(name: str = "GEMINI_API_KEY") -> str:
    val = os.getenv(name, "")
    if val:
        return val
    try:
        from google.colab import userdata
        return userdata.get(name) or ""
    except Exception:
        return ""

# --- LLM Settings (OpenAI-compatible endpoint) ---
# Colab: left panel -> Secrets (key icon) -> GEMINI_API_KEY add karo
# Local PC: .env file mein GEMINI_API_KEY=your_key daalo
LLM_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"
LLM_API_KEY = get_api_key("GEMINI_API_KEY")
LLM_MODEL = "gemini-3.8-flash"  # Sasta/fast option: "gemini-3.5-flash-lite"

# --- ComfyUI API Settings ---
COMFYUI_URL = "http://127.0.0.1:8188"

# Apne exported workflows/image_api.json se yeh node IDs verify/update kar lena:
COMFY_NODES = {
    "positive_prompt": "6",   # CLIPTextEncode (positive prompt) node ID
    "seed": "3",              # KSampler node ID
    "save_image": "9",        # SaveImage node ID
}