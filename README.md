# Sasuke — layered 3D studies

Two interactive Three.js dioramas built from two Sasuke drawings. Both are cut-paper reliefs: the artwork is split into semantic plates, each plate is extruded, and the camera is compensated so the head-on view stays registered with the original drawing while orbiting reveals real paper edges and depth.

| Study 01 — Paper | Study 02 — Pencil |
| --- | --- |
| [![Study 01 preview](docs/preview.webp)](index.html) | [![Study 02 preview](docs/pencil-preview.webp)](pencil.html) |
| Palette-segmented fan illustration | Hand-traced pencil relief |

## Run it

Everything needed at runtime lives in the repo, including a local copy of Three.js. There is no front-end build step and no network access required.

```bash
python3 -m http.server 8123
# Study 01: http://localhost:8123/
# Study 02: http://localhost:8123/pencil.html
```

Any static file server works. Opening the pages directly through `file://` will not work because the layer manifests and textures are fetched at runtime.

### Controls

| Input | Action |
| --- | --- |
| Drag | Orbit the stack (azimuth and pitch are deliberately clamped) |
| Scroll / pinch | Zoom |
| **Explode depth** | Fan the plates apart in depth |
| **Auto drift** | Slow breathing sway and bob |
| **Reset view** | Return to the front-on framing |

## Study 01 — paper-cut palette

`tools/build_layers.py` is the offline half of Study 01. It reads `image.webp`, quantises it to the artwork's eight-colour palette, and assigns each connected region to one of five semantic plates:

`hand → cuff → hair → face → torso`

The assignment handles a few traps in the source: the background grey is also used for the eye whites (moved onto the face), for cuff shading (moved onto the cuff), and the ink outlines are biased toward the nearest artwork plate so the drawing's linework stays attached. Each plate is then:

1. Grown by 40 px underneath the plate in front of it, so orbits never open a hole onto the backdrop.
2. Cropped with 12 px of padding, with colours edge-extended into the padding so the cut sides sample sensible pixels.
3. Traced with OpenCV into simplified outer contours and holes.
4. Written to `assets/layers/<id>.png`, with its placement, depth, side colour and contours recorded in `assets/layers.json`.

The build also emits `signature.png` (alpha extracted from the grey background) and `shadow.png` (a softened silhouette used as a drawing shadow).

## Study 02 — pencil relief

The pencil drawing has continuous graphite tone, so palette segmentation would shred the shading. Instead `tools/build_pencil.py` traces the figure by hand into large semantic plates and keeps each plate's original pixels:

`fringe → scarf → face → hair → coat → base → paper`

- Masks for the bangs, face, scarf, hair, coat and side lock are authored as polygons in the 480 × 470 source space. The script resolves overlaps, extracts contours and writes edge-extended textures just like Study 01.
- The `base` card is the complete original drawing. The raised plates sit on top of it, so a lifted edge can never expose empty paper — at most it reveals the original linework underneath.
- A second, clean `paper` card sits behind the base. During **Explode depth** the base fades out and this card is revealed, so the plates read as separate cut-outs floating above a blank sheet instead of a duplicated drawing.
- Depths are compressed (front plate at `z = 0.98`, back at `-0.42`) and the explode spread is smaller than Study 01's, keeping the head-on view faithful while still giving a clear parallax.

The front view is registered against the source at a mean absolute pixel difference of about 1/255 over the artwork; the residual is concentrated on the cut edges and the paper grain.

### Rebuilding the assets

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python tools/build_layers.py
.venv/bin/python tools/build_pencil.py
```

Both scripts are deterministic and only depend on the source images in the repo.

## Project layout

```text
index.html               Study 01 shell, HUD, import map
pencil.html              Study 02 shell, HUD, import map
main.js                  shared Three.js scene, layers, controls, QA hooks
style.css                layout, HUD, loader, theme + responsive rules
image.webp               Study 01 source illustration
pencil-sketch.jpeg       Study 02 source drawing
assets/
  layers.json            Study 01 plate contours, placement, depth, side colour
  layers/*.png           Study 01 edge-extended plate textures
  signature.png          transparent signature plate
  shadow.png             soft cast shadow
  debug_labels.png       Study 01 flat-colour segmentation QA map
  pencil/
    layers.json          Study 02 plate contours, placement, depth
    layers/*.png         Study 02 plate textures + full-drawing base + paper
    debug_masks.png      Study 02 colour mask QA map
tools/build_layers.py    Study 01 segmentation + contour + texture pipeline
tools/build_pencil.py    Study 02 hand-traced masks + texture pipeline
vendor/                  local Three.js 0.160.0 and OrbitControls
requirements.txt         Python build dependencies
docs/preview.webp        Study 01 page preview
docs/pencil-preview.webp Study 02 page preview
```

## Runtime

`main.js` turns every contour into an `ExtrudeGeometry` slab and remaps its UVs with a planar projection, so the printed face is exactly the source crop. Each plate sits at its own `z` and is scaled every frame by `(D − z) / D`, where `D` is the camera distance. That compensation keeps the front view registered with the original artwork while allowing a genuinely deep stack.

The printed faces use unlit `MeshBasicMaterial` to preserve the flat ink and graphite. Study 01 gives the extruded sides a three-step toon ramp; Study 02 lightens the sides with the plate texture already baked in, producing a pale torn-paper edge. A tight 32° lens, soft hemisphere light, grain and vignette finish the presentation.

The page reads `body[data-study="pencil"]` to pick the asset root, palette and pencil-specific camera clamps and explode behaviour from the same scene code.

## Development hooks

The scene exposes a small URL API and a debug handle for screenshots and visual QA.

- `?qa=1` hides the HUD, grain and vignette, freezes the intro and exposes `window.__diorama`.
- `?qa=1&yaw=0.34&pitch=0.06&zoom=1` sets a repeatable camera pose.
- `?qa=1&explode=1` opens at the exploded state.
- `?static=1` starts at the finished front-on framing without the intro (useful for layout screenshots).

## Credits

Fan art study of an illustration by **@lucasuchiha**, plus a second study from a pencil sketch. Please credit the original artists if you share or adapt the pieces. Built with [Three.js](https://threejs.org/) (MIT).
