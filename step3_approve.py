import shutil
from pathlib import Path
from config import ASSETS_DIR, REVIEW_DIR, CATEGORIES
from step1_analyze import scan_assets


def make_cutout(img_path: Path):
    if img_path.stem.endswith("_cutout"):
        return
    out_path = img_path.parent / f"{img_path.stem}_cutout.png"
    if out_path.exists():
        return
    try:
        from rembg import remove
        from PIL import Image
        inp = Image.open(img_path).convert("RGBA")
        out = remove(inp)
        out.save(out_path)
        print(f"  Cutout created: {out_path.name}")
    except Exception as e:
        print(
            f"  Cutout skipped ({e}). "
            "Transparent PNG chahiye to rembg install karo."
        )


def main():
    moved = 0
    for cat in CATEGORIES:
        src_dir = REVIEW_DIR / cat
        if not src_dir.exists():
            continue
        dst_dir = ASSETS_DIR / cat
        dst_dir.mkdir(parents=True, exist_ok=True)

        for f in sorted(src_dir.iterdir()):
            # .gitkeep aur hidden files skip karo
            if not f.is_file() or f.name.startswith("."):
                continue
            target = dst_dir / f.name
            shutil.move(str(f), str(target))
            print(f"Approved: {target}")
            moved += 1

            if cat in ("characters", "props") and target.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp"):
                make_cutout(target)

    index = scan_assets()
    print(f"\nDone! {moved} naye assets library mein add ho gaye.")
    for cat, items in index.items():
        print(f"  {cat}: {len(items)} assets")


if __name__ == "__main__":
    main()