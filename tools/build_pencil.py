#!/usr/bin/env python3
"""
Build-time pipeline for the pencil-sketch layered study.

The pencil drawing has continuous graphite tone, so it is not split by a
flat palette.  Instead the figure is traced into a few large paper plates
(hair, face, scarf, coat, fringe) and the sheet around it is rebuilt as
clean paper.  Each plate carries only its own region of the drawing, scaled
to its own depth by the viewer: head-on the plates tile the original, while
orbiting reveals real cut edges and parallax.

Outputs:
  assets/pencil/layers/<id>.png    plate textures (source pixels)
  assets/pencil/layers/paper.png   clean paper card revealed on explode
  assets/pencil/layers.json        contours + placement + depth metadata
  assets/pencil/debug_masks.png    colour mask map over the source (QA)
"""

import json
import os

import cv2
import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "pencil-sketch.jpeg")
OUT = os.path.join(ROOT, "assets", "pencil")
LAYER_DIR = os.path.join(OUT, "layers")

LAYERS = [
    # id, front z, extrusion depth, side colour
    ("fringe", 0.98, 0.045, "#9b968d"),
    ("scarf", 0.80, 0.055, "#a49f96"),
    ("face", 0.65, 0.050, "#b0aba2"),
    ("hair", 0.44, 0.065, "#928d84"),
    ("coat", 0.16, 0.070, "#98938a"),
    ("base", -0.30, 0.110, "#b8b3aa"),
    ("paper", -0.42, 0.080, "#b8b3aa"),
]

# ---------------------------------------------------------------- masks
# All coordinates refer to the 480 x 470 source.

HAIR_OUTER = [
    (0, 102), (0, 88), (10, 87), (20, 80), (31, 72), (44, 65), (58, 60),
    (72, 58), (86, 56), (98, 51), (110, 45), (121, 37), (132, 30),
    (141, 22), (150, 14), (158, 7), (164, 0), (170, 8), (176, 23),
    (182, 18), (188, 37), (194, 26), (201, 13), (207, 8), (212, 25),
    (218, 41), (224, 34), (230, 53), (238, 49), (244, 65), (252, 69),
    (258, 83), (266, 89), (272, 101), (280, 109), (288, 121), (296, 131),
    (303, 143), (311, 151), (318, 164), (325, 173), (335, 177),
    (323, 185), (333, 197), (318, 199), (327, 213), (311, 211),
    (319, 227), (301, 223), (307, 239), (291, 233), (295, 251),
    (279, 243), (281, 261), (265, 253), (269, 271), (253, 261),
    (255, 279), (239, 271), (241, 287), (225, 277), (221, 289),
    (206, 283), (201, 293), (186, 285), (181, 293), (166, 287),
    (161, 293), (146, 286), (141, 293), (126, 287), (119, 293),
    (103, 287), (96, 291), (81, 283), (71, 287), (56, 277), (46, 279),
    (31, 266), (21, 263), (13, 251), (6, 239), (2, 226), (0, 211),
]

FACE = [
    (52, 122), (55, 114), (62, 105), (72, 99), (82, 96), (92, 95),
    (102, 98), (110, 105), (116, 115), (122, 128), (128, 141),
    (135, 151), (142, 157), (150, 160), (160, 160), (170, 164),
    (180, 172), (188, 184), (194, 198), (196, 214), (195, 230),
    (190, 245), (182, 258), (172, 268), (162, 276), (152, 284),
    (145, 292), (150, 304), (162, 312), (170, 322), (168, 334),
    (155, 341), (138, 343), (120, 339), (103, 333), (90, 323),
    (78, 311), (68, 297), (58, 281), (50, 265), (44, 249), (40, 233),
    (37, 217), (36, 201), (37, 185), (40, 169), (43, 153), (46, 137),
]

BANGS = [
    [(36, 108), (45, 110), (48, 126), (46, 148), (42, 172), (36, 196),
     (33, 218), (35, 238), (44, 247), (35, 250), (24, 242), (20, 226),
     (23, 204), (27, 180), (31, 156), (34, 132)],
    [(104, 103), (114, 108), (122, 127), (128, 150), (135, 176),
     (142, 203), (150, 230), (158, 254), (166, 268), (155, 270),
     (147, 256), (139, 232), (132, 206), (125, 179), (118, 154),
     (110, 130), (104, 115)],
    [(164, 116), (176, 122), (184, 139), (190, 160), (198, 184),
     (207, 208), (216, 232), (224, 254), (231, 269), (220, 271),
     (210, 258), (201, 236), (192, 210), (184, 185), (177, 160),
     (170, 137)],
    [(230, 172), (238, 178), (242, 195), (246, 214), (252, 232),
     (257, 246), (248, 247), (241, 235), (235, 218), (230, 198)],
]

