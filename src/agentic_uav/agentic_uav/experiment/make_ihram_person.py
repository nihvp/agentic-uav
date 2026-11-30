"""Make `ihram_person`: the Fuel "Standing person" with its clothes recoloured white.

The paper's scenes show pilgrims in white ihram. This copies the Fuel model the spawner
has used so far (same mesh, size and origin, so standing and lying poses are unchanged)
into src/agentic_uav_bringup/worlds/models/ihram_person/ and recolours every texture:
only clothing textures change (blue denim and light fabric become off-white, shading
kept); skin, hair, eyes and normal maps are left alone, and every mesh and texture
reference is pointed at the local copy. The sim container finds it as
model://ihram_person (GZ_SIM_RESOURCE_PATH includes /worlds/models).

Run once in the agent container (it has numpy and OpenCV, and writes to ./src):
  python3 -m agentic_uav.experiment.make_ihram_person
Then open models/ihram_person/preview.png to check the recolour.
The generated model is not committed (git-ignored); re-run it on a new machine.
"""

import argparse
import glob
import io
import os
import re
import shutil
import sys
import urllib.parse
import urllib.request
import zipfile

FUEL_OWNER, FUEL_NAME = "OpenRobotics", "Standing person"
NAME = "ihram_person"
DEFAULT_OUT = "/ws/src/agentic_uav_bringup/worlds/models"
CLOTH_RGB = (238, 236, 230)   # off-white


def fuel_urls(owner: str, name: str):
    q = urllib.parse.quote(name)
    base = f"https://fuel.gazebosim.org/1.0/{owner}/models/{q}"
    return [f"{base}.zip", f"{base}/tip/{q}.zip"]


def rewrite_text(text: str, old_name: str, new_name: str) -> str:
    """Point every reference to the Fuel model at the local copy."""
    q = re.escape(old_name)
    fuel = rf"https://fuel\.gazebosim\.org/1\.0/[^/]+/models/(?:{q}|{re.escape(urllib.parse.quote(old_name))})/(?:\d+|tip)/files/"
    text = re.sub(fuel, f"model://{new_name}/", text, flags=re.I)
    text = re.sub(rf"model://{q}/", f"model://{new_name}/", text, flags=re.I)
    text = re.sub(rf"<name>\s*{q}\s*</name>", f"<name>{new_name}</name>", text, flags=re.I)
    text = re.sub(rf'<model name="{q}"', f'<model name="{new_name}"', text, flags=re.I)
    return text


NOT_CLOTH_NAMES = re.compile(r"norm|nrm|bump|hair|eye|brow|lash|teeth|tooth|tongue|skin|head|face", re.I)


def is_normal_map(bgr) -> bool:
    """Tangent-space normal maps are mostly (128, 128, 255): bluish-purple, blue high."""
    b, g, r = (float(c) for c in bgr.reshape(-1, 3).mean(axis=0))
    return b > 180 and abs(r - g) < 40 and b - max(r, g) > 50


def cloth_mask(bgr):
    """True where the texture is clothing: blue denim, or white/light grey fabric.

    Defined positively, so skin, hair (dark), eyes, lips and gums are never touched.
    """
    import cv2
    import numpy as np
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    h, s, v = hsv[..., 0].astype(int), hsv[..., 1].astype(int), hsv[..., 2].astype(int)
    denim = (h >= 90) & (h <= 135) & (s >= 50)
    light = (s < 40) & (v >= 150)
    mask = (denim | light).astype(np.uint8)
    # Close small holes (seams, fold shadows) inside clothing, drop isolated dots.
    k = np.ones((3, 3), np.uint8)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, k)
    return mask.astype(bool)


def texture_is_cloth(path: str, bgr, min_fraction: float = 0.3) -> bool:
    """Recolour a texture only if it is clothing: not a normal map, not a hair/eye/skin
    texture by name, and a fair share of its pixels look like fabric."""
    if NOT_CLOTH_NAMES.search(os.path.basename(path)) or is_normal_map(bgr):
        return False
    return cloth_mask(bgr).mean() >= min_fraction


def localise_refs(text: str, kind: str, file_dir: str, dest: str, files: dict, new_name: str):
    """Point every file reference at a file of the local copy, found by its base name.

    kind "sdf": <uri> values become model://<new_name>/<path in the model>.
    kind "dae": <init_from> image paths become paths relative to the .dae file.
    Returns (new text, [(old, new), ...]).
    """
    changes = []
    tag = "uri" if kind == "sdf" else "init_from"

    def fix(m):
        old = m.group(1).strip()
        base = os.path.basename(urllib.parse.unquote(old.replace("\\", "/")))
        target = files.get(base.lower())
        if target is None:
            return m.group(0)
        if kind == "sdf":
            new = f"model://{new_name}/" + os.path.relpath(target, dest).replace(os.sep, "/")
        else:
            if os.path.exists(os.path.join(file_dir, urllib.parse.unquote(old))):
                return m.group(0)
            new = os.path.relpath(target, file_dir).replace(os.sep, "/")
        if new != old:
            changes.append((old, new))
        return f"<{tag}>{new}</{tag}>"

    return re.sub(rf"<{tag}>(.*?)</{tag}>", fix, text, flags=re.S), changes


