import json
import random
import time
import requests
from config import (
    ASSETS_DIR, REVIEW_DIR, STORYBOARD_PATH, MISSING_PATH,
    WORKFLOW_IMAGE_PATH, COMFYUI_URL, COMFY_NODES, BASE_QUALITY_STYLE,
)


def queue_prompt(workflow: dict) -> str:
    r = requests.post(f"{COMFYUI_URL}/prompt", json={"prompt": workflow}, timeout=30)
    r.raise_for_status()
    return r.json()["prompt_id"]


def wait_for_image(prompt_id: str, timeout_sec: int = 300) -> bytes:
    start = time.time()
    while time.time() - start < timeout_sec:
        r = requests.get(f"{COMFYUI_URL}/history/{prompt_id}", timeout=30)
        r.raise_for_status()
        history = r.json()

        if prompt_id in history:
            entry = history[prompt_id]
            status = entry.get("status", {})
            if status.get("status_str") == "error":
                raise RuntimeError(f"ComfyUI error: {status.get('messages')}")

            for node_output in entry.get("outputs", {}).values():
                for img in node_output.get("images", []):
                    if img.get("type") == "output":
                        params = {
                            "filename": img["filename"],
                            "subfolder": img.get("subfolder", ""),
                            "type": "output",
                        }
                        img_r = requests.get(f"{COMFYUI_URL}/view", params=params, timeout=60)
                        img_r.raise_for_status()
                        return img_r.content

        time.sleep(2)
    raise TimeoutError(f"ComfyUI timeout for prompt_id={prompt_id}")


def validate_workflow_nodes(workflow: dict):
    missing_nodes = [
        f"{name}='{node_id}'"
        for name, node_id in COMFY_NODES.items()
        if node_id not in workflow
    ]
    if missing_nodes:
        available = list(workflow.keys())
        raise KeyError(
            f"image_api.json mein yeh COMFY_NODES IDs nahi mile: {', '.join(missing_nodes)}\n"
            f"Available node IDs: {available}\n"
            "config.py mein COMFY_NODES update karo."
        )


IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".webp")


def asset_exists(folder, asset_id: str) -> bool:
    return any((folder / f"{asset_id}{ext}").exists() for ext in IMAGE_EXTS)


def main():
    if not MISSING_PATH.exists():
        raise FileNotFoundError("Pehle step1_analyze.py chalao.")
    if not WORKFLOW_IMAGE_PATH.exists():
        raise FileNotFoundError(
            f"ComfyUI API workflow nahi mila: {WORKFLOW_IMAGE_PATH}\n"
            "ComfyUI mein Settings -> Dev Mode ON -> 'Save (API Format)' karke yahan save karo."
        )

    missing = json.loads(MISSING_PATH.read_text(encoding="utf-8"))
    if not missing:
        print("Koi missing asset nahi hai! Seedha next step par jao.")
        return

    global_style = ""
    if STORYBOARD_PATH.exists():
        sb = json.loads(STORYBOARD_PATH.read_text(encoding="utf-8"))
        global_style = sb.get("global_visual_style", "").strip()

    base_workflow = json.loads(WORKFLOW_IMAGE_PATH.read_text(encoding="utf-8"))
    validate_workflow_nodes(base_workflow)

    # Check ComfyUI live hai ya nahi
    requests.get(f"{COMFYUI_URL}/system_stats", timeout=5).raise_for_status()

    for asset in missing:
        cat = asset["category"]
        asset_id = asset["id"]
        review_path = REVIEW_DIR / cat / f"{asset_id}.png"

        if asset_exists(ASSETS_DIR / cat, asset_id) or asset_exists(REVIEW_DIR / cat, asset_id):
            print(f"Skip (already exists): [{cat}] {asset_id}")
            continue

        wf = json.loads(json.dumps(base_workflow))

        prompt_parts = [BASE_QUALITY_STYLE.rstrip(", ")]
        if global_style:
            prompt_parts.append(global_style)
        prompt_parts.append(asset["prompt"])
        if asset.get("needs_bg_removal"):
            prompt_parts.append(
                "isolated subject on solid plain dark green background, clean sharp edges"
            )
        full_prompt = ", ".join(p.strip() for p in prompt_parts if p and p.strip())

        pos_node = wf[COMFY_NODES["positive_prompt"]]["inputs"]
        if "text" in pos_node:
            pos_node["text"] = full_prompt
        else:
            raise KeyError(
                f"Node '{COMFY_NODES['positive_prompt']}' ke inputs mein 'text' field nahi mili."
            )

        seed_node = wf[COMFY_NODES["seed"]]["inputs"]
        if "seed" in seed_node:
            seed_node["seed"] = random.randint(1, 2**31 - 1)
        elif "noise_seed" in seed_node:
            seed_node["noise_seed"] = random.randint(1, 2**31 - 1)

        wf[COMFY_NODES["save_image"]]["inputs"]["filename_prefix"] = f"auto_{asset_id}"

        print(f"Generating [{cat}] {asset_id} ({asset.get('mood', 'neutral')}) ...")
        pid = queue_prompt(wf)
        img_bytes = wait_for_image(pid)

        review_path.parent.mkdir(parents=True, exist_ok=True)
        review_path.write_bytes(img_bytes)
        print(f"  Saved for review: {review_path}")

    print(f"\nAb '{REVIEW_DIR}' check karo:")
    print("  - Kharab image DELETE karo aur step2_generate.py dobara chalao (sirf wahi dobara banegi).")
    print("  - Sab sahi lage to step3_approve.py chalao.")


if __name__ == "__main__":
    main()