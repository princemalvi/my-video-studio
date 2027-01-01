import argparse
import json
import re
from pathlib import Path
from config import (
    ASSETS_DIR, OUTPUT_DIR, SCRIPT_PATH, STORYBOARD_PATH,
    MISSING_PATH, ASSET_INDEX_PATH, CATEGORIES,
    ACTIVE_STYLE_MODE, MOOD_PALETTE,
    LLM_BASE_URL, LLM_API_KEY, LLM_MODEL,
)

VALID_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".webm", ".mp4", ".mov"}
VALID_SHOT_TYPES = {"2.5d_parallax", "hero_clip"}
VALID_CAMERA_MOVES = {"slow_zoom_in", "slow_pan_left", "slow_pan_right", "handheld_shake", "static"}
VALID_MISSING_CATS = {"characters", "locations", "props"}
DIRECTOR_PROMPT_PATH = OUTPUT_DIR / "director_prompt.txt"


def scan_assets() -> dict:
    """Actual assets folders scan karke assets_index.json update karta hai."""
    index = {cat: [] for cat in CATEGORIES}
    for cat in CATEGORIES:
        folder = ASSETS_DIR / cat
        folder.mkdir(parents=True, exist_ok=True)
        for f in sorted(folder.iterdir()):
            if f.is_file() and not f.name.startswith(".") and f.suffix.lower() in VALID_EXTS:
                # Cutout copies ko alag asset ID count nahi karna
                if not f.stem.endswith("_cutout"):
                    index[cat].append(f.stem)
    ASSET_INDEX_PATH.write_text(
        json.dumps(index, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return index


def clean_json_text(text: str) -> str:
    text = text.strip()
    m = re.search(r"```(?:json)?\s*(.*?)\s*```", text, re.DOTALL)
    return m.group(1).strip() if m else text


def build_prompts(script_text: str, existing_assets: dict) -> tuple[str, str]:
    mood_keys = list(MOOD_PALETTE.keys())

    if ACTIVE_STYLE_MODE == "auto":
        style_instruction = (
            "Detect ALL genres present in the script (horror, mystery, fiction, "
            "mythology, sci-fi, drama, kids, etc.) and blend them seamlessly. "
            "Assign the BEST mood per scene — scenes in the same video can have different moods!"
        )
    else:
        style_instruction = (
            f"Primary visual direction should lean toward '{ACTIVE_STYLE_MODE}', "
            "while still shifting individual scene moods whenever the story demands it."
        )

    system_prompt = f"""You are a versatile YouTube 2.5D/3D animation pipeline director.
{style_instruction}

Analyze the script and compare it against EXISTING_ASSETS.
Reuse existing asset IDs wherever possible (exact snake_case match).
Only add an asset to "missing_assets" if NO suitable ID exists in EXISTING_ASSETS.

Return STRICT JSON only (no extra text, no explanation) matching this schema:
{{
  "title": "short video title",
  "detected_genres": ["e.g. mystery", "horror", "fiction"],
  "global_visual_style": "one cohesive art-style prompt keeping the whole video visually unified",
  "scenes": [
    {{
      "scene_id": 1,
      "narration": "exact narration line(s) for this shot",
      "shot_type": "2.5d_parallax or hero_clip",
      "mood": "one of {mood_keys}",
      "mood_note": "brief lighting/atmosphere note for this scene",
      "location_id": "snake_case_id",
      "character_ids": ["snake_case_id"],
      "prop_ids": ["snake_case_id"],
      "motion_prompt": "subtle natural motion prompt for Wan 2.2 Image-to-Video",
      "camera_move": "slow_zoom_in | slow_pan_left | slow_pan_right | handheld_shake | static",
      "sfx": ["ambient sound or foley tag"]
    }}
  ],
  "missing_assets": [
    {{
      "id": "snake_case_id",
      "category": "characters | locations | props",
      "description": "short note",
      "mood": "one of {mood_keys}",
      "needs_bg_removal": true,
      "prompt": "detailed visual prompt matching the scene mood and global_visual_style"
    }}
  ]
}}

Rules:
- Use clean snake_case IDs (e.g., rahul_curious, rainy_alley_night, glowing_diary).
- Avoid duplicate IDs inside missing_assets.
- For characters and props: set needs_bg_removal=true and describe an isolated subject on a solid plain neutral dark-green background with clean edges.
- For locations: set needs_bg_removal=false and describe a wide empty environment with NO characters.
- Use "2.5d_parallax" for ~75-80% atmospheric/storytelling shots and "hero_clip" for key close-ups, reveals, or dramatic action.
"""

    user_content = (
        f"AVAILABLE_MOODS: {mood_keys}\n\n"
        f"EXISTING_ASSETS:\n{json.dumps(existing_assets, indent=2)}\n\n"
        f"VIDEO_SCRIPT:\n{script_text}"
    )
    return system_prompt, user_content


def export_prompt(script_path: Path, existing_assets: dict):
    if not script_path.exists():
        raise FileNotFoundError(f"Script file nahi mili: {script_path}")

    script_text = script_path.read_text(encoding="utf-8")
    system_prompt, user_content = build_prompts(script_text, existing_assets)
    full_prompt = f"{system_prompt.strip()}\n\n{user_content.strip()}\n"

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    DIRECTOR_PROMPT_PATH.write_text(full_prompt, encoding="utf-8")

    print(f"\nManual prompt exported: {DIRECTOR_PROMPT_PATH}")
    print("\nNext steps (Zero API Key):")
    print("  1. output/director_prompt.txt ka poora text ChatGPT/Gemini/Claude mein paste karo.")
    print("  2. Mila hua JSON output/storyboard.json mein save karo.")
    print("  3. Run karo: python step1_analyze.py --sync")


def analyze_script_api(script_path: Path, existing_assets: dict) -> dict:
    from openai import OpenAI

    if not script_path.exists():
        raise FileNotFoundError(f"Script file nahi mili: {script_path}")

    script_text = script_path.read_text(encoding="utf-8")
    system_prompt, user_content = build_prompts(script_text, existing_assets)

    client = OpenAI(base_url=LLM_BASE_URL, api_key=LLM_API_KEY)
    resp = client.chat.completions.create(
        model=LLM_MODEL,
        temperature=0.2,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_content},
        ],
    )
    return json.loads(clean_json_text(resp.choices[0].message.content))


