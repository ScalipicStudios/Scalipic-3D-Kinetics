"""Zolt 3D Studio - pack an HDRP Lit Mask Map.

Run inside Blender via mcp__blender__execute_blender_code after editing CONFIG.
HDRP Lit Mask Map layout:
    R = Metallic
    G = Ambient Occlusion
    B = Detail Mask
    A = Smoothness (= 1 - Roughness)

Inputs are greyscale images (the red channel is read). Missing inputs use
constant defaults. All inputs must share the same resolution. Output is a
PNG with raw (Non-Color) data. Never overwrites an
existing file unless allow_overwrite is True (requires user approval).
"""
import os

import bpy
import numpy as np

CONFIG = {
    "metallic": r"",      # path or "" for constant
    "ao": r"",
    "detail_mask": r"",
    "roughness": r"",     # roughness (inverted to smoothness); or use "smoothness"
    "smoothness": r"",    # if set, used directly instead of roughness
    "defaults": {"metallic": 0.0, "ao": 1.0, "detail_mask": 1.0, "smoothness": 0.5},
    "output": r"",        # .../textures/Texture_<Asset>_MaskMap.png
    "bit_depth": "8",     # "8" (default) or "16" (float buffer; verify output depth before relying on it)
    "allow_overwrite": False,
}


def load_channel(path):
    if not path:
        return None, None
    if not os.path.exists(path):
        raise FileNotFoundError(path)
    img = bpy.data.images.load(path, check_existing=False)
    try:
        img.colorspace_settings.is_data = True  # read raw values, no colour transform
    except AttributeError:
        pass
    w, h = img.size
    px = np.empty(w * h * 4, dtype=np.float32)
    img.pixels.foreach_get(px)
    bpy.data.images.remove(img)
    return px.reshape(h, w, 4)[:, :, 0], (w, h)


def main():
    out = CONFIG["output"]
    if not out.lower().endswith(".png"):
        raise ValueError("CONFIG['output'] must be a .png path.")
    if os.path.exists(out) and not CONFIG["allow_overwrite"]:
        raise FileExistsError(f"Refusing to overwrite {out}")

    chans, size = {}, None
    for key in ("metallic", "ao", "detail_mask", "roughness", "smoothness"):
        data, sz = load_channel(CONFIG[key])
        if data is not None:
            if size and sz != size:
                raise ValueError(f"Resolution mismatch: {key} is {sz}, expected {size}")
            size = sz
            chans[key] = data
    if size is None:
        raise ValueError("Provide at least one input map.")
    w, h = size
    d = CONFIG["defaults"]

    def get(key, default):
        return chans[key] if key in chans else np.full((h, w), default, dtype=np.float32)

    if "smoothness" in chans:
        smooth = chans["smoothness"]
    elif "roughness" in chans:
        smooth = 1.0 - chans["roughness"]
    else:
        smooth = np.full((h, w), d["smoothness"], dtype=np.float32)

    rgba = np.stack([get("metallic", d["metallic"]), get("ao", d["ao"]),
                     get("detail_mask", d["detail_mask"]), smooth], axis=-1)
    rgba = np.clip(rgba, 0.0, 1.0).astype(np.float32)

    name = os.path.splitext(os.path.basename(out))[0]
    img = bpy.data.images.new(name, width=w, height=h, alpha=True, float_buffer=CONFIG["bit_depth"] == "16")
    try:
        img.colorspace_settings.is_data = True
    except AttributeError:
        pass
    img.pixels.foreach_set(rgba.ravel())
    # Image.save() writes raw pixel data (no view transform), unlike save_render().
    img.filepath_raw = out
    img.file_format = "PNG"
    img.save()
    bpy.data.images.remove(img)
    print(f"WROTE {out} {w}x{h} R=Metallic G=AO B=DetailMask A=Smoothness inputs={sorted(chans)}")


main()