LEFT_LOCK = [
    (0, 100), (12, 102), (25, 108), (35, 118), (38, 136), (35, 160),
    (30, 184), (26, 208), (25, 230), (32, 248), (45, 257), (36, 261),
    (22, 253), (12, 239), (5, 221), (0, 201),
]

SCARF = [
    (87, 293), (97, 285), (111, 280), (128, 277), (146, 277),
    (164, 281), (180, 287), (195, 291), (210, 296), (225, 298),
    (239, 295), (253, 291), (267, 285), (281, 278), (294, 271),
    (307, 265), (320, 259), (334, 255), (348, 252), (362, 252),
    (374, 256), (383, 264), (389, 277), (388, 291), (381, 305),
    (371, 317), (359, 328), (345, 337), (329, 345), (311, 352),
    (291, 357), (271, 361), (251, 364), (231, 366), (211, 366),
    (191, 363), (171, 359), (153, 354), (137, 347), (125, 337),
    (113, 325), (103, 311), (94, 301), (88, 310), (84, 320),
    (86, 334), (93, 341), (100, 333), (100, 320), (96, 307),
]

COAT = [
    (86, 470), (83, 430), (86, 395), (92, 367), (101, 340), (112, 320),
    (126, 307), (142, 300), (160, 299), (180, 302), (200, 307),
    (220, 313), (240, 320), (260, 328), (280, 337), (300, 347),
    (320, 357), (340, 365), (360, 369), (380, 367), (399, 358),
    (418, 344), (437, 327), (455, 309), (472, 294), (480, 287),
    (480, 470),
]


def poly_mask(points, w, h):
    m = np.zeros((h, w), np.uint8)
    cv2.fillPoly(m, [np.array(points, np.int32)], 1)
    return m.astype(bool)


def build_masks(w, h):
    outer = poly_mask(HAIR_OUTER, w, h)
    face = poly_mask(FACE, w, h)
    scarf = poly_mask(SCARF, w, h)
    coat_full = poly_mask(COAT, w, h)
    fringe = poly_mask(LEFT_LOCK, w, h)
    for points in BANGS:
        fringe |= poly_mask(points, w, h)

    # keep the face hole enclosed so the extruded hair ring triangulates
    bridge = np.zeros((h, w), bool)
    bridge[285:301, 120:225] = True
    hair = (outer | bridge) & ~face & ~scarf & ~coat_full & ~fringe
    coat = coat_full & ~scarf & ~face & ~hair & ~fringe

    subject = outer | scarf | coat_full | face | fringe
    union = hair | scarf | face | coat | fringe
    fill = subject & ~union
    fill = cv2.dilate(fill.astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool)
    fill &= subject

    return {
        "fringe": fringe,
        "scarf": scarf,
        "face": face,
        "hair": hair,
        "coat": coat,
        "fill": fill,
    }


def approx(c, eps=0.75):
    a = cv2.approxPolyDP(c, eps, True).reshape(-1, 2)
    return a.astype(int).tolist()


def crop_texture(img, mask, pad=12):
    ys, xs = np.where(mask)
    x0, x1 = max(0, xs.min() - pad), min(img.shape[1], xs.max() + 1 + pad)
    y0, y1 = max(0, ys.min() - pad), min(img.shape[0], ys.max() + 1 + pad)
    sub_mask = mask[y0:y1, x0:x1]
    sub_img = img[y0:y1, x0:x1].copy()
    inv = sub_mask == 0
    if inv.any() and (~inv).any():
        _d, l2 = cv2.distanceTransformWithLabels(
            (1 - sub_mask).astype(np.uint8), cv2.DIST_L2, 5,
            labelType=cv2.DIST_LABEL_PIXEL
        )
        pts = np.argwhere(sub_mask == 1)
        l2d = np.zeros((len(pts) + 1, 2), dtype=np.int32)
        l2d[1:] = pts[:, ::-1]
        src = l2d[l2[inv]]
        sub_img[inv] = sub_img[src[:, 1], src[:, 0]]
    return sub_img, (x0, y0, x1 - x0, y1 - y0)