def validate_and_save(result: dict, existing_assets: dict):
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    all_existing_ids = {item for items in existing_assets.values() for item in items}

    # Check scene fields for friendly warnings
    for sc in result.get("scenes", []):
        sid = sc.get("scene_id", "?")
        if sc.get("shot_type") not in VALID_SHOT_TYPES:
            print(f"  [WARN] Scene {sid}: unknown shot_type='{sc.get('shot_type')}'")
        if sc.get("mood") not in MOOD_PALETTE:
            print(f"  [WARN] Scene {sid}: unknown mood='{sc.get('mood')}' (fallback neutral use hoga)")
        if sc.get("camera_move") not in VALID_CAMERA_MOVES:
            print(f"  [WARN] Scene {sid}: unknown camera_move='{sc.get('camera_move')}' (static use hoga)")

    # Filter out already existing IDs and deduplicate missing_assets
    seen = set()
    missing = []
    for asset in result.get("missing_assets") or []:
        aid = str(asset.get("id", "")).strip()
        cat = str(asset.get("category", "")).strip()
        if not aid or aid in all_existing_ids or aid in seen:
            continue
        if cat not in VALID_MISSING_CATS:
            print(f"  [WARN] Missing asset '{aid}': unknown category='{cat}'")
        seen.add(aid)
        missing.append(asset)
    result["missing_assets"] = missing

    STORYBOARD_PATH.write_text(
        json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    MISSING_PATH.write_text(
        json.dumps(missing, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    print(f"\nTitle: {result.get('title', 'Untitled')}")
    print(f"Detected Genres: {', '.join(result.get('detected_genres', []))}")
    print(f"Global Style: {result.get('global_visual_style', '')}")
    print(f"Total Scenes: {len(result.get('scenes', []))}")
    for sc in result.get("scenes", []):
        print(
            f"  Scene {sc.get('scene_id')}: [{sc.get('mood')}] "
            f"({sc.get('shot_type')}) -> {sc.get('location_id')}"
        )

    print(f"\nExisting Assets Found: {len(all_existing_ids)}")
    print(f"Missing Assets to Generate: {len(missing)}")
    for m in missing:
        print(f"  - [{m.get('category')}] {m.get('id')} ({m.get('mood', 'neutral')}): {m.get('description', '')}")

    print(f"\nSaved:\n  {STORYBOARD_PATH}\n  {MISSING_PATH}")


def sync_from_storyboard(existing_assets: dict):
    if not STORYBOARD_PATH.exists():
        raise FileNotFoundError(
            f"{STORYBOARD_PATH} nahi mili!\n"
            "Pehle LLM ka JSON output/storyboard.json mein paste/save karo."
        )
    raw = STORYBOARD_PATH.read_text(encoding="utf-8")
    result = json.loads(clean_json_text(raw))
    print("Syncing manual storyboard.json with assets/ ...")
    validate_and_save(result, existing_assets)


def main():
    parser = argparse.ArgumentParser(description="Script Director & Asset Checker (API optional)")
    parser.add_argument(
        "--export-prompt",
        action="store_true",
        help="API call skip karke output/director_prompt.txt generate karo",
    )
    parser.add_argument(
        "--sync",
        action="store_true",
        help="Manual output/storyboard.json ko clean/filter karke missing_assets.json banao",
    )
    parser.add_argument(
        "--script",
        type=Path,
        default=SCRIPT_PATH,
        help="Optional custom script path (default: scripts/sample_script.txt)",
    )
    args = parser.parse_args()

    existing = scan_assets()

    if args.sync:
        sync_from_storyboard(existing)
        return

    if args.export_prompt:
        export_prompt(args.script, existing)
        return

    if not LLM_API_KEY:
        print("GEMINI_API_KEY set nahi hai -> Manual (Zero API Key) mode par switch kar raha hoon.")
        export_prompt(args.script, existing)
        return

    print("Script analyze ho rahi hai (LLM API)...")
    result = analyze_script_api(args.script, existing)
    validate_and_save(result, existing)


if __name__ == "__main__":
    main()