#!/usr/bin/env python3
"""Downloads the textures of Dune Permit into assets/polyhaven. They are from Poly Haven (CC0) and not in this repository.

python3 tools/get_textures.py
"""
import hashlib
import json
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

FOLDER = Path(__file__).resolve().parents[1] / "assets/polyhaven"
SIZE = "2k"
TEXTURES = ["rosewood_veneer1", "blue_painted_planks", "weathered_planks", "old_planks_02", "sandstone_cracks", "damp_sand", "sand_03"]
MAPS = {"Diffuse": "color", "nor_gl": "normal", "arm": "arm"}  # arm: ambient occlusion, roughness, metallic


def get(url):
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(request, timeout=120) as response:
        return response.read()


def texture(name):
    targets = {kind: FOLDER / name / f"{short}.jpg" for kind, short in MAPS.items()}
    if all(target.exists() for target in targets.values()):
        return
    files = json.loads(get(f"https://api.polyhaven.com/files/{name}"))
    for kind, target in targets.items():
        file = files[kind][SIZE]["jpg"]
        data = get(file["url"])
        if hashlib.md5(data).hexdigest() != file["md5"]:
            raise SystemExit(f"error: {file['url']} is damaged")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    print(name, flush=True)


if __name__ == "__main__":
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(texture, TEXTURES))