def make_paper(img, masks):
    h, w = img.shape[:2]
    subject = np.zeros((h, w), np.uint8)
    for m in masks.values():
        subject[m] = 255
    clean = cv2.dilate(subject, np.ones((17, 17), np.uint8)) == 0
    yy, xx = np.mgrid[0:h, 0:w]
    xn = xx.astype(np.float32) / w * 2 - 1
    yn = yy.astype(np.float32) / h * 2 - 1
    feats = np.stack([
        np.ones_like(xn), xn, yn, xn * yn, xn ** 2, yn ** 2,
    ], axis=-1)
    sample = clean[::2, ::2]
    A = feats[::2, ::2][sample]
    paper = np.empty((h, w, 3), np.float32)
    residual = np.empty((h, w, 3), np.float32)
    for ch in range(3):
        b = img[::2, ::2, ch].astype(np.float32)[sample]
        coef, *_ = np.linalg.lstsq(A, b, rcond=None)
        paper[..., ch] = feats @ coef
        residual[..., ch] = img[..., ch].astype(np.float32) - paper[..., ch]
    noise = residual[clean] * 0.5
    rng = np.random.default_rng(11)
    pick = rng.integers(0, len(noise), size=(h, w))
    paper += noise[pick].reshape(h, w, 3)
    paper = cv2.GaussianBlur(paper, (0, 0), 0.6)
    return np.clip(paper, 104, 204).astype(np.uint8)


def main():
    img = cv2.cvtColor(cv2.imread(SRC), cv2.COLOR_BGR2RGB)
    H, W = img.shape[:2]
    masks = build_masks(W, H)
    os.makedirs(LAYER_DIR, exist_ok=True)

    # the full drawing stays printed on the backing card; the cut plates
    # lift off it, so no seam can open onto empty paper. A clean-paper card
    # sits behind it and is revealed when the layers are exploded.
    base = img
    paper = make_paper(img, masks)

    manifest_layers = []
    for lid, z, depth, side in LAYERS:
        if lid == "paper":
            tex = paper
            box = (0, 0, W, H)
            shapes = [{
                "outer": [[0, 0], [W - 1, 0], [W - 1, H - 1], [0, H - 1]],
                "holes": [],
            }]
        elif lid == "base":
            tex = base
            box = (0, 0, W, H)
            shapes = [{
                "outer": [[0, 0], [W - 1, 0], [W - 1, H - 1], [0, H - 1]],
                "holes": [],
            }]
        else:
            m = masks[lid].astype(np.uint8)
            cnts, hier = cv2.findContours(m, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
            shapes = []
            tex, box = crop_texture(img, m.astype(bool))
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
                        if cv2.contourArea(cnts[child]) >= 50:
                            hole = approx(cnts[child])
                            if len(hole) >= 3:
                                holes.append(hole)
                        child = hier[child][0]
                    if len(outer) >= 3:
                        shapes.append({"outer": outer, "holes": holes})

        tex_name = f"{lid}.png"
        Image.fromarray(tex).save(os.path.join(LAYER_DIR, tex_name))
        x0, y0, cw, ch = box
        manifest_layers.append({
            "id": lid,
            "z": z,
            "depth": depth,
            "side": side,
            "texture": {
                "file": f"layers/{tex_name}",
                "x": int(x0), "y": int(y0), "w": int(cw), "h": int(ch),
            },
            "shapes": shapes,
        })

    tint = np.array([
        [231, 190, 80],   # fringe
        [112, 157, 202],  # scarf
        [133, 178, 118],  # face
        [214, 135, 100],  # hair
        [186, 140, 199],  # coat
    ], dtype=np.float32)
    debug = img.astype(np.float32) * 0.55
    for i, lid in enumerate(["fringe", "scarf", "face", "hair", "coat"]):
        m = masks[lid]
        debug[m] = debug[m] * 0.35 + tint[i] * 0.65
    debug = np.clip(debug, 0, 255).astype(np.uint8)
    Image.fromarray(debug).save(os.path.join(OUT, "debug_masks.png"))

    manifest = {
        "image": {"w": int(W), "h": int(H)},
        "background": {"z": -0.30, "color": "#a7a39b"},
        "layers": manifest_layers,
    }
    with open(os.path.join(OUT, "layers.json"), "w") as f:
        json.dump(manifest, f, indent=1)

    print("layers:", [(l["id"], len(l["shapes"])) for l in manifest_layers])
    print("saved", os.path.join(OUT, "layers.json"))


if __name__ == "__main__":
    main()
