#!/usr/bin/env python3
"""
Build-time pipeline for the layered cut-paper Three.js diorama.

Splits image.webp into semantic paper plates (hand, cuff, hair, face,
torso), extracts vector contours for extrusion, bakes edge-extended
textures for the exposed cut edges, and prepares the floating signature
and soft cast shadow.

Outputs:
  assets/layers/<id>.png     cropped, edge-extended plate textures
  assets/layers.json         contours + placement + depth metadata
  assets/signature.png       transparent artist signature
  assets/shadow.png          soft silhouette shadow plate
  assets/debug_labels.png    flat-colour layer map (QA)
"""

import json
import os

import cv2
import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "image.webp")
OUT = os.path.join(ROOT, "assets")
LAYER_DIR = os.path.join(OUT, "layers")

# ---------------------------------------------------------------- palette
PALETTE = np.array(
    [
        [207, 207, 207],  # 0 background / eye whites
        [0, 0, 0],        # 1 ink
        [54, 54, 54],     # 2 hair
        [235, 184, 162],  # 3 skin
        [206, 152, 138],  # 4 skin shade
        [18, 55, 107],    # 5 navy
        [15, 34, 60],     # 6 navy shade
        [248, 248, 248],  # 7 white cloth
    ],
    dtype=np.float32,
)
BG, INK, HAIR, SKIN, SKIN_SH, NAVY, NAVY_D, WHITE = range(8)

# front-to-back order. Every plate grows underneath the plates in front
# of it (UNDERLAP) so orbiting never opens a hole onto the backdrop.
LAYERS = [
    # id, front z, extrusion depth, side colour
    ("hand", 0.62, 0.16, "#6f4534"),
    ("cuff", 0.30, 0.12, "#081f3d"),
    ("hair", 0.02, 0.20, "#161619"),
    ("face", -0.28, 0.16, "#7d5141"),
    ("torso", -0.95, 0.34, "#071a35"),
]
LAYER_INDEX = {lid: i for i, (lid, *_rest) in enumerate(LAYERS)}
BG_LAYER = len(LAYERS)

MIN_AREA = 40
UNDERLAP = 40  # px of hidden overlap tucked behind the plate in front


