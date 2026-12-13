# Sasuke — a layered paper study

An interactive Three.js diorama that rebuilds the [@lucasuchiha](https://www.instagram.com/lucasuchiha/) fan illustration as a stack of cut-paper plates. Head-on the scene is pixel-aligned with the source drawing; orbiting reveals the printed faces, the coloured cut edges and the parallax between the hand, cuff, hair, face and torso.

![Preview](docs/preview.webp)

## Run it

Everything needed at runtime lives in the repo, including a local copy of Three.js. There is no front-end build step and no network access required.

```bash
python3 -m http.server 8123
# open http://localhost:8123
```

Any static file server works. Opening `index.html` directly through `file://` will not work because the layer manifest and textures are fetched at runtime.

### Controls

| Input | Action |
| --- | --- |
| Drag | Orbit the stack (azimuth and pitch are deliberately clamped) |
| Scroll / pinch | Zoom |
| **Explode depth** | Fan the plates apart in depth |
| **Auto drift** | Slow breathing sway and bob |
| **Reset view** | Return to the front-on framing |

## How the plates are made

`tools/build_layers.py` is the offline half of the project. It reads `image.webp`, quantises it to the artwork's eight-colour palette, and assigns each connected region to one of five semantic plates:

`hand → cuff → hair → face → torso`

The assignment handles a few traps in the source: the background grey is also used for the eye whites (moved onto the face), for cuff shading (moved onto the cuff), and the ink outlines are biased toward the nearest artwork plate so the drawing's linework stays attached. Each plate is then:

1. Grown by 40 px underneath the plate in front of it, so orbits never open a hole onto the backdrop.
2. Cropped with 12 px of padding, with colours edge-extended into the padding so the cut sides sample sensible pixels.
3. Traced with OpenCV into simplified outer contours and holes.
4. Written to `assets/layers/<id>.png`, with its placement, depth, side colour and contours recorded in `assets/layers.json`.

The build also emits `signature.png` (alpha extracted from the grey background) and `shadow.png` (a softened silhouette used as a drawing shadow).

To regenerate the assets:

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python tools/build_layers.py
```

### Runtime

`main.js` turns every contour into an `ExtrudeGeometry` slab and remaps its UVs with a planar projection, so the printed face is exactly the source crop. Each plate sits at its own `z` and is scaled every frame by `(D − z) / D`, where `D` is the camera distance. That compensation keeps the front view registered with the original artwork while allowing a genuinely deep stack.

The printed faces use unlit `MeshBasicMaterial` to preserve the flat ink colours. Only the extruded sides use a three-step toon ramp, giving the cut edges a subtle paper feel. A tight 32° lens, soft hemisphere light, cast-shadow plate, grain and vignette finish the presentation.

## Project layout

```text
index.html              shell, HUD, import map
main.js                 Three.js scene, layers, controls, QA hooks
style.css               layout, HUD, loader, responsive rules
image.webp              source illustration
assets/
  layers.json           plate contours, placement, depth, side colour
  layers/*.png          edge-extended plate textures
  signature.png         transparent signature plate
  shadow.png            soft cast shadow
  debug_labels.png      flat-colour segmentation QA map
tools/build_layers.py   segmentation + contour + texture pipeline
vendor/                 local Three.js 0.160.0 and OrbitControls
requirements.txt        Python build dependencies
docs/preview.webp       page preview
```

## Development hooks

The scene exposes a small URL API and a debug handle for screenshots and visual QA.

- `?qa=1` hides the HUD, grain and vignette, freezes the intro and exposes `window.__diorama`.
- `?qa=1&yaw=0.34&pitch=0.06&zoom=1` sets a repeatable camera pose.
- `?qa=1&explode=1` opens at the exploded state.
- `?static=1` starts at the finished front-on framing without the intro (useful for layout screenshots).

The `qa` render is aligned with the source at a mean absolute pixel difference of roughly 3/255, with the residual concentrated on the cut edges and the soft shadow.

## Credits

Fan art study of an illustration by **@lucasuchiha**. Please credit the original artist if you share or adapt the piece. Built with [Three.js](https://threejs.org/) (MIT).