def recolour(bgr):
    """Clothing to off-white; folds and shading kept from the original brightness."""
    import cv2
    import numpy as np
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY).astype(np.float32)
    local = cv2.GaussianBlur(gray, (0, 0), 6) + 1.0
    shade = np.clip(0.80 + 0.20 * gray / 255.0 + 0.25 * (gray / local - 1.0), 0.6, 1.0)
    white = np.array(CLOTH_RGB[::-1], np.float32)[None, None, :] * shade[..., None]
    out = bgr.copy()
    m = cloth_mask(bgr)
    out[m] = white[m].clip(0, 255).astype(np.uint8)
    return out, m


def main() -> int:
    import cv2
    import numpy as np
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", default=DEFAULT_OUT, help="models directory (mounted as /worlds/models in sim)")
    a = ap.parse_args()

    data, err = None, ""
    for url in fuel_urls(FUEL_OWNER, FUEL_NAME):
        try:
            with urllib.request.urlopen(url, timeout=120) as r:
                data = r.read()
            break
        except Exception as e:      # noqa: BLE001 - try the next URL form
            err = f"{url}: {e}"
    if data is None:
        print(f"[ihram] could not download the Fuel model ({err})", file=sys.stderr)
        return 1

    dest = os.path.join(a.out, NAME)
    shutil.rmtree(dest, ignore_errors=True)
    os.makedirs(dest)
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        z.extractall(dest)
    # Some archives wrap the model in one folder; flatten it.
    entries = os.listdir(dest)
    if len(entries) == 1 and os.path.isdir(os.path.join(dest, entries[0])):
        inner = os.path.join(dest, entries[0])
        for e in os.listdir(inner):
            shutil.move(os.path.join(inner, e), dest)
        os.rmdir(inner)

    all_files = [p for p in glob.glob(os.path.join(dest, "**", "*"), recursive=True) if os.path.isfile(p)]
    files = {os.path.basename(p).lower(): p for p in all_files}
    for path in all_files:
        low = path.lower()
        if not low.endswith((".sdf", ".config", ".dae", ".mtl")):
            continue
        with open(path, encoding="utf-8", errors="replace") as f:
            text = f.read()
        new = rewrite_text(text, FUEL_NAME, NAME)
        changes = []
        if low.endswith(".sdf"):
            new, changes = localise_refs(new, "sdf", os.path.dirname(path), dest, files, NAME)
        elif low.endswith(".dae"):
            new, changes = localise_refs(new, "dae", os.path.dirname(path), dest, files, NAME)
        if new != text:
            with open(path, "w", encoding="utf-8") as f:
                f.write(new)
        for old, nw in changes:
            print(f"[ihram] {os.path.relpath(path, dest)}: {old} -> {nw}")
        if low.endswith(".sdf"):
            for uri in re.findall(r"<uri>(.*?)</uri>", new, flags=re.S):
                print(f"[ihram] {os.path.relpath(path, dest)} uri: {uri.strip()}")
    print("[ihram] files: " + ", ".join(sorted(os.path.relpath(p, dest) for p in all_files)))

    textures = [p for p in glob.glob(os.path.join(dest, "**", "*"), recursive=True)
                if p.lower().endswith((".png", ".jpg", ".jpeg")) and "thumbnail" not in p.lower()]
    if not textures:
        print("[ihram] no textures found in the model; nothing recoloured", file=sys.stderr)
        return 1
    previews = []
    for p in textures:
        bgr = cv2.imread(p, cv2.IMREAD_COLOR)
        if bgr is None:
            continue
        if not texture_is_cloth(p, bgr):
            print(f"[ihram] {os.path.relpath(p, dest)}: kept (not clothing)")
            continue
        out, m = recolour(bgr)
        cv2.imwrite(p, out)
        h = 400
        def fit(img):
            return cv2.resize(img, (max(1, int(img.shape[1] * h / img.shape[0])), h))
        previews.append(np.hstack([fit(bgr), fit(out)]))
        print(f"[ihram] {os.path.relpath(p, dest)}: {m.mean() * 100:.0f}% recoloured as cloth")
    if previews:
        w = max(pv.shape[1] for pv in previews)
        pad = [np.pad(pv, ((0, 0), (0, w - pv.shape[1]), (0, 0))) for pv in previews]
        cv2.imwrite(os.path.join(dest, "preview.png"), np.vstack(pad))
    sdf = os.path.join(dest, "model.sdf")
    if os.path.exists(sdf) and "Standing person" in open(sdf).read():
        print("[ihram] warning: model.sdf still mentions 'Standing person'", file=sys.stderr)
    print(f"[ihram] wrote {dest} (before | after: {os.path.join(dest, 'preview.png')})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