def main():
    img = cv2.cvtColor(cv2.imread(SRC), cv2.COLOR_BGR2RGB)
    H, W = img.shape[:2]

    # -------------------------------------------------- nearest palette
    d = ((img[:, :, None, :].astype(np.float32) - PALETTE[None, None, :, :]) ** 2).sum(-1)
    label = d.argmin(-1).astype(np.uint8)

    # -------------------------------------------------- plateaus
    comp_layer = np.full((H, W), -1, dtype=np.int16)

    def comps(class_id):
        mask = (label == class_id).astype(np.uint8)
        n, cc, stats, cents = cv2.connectedComponentsWithStats(mask, 8)
        return cc, n, stats, cents

    # background -----------------------------------------------------
    # The background grey doubles as eye-whites and as shading inside the
    # white cuffs, so those plateaus are re-homed by position.
    cc, n, stats, cents = comps(BG)
    for k in range(1, n):
        if stats[k, cv2.CC_STAT_AREA] < MIN_AREA:
            continue
        cx, cy = cents[k]
        w, h = stats[k, cv2.CC_STAT_WIDTH], stats[k, cv2.CC_STAT_HEIGHT]
        is_eye_white = (520 < cx < 820 and 240 < cy < 360 and w < 60 and h < 60)
        is_cuff_grey = cy > 660 and (cx < 480 or cx > 560)
        if is_eye_white:
            comp_layer[cc == k] = LAYER_INDEX["face"]
        elif is_cuff_grey:
            comp_layer[cc == k] = LAYER_INDEX["cuff"]
        else:
            comp_layer[cc == k] = BG_LAYER

    # hair -----------------------------------------------------------
    cc, n, stats, _ = comps(HAIR)
    for k in range(1, n):
        if stats[k, cv2.CC_STAT_AREA] >= MIN_AREA:
            comp_layer[cc == k] = LAYER_INDEX["hair"]

    # white cloth ----------------------------------------------------
    cc, n, stats, _ = comps(WHITE)
    for k in range(1, n):
        if stats[k, cv2.CC_STAT_AREA] >= MIN_AREA:
            comp_layer[cc == k] = LAYER_INDEX["cuff"]

    # skin -----------------------------------------------------------
    for cid in (SKIN, SKIN_SH):
        cc, n, stats, cents = comps(cid)
        for k in range(1, n):
            if stats[k, cv2.CC_STAT_AREA] < MIN_AREA:
                continue
            cx, cy = cents[k]
            comp_layer[cc == k] = LAYER_INDEX["hand"] if cy > 540 else LAYER_INDEX["face"]

    # navy / navy shade ---------------------------------------------
    for cid in (NAVY, NAVY_D):
        cc, n, stats, cents = comps(cid)
        for k in range(1, n):
            if stats[k, cv2.CC_STAT_AREA] < MIN_AREA:
                continue
            cx, cy = cents[k]
            if cid == NAVY:
                is_wrist = (cy > 680 and (cx < 470 or cx > 600))
            else:
                is_wrist = (cx > 590 and cy > 700) or (250 < cx < 480 and 670 < cy < 780)
            comp_layer[cc == k] = LAYER_INDEX["cuff"] if is_wrist else LAYER_INDEX["torso"]

    # -------------------------------------------------- nearest fill
    unknown = (comp_layer < 0).astype(np.uint8)
    dist, lbl = cv2.distanceTransformWithLabels(
        unknown, cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL
    )
    zero_pts = np.argwhere(unknown == 0)
    lut = np.zeros(len(zero_pts) + 1, dtype=np.int16)
    for idx, (y, x) in enumerate(zero_pts, start=1):
        lut[idx] = comp_layer[y, x]
    snap = lut[lbl]
    snap[comp_layer >= 0] = comp_layer[comp_layer >= 0]

    # Bias ink towards nearby artwork plates so outlines stay attached.
    nonbg = np.where((snap != BG_LAYER), 1, 0).astype(np.uint8)
    dist_nb, lbl_nb = cv2.distanceTransformWithLabels(
        1 - nonbg, cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL
    )
    nb_pts = np.argwhere(nonbg == 1)
    lut_nb = np.zeros(len(nb_pts) + 1, dtype=np.int16)
    for idx, (y, x) in enumerate(nb_pts, start=1):
        lut_nb[idx] = snap[y, x]
    near_nb = lut_nb[lbl_nb]

    is_ink = label == INK
    pull = is_ink & (snap == BG_LAYER) & (dist_nb < 7.0)
    snap[pull] = near_nb[pull]
    comp_layer = snap

    # -------------------------------------------------- masks
    masks = {lid: (comp_layer == i) for i, (lid, *_r) in enumerate(LAYERS)}

    # Hidden underlap: each plate extends underneath the plates that sit in
    # front of it. Invisible head-on, it seals the joins when orbiting.
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * UNDERLAP + 1,) * 2)
    shapes_mask = {}
    for i, (lid, *_r) in enumerate(LAYERS):
        grown = cv2.dilate(masks[lid].astype(np.uint8), kernel).astype(bool)
        in_front = np.isin(comp_layer, list(range(i)))
        shapes_mask[lid] = masks[lid] | (grown & in_front)

    # -------------------------------------------------- textures
    os.makedirs(LAYER_DIR, exist_ok=True)
    PAD = 12
    manifest_layers = []
    for i, (lid, z, depth, side) in enumerate(LAYERS):
        m = masks[lid].astype(np.uint8)
        ys, xs = np.where(m)
        x0, x1 = max(0, xs.min() - PAD), min(W, xs.max() + 1 + PAD)
        y0, y1 = max(0, ys.min() - PAD), min(H, ys.max() + 1 + PAD)
        cw, ch = x1 - x0, y1 - y0

        # edge-extend the plate's colours into the padding
        sub_mask = m[y0:y1, x0:x1]
        sub_img = img[y0:y1, x0:x1].copy()
        inv = sub_mask == 0
        if inv.any() and (~inv).any():
            _d2, l2 = cv2.distanceTransformWithLabels(
                (1 - sub_mask).astype(np.uint8), cv2.DIST_L2, 5,
                labelType=cv2.DIST_LABEL_PIXEL
            )
            pts = np.argwhere(sub_mask == 1)  # row-major, matches label order
            l2d = np.zeros((len(pts) + 1, 2), dtype=np.int32)
            l2d[1:] = pts[:, ::-1]  # x, y
            src = l2d[l2[inv]]
            sub_img[inv] = sub_img[src[:, 1], src[:, 0]]

        sm = shapes_mask[lid].astype(np.uint8)
        cnts, hier = cv2.findContours(sm, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
        shapes = []
        if hier is not None:
            hier = hier[0]
            for ci, c in enumerate(cnts):
                if hier[ci][3] != -1:
                    continue
                if cv2.contourArea(c) < 60:
                    continue
                outer = approx(c)
                holes = []
                child = hier[ci][2]
                while child != -1:
                    if cv2.contourArea(cnts[child]) >= 40:
                        hole = approx(cnts[child])
                        if len(hole) >= 3:
                            holes.append(hole)
                    child = hier[child][0]
                if len(outer) >= 3:
                    shapes.append({"outer": outer, "holes": holes})

        tex_name = f"{lid}.png"
        Image.fromarray(sub_img).save(os.path.join(LAYER_DIR, tex_name))

        manifest_layers.append({
            "id": lid,
            "z": z,
            "depth": depth,
            "side": side,
            "texture": {"file": f"layers/{tex_name}", "x": int(x0), "y": int(y0),
                        "w": int(cw), "h": int(ch)},
            "shapes": shapes,
        })

    # -------------------------------------------------- signature sprite
    sig = dict(x=692, y=618, w=128, h=62)
    sig_img = img[sig["y"]:sig["y"] + sig["h"], sig["x"]:sig["x"] + sig["w"]].astype(np.int16)
    dark = 207 - sig_img.min(axis=2)
    alpha = np.clip(dark / 170.0 * 255.0, 0, 255).astype(np.uint8)
    sig_rgba = np.dstack([sig_img.astype(np.uint8), alpha])
    sig_rgba[alpha == 0][:, :3] = PALETTE[BG].astype(np.uint8)
    Image.fromarray(sig_rgba).save(os.path.join(OUT, "signature.png"))

    # -------------------------------------------------- shadow plate
    union = np.zeros((H, W), np.uint8)
    for lid in masks:
        union |= masks[lid].astype(np.uint8)
    shadow = cv2.GaussianBlur(union * 255, (0, 0), 14)
    shadow = np.clip(shadow.astype(np.float32) * 0.16, 0, 255).astype(np.uint8)
    ys, xs = np.where(shadow > 2)
    sx0, sx1 = max(0, xs.min() - 20), min(W, xs.max() + 21)
    sy0, sy1 = max(0, ys.min() - 20), min(H, ys.max() + 21)
    sw, sh = sx1 - sx0, sy1 - sy0
    sh_rgba = np.zeros((sh, sw, 4), np.uint8)
    sh_rgba[..., 0] = 24
    sh_rgba[..., 1] = 25
    sh_rgba[..., 2] = 31
    sh_rgba[..., 3] = shadow[sy0:sy1, sx0:sx1]
    Image.fromarray(sh_rgba).save(os.path.join(OUT, "shadow.png"))

    # -------------------------------------------------- QA
    tint = np.array([
        [255, 110, 90], [255, 210, 70], [130, 100, 255],
        [120, 220, 140], [80, 160, 255], [255, 255, 255],
    ], dtype=np.uint8)
    Image.fromarray(tint[np.clip(comp_layer, 0, len(tint) - 1)]).save(
        os.path.join(OUT, "debug_labels.png"))

    manifest = {
        "image": {"w": int(W), "h": int(H)},
        "layers": manifest_layers,
        "background": {"z": -2.42},
        "signature": {"file": "signature.png", "z": -2.28, **{k: int(v) for k, v in sig.items()}},
        "shadow": {"file": "shadow.png", "z": -2.30, "x": int(sx0), "y": int(sy0),
                   "w": int(sw), "h": int(sh)},
    }
    with open(os.path.join(OUT, "layers.json"), "w") as f:
        json.dump(manifest, f, indent=1)

    print("layers:", [(l["id"], len(l["shapes"])) for l in manifest_layers])
    print("saved", os.path.join(OUT, "layers.json"))


def approx(c, eps=0.65):
    a = cv2.approxPolyDP(c, eps, True).reshape(-1, 2)
    return a.astype(int).tolist()


if __name__ == "__main__":
    main()
