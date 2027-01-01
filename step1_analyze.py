import json
import re
from openai import OpenAI
from config import (
    ASSETS_DIR, OUTPUT_DIR, SCRIPT_PATH, STORYBOARD_PATH,
    MISSING_PATH, ASSET_INDEX_PATH, CATEGORIES,
    ACTIVE_STYLE_MODE, MOOD_PALETTE,
    LLM_BASE_URL, LLM_API_KEY, LLM_MODEL,
)

VALID_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".webm", ".mp4", ".mov"}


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


def analyze_script(script_text: str, existing_assets: dict) -> dict:
    if not LLM_API_KEY:
        raise ValueError(
            "GEMINI_API_KEY nahi mili! Colab Secrets (key icon) ya .env file mein add karo."
        )

    client = OpenAI(base_url=LLM_BASE_URL, api_key=LLM_API_KEY)
    mood_keys = list(MOOD_PALETTE.keys())

    if ACTIVE_STYLE_MODE == "auto":
        style_instruction = (
            "Detect ALL genres present in the script (horror, mystery, fiction, "
            "mythology, sci-fi, drama, etc.) and blend them seamlessly. "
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

Return STRICT JSON only matching this schema:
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


def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    if not SCRIPT_PATH.exists():
        raise FileNotFoundError(f"Script file nahi mili: {SCRIPT_PATH}")

    existing = scan_assets()
    script_text = SCRIPT_PATH.read_text(encoding="utf-8")

    print("Script analyze ho rahi hai...")
    result = analyze_script(script_text, existing)

    # Filter out already existing IDs and deduplicate missing_assets
    all_existing_ids = {item for items in existing.values() for item in items}
    seen = set()
    missing = []
    for asset in result.get("missing_assets", []):
        aid = asset.get("id", "").strip()
        if not aid or aid in all_existing_ids or aid in seen:
            continue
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
        print(f"  - [{m['category']}] {m['id']} ({m.get('mood', 'neutral')}): {m['description']}")

    print(f"\nSaved:\n  {STORYBOARD_PATH}\n  {MISSING_PATH}")


if __name__ == "__main__":
    main()