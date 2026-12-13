import * as THREE from 'three';
import { OrbitControls } from './vendor/OrbitControls.js';

/* ------------------------------------------------------------------ *
 *  A layered paper-cut reconstruction of the @lucasuchiha drawing.
 *
 *  Every semantic region of the artwork is a real extruded slab of
 *  "paper", textured with the original pixels and lifted to its own
 *  depth. A long-lens camera + per-layer scale compensation keeps the
 *  front view pixel-aligned with the source illustration, while
 *  orbiting reveals the cut edges and parallax between the plates.
 * ------------------------------------------------------------------ */

const canvas = document.getElementById('scene');
const loader = document.getElementById('loader');

const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
const QUERY = new URLSearchParams(location.search);
const QA = QUERY.has('qa');
const STATIC = QUERY.has('static');
const STUDY = document.body.dataset.study || 'sasuke';
const PENCIL = STUDY === 'pencil';
const ASSET_ROOT = PENCIL ? './assets/pencil/' : './assets/';

let renderer;
try {
  renderer = new THREE.WebGLRenderer({
    canvas,
    antialias: true,
    alpha: false,
    powerPreference: 'high-performance',
  });
} catch (err) {
  loader.innerHTML = '<div class="loader-kicker">WebGL is unavailable on this device</div>';
  throw err;
}

renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.toneMapping = THREE.NoToneMapping;

const scene = new THREE.Scene();
scene.background = new THREE.Color(PENCIL ? 0xa7a39b : 0xcfcfcf);

const camera = new THREE.PerspectiveCamera(32, 1, 0.1, 120);
camera.position.set(0, 0, 24);

const controls = new OrbitControls(camera, renderer.domElement);
controls.enablePan = false;
controls.enableDamping = true;
controls.dampingFactor = 0.055;
controls.rotateSpeed = 0.55;
controls.zoomSpeed = 0.55;
controls.minPolarAngle = Math.PI / 2 - (PENCIL ? 0.19 : 0.24);
controls.maxPolarAngle = Math.PI / 2 + (PENCIL ? 0.13 : 0.17);
controls.minAzimuthAngle = PENCIL ? -0.31 : -0.46;
controls.maxAzimuthAngle = PENCIL ? 0.31 : 0.46;
controls.target.set(0, 0, 0);

/* ------------------------------------------------------------------ *
 *  Lights (only the paper edges are shaded — the printed faces stay
 *  flat like the original artwork)
 * ------------------------------------------------------------------ */

scene.add(new THREE.HemisphereLight(0xffffff, 0x8f8a84, 0.55));

const keyLight = new THREE.DirectionalLight(0xfff3e2, 1.05);
keyLight.position.set(-4.5, 6.5, 7);
scene.add(keyLight);

const rimLight = new THREE.DirectionalLight(0xd7e3ff, 0.4);
rimLight.position.set(5, -2, -5);
scene.add(rimLight);

/* ------------------------------------------------------------------ *
 *  Toon ramp for the cut edges
 * ------------------------------------------------------------------ */

function gradientMap() {
  const data = new Uint8Array([90, 160, 220, 255]);
  const tex = new THREE.DataTexture(data, data.length, 1, THREE.RedFormat);
  tex.minFilter = THREE.NearestFilter;
  tex.magFilter = THREE.NearestFilter;
  tex.needsUpdate = true;
  return tex;
}
const ramp = gradientMap();

/* ------------------------------------------------------------------ *
 *  Framing
 * ------------------------------------------------------------------ */

const SCALE = 0.01;        // 1 artwork pixel -> 0.01 world units
let ART_W = 8.6;
let ART_H = 8.49;
const MARGIN = 1.06;

let homeDistance = 24;

function fitDistance() {
  const half = THREE.MathUtils.degToRad(camera.fov) / 2;
  const tan = Math.tan(half);
  const fitH = (ART_H * MARGIN * 0.5) / tan;
  const fitW = (ART_W * MARGIN * 0.5) / (tan * camera.aspect);
  let dist = Math.max(fitH, fitW);

  // On square-ish desktop windows the art would otherwise run underneath the
  // HUD corners. Reserve a little side margin there, while leaving wide and
  // portrait layouts exactly as composed.
  if (window.innerWidth >= 700 && camera.aspect >= 0.8) {
    const widthFraction = camera.aspect > 1.45 ? 0.78 : 0.68;
    dist = Math.max(dist, ART_W / (2 * tan * camera.aspect * widthFraction));
  }
  return dist;
}

const character = new THREE.Group();
scene.add(character);

const meshLayers = [];
const spriteGroups = [];
let backingLayer = null;
const clock = new THREE.Clock();

const pointer = { x: 0, y: 0, tx: 0, ty: 0 };
window.addEventListener('pointermove', (e) => {
  pointer.tx = (e.clientX / window.innerWidth) * 2 - 1;
  pointer.ty = (e.clientY / window.innerHeight) * 2 - 1;
}, { passive: true });

/* ------------------------------------------------------------------ *
 *  Build
 * ------------------------------------------------------------------ */

const textureLoader = new THREE.TextureLoader();
const state = {
  explode: false,
  explodeT: 0,
  auto: false,
  autoT: 0,
  intro: 0,
  introDone: reduceMotion,
};

async function loadTexture(url) {
  const tex = await textureLoader.loadAsync(url);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.anisotropy = Math.min(8, renderer.capabilities.getMaxAnisotropy());
  tex.minFilter = THREE.LinearMipmapLinearFilter;
  tex.magFilter = THREE.LinearFilter;
  return tex;
}

async function build() {
  const manifest = await (await fetch(ASSET_ROOT + 'layers.json')).json();

  const W = manifest.image.w;
  const H = manifest.image.h;
  ART_W = W * SCALE;
  ART_H = H * SCALE;

  if (manifest.background && manifest.background.color) {
    scene.background.set(manifest.background.color);
  }

  async function addSprite(meta, z, extra = {}) {
    const texture = await loadTexture(ASSET_ROOT + meta.file);
    const group = new THREE.Group();
    group.position.z = z;
    group.userData.frontZ = z;
    const geo = new THREE.PlaneGeometry(meta.w * SCALE, meta.h * SCALE);
    const mat = new THREE.MeshBasicMaterial({
      map: texture,
      transparent: true,
      depthWrite: false,
      toneMapped: false,
      ...extra,
    });
    const mesh = new THREE.Mesh(geo, mat);
    mesh.position.set(
      (meta.x + meta.w / 2 - W / 2) * SCALE,
      (H / 2 - (meta.y + meta.h / 2)) * SCALE,
      0
    );
    group.add(mesh);
    scene.add(group);
    spriteGroups.push(group);
    return group;
  }

  if (manifest.shadow) await addSprite(manifest.shadow, manifest.shadow.z);
  if (manifest.signature) await addSprite(manifest.signature, manifest.signature.z);

  // ---- character plates
  const layerCount = manifest.layers.length;
  for (const [li, layer] of manifest.layers.entries()) {
    const texture = await loadTexture(ASSET_ROOT + layer.texture.file);

    const shapes = layer.shapes.map((s) => {
      const shape = new THREE.Shape();
      s.outer.forEach(([px, py], i) => {
        const x = (px - W / 2) * SCALE;
        const y = (H / 2 - py) * SCALE;
        if (i === 0) shape.moveTo(x, y);
        else shape.lineTo(x, y);
      });
      shape.closePath();
      for (const hole of s.holes) {
        const path = new THREE.Path();
        hole.forEach(([px, py], i) => {
          const x = (px - W / 2) * SCALE;
          const y = (H / 2 - py) * SCALE;
          if (i === 0) path.moveTo(x, y);
          else path.lineTo(x, y);
        });
        path.closePath();
        shape.holes.push(path);
      }
      return shape;
    });

    const geometry = new THREE.ExtrudeGeometry(shapes, {
      depth: layer.depth,
      bevelEnabled: false,
      curveSegments: 1,
      steps: 1,
    });

    // planar UVs that line up with the cropped texture
    const pos = geometry.attributes.position;
    const uv = new Float32Array(pos.count * 2);
    const t = layer.texture;
    for (let i = 0; i < pos.count; i++) {
      const px = pos.getX(i) / SCALE + W / 2;
      const py = H / 2 - pos.getY(i) / SCALE;
      uv[i * 2] = (px - t.x) / t.w;
      uv[i * 2 + 1] = 1 - (py - t.y) / t.h;
    }
    geometry.setAttribute('uv', new THREE.BufferAttribute(uv, 2));

    const isBacking = layer.id === 'base';
    const faceMat = new THREE.MeshBasicMaterial({
      map: texture,
      toneMapped: false,
      transparent: isBacking,
      opacity: 1,
      depthWrite: !isBacking,
    });
    const sideMat = PENCIL
      ? new THREE.MeshBasicMaterial({
          map: texture,
          color: 0xdadada,
          side: THREE.DoubleSide,
          transparent: isBacking,
          opacity: 1,
          depthWrite: !isBacking,
        })
      : new THREE.MeshToonMaterial({
          color: new THREE.Color(layer.side),
          gradientMap: ramp,
          toneMapped: false,
          side: THREE.DoubleSide,
        });

    const mesh = new THREE.Mesh(geometry, [faceMat, sideMat]);
    mesh.userData.baseZ = layer.z;
    mesh.userData.faceZ = layer.z;
    mesh.userData.depth = layer.depth;
    mesh.userData.id = layer.id;
    mesh.userData.explodeX = (li - (layerCount - 1) / 2) * 0.045;
    mesh.userData.explodeY = (li - (layerCount - 1) / 2) * -0.012;
    mesh.position.z = layer.z - layer.depth;
    mesh.renderOrder = 2;
    character.add(mesh);
    meshLayers.push(mesh);
  }

  // depth-explode targets
  const faceLayer = meshLayers.find((m) => m.userData.id === 'face' || m.userData.id === 'head');
  backingLayer = meshLayers.find((m) => m.userData.id === 'base');
  const faceZ = faceLayer ? faceLayer.userData.faceZ : 0;
  const explodeSpread = PENCIL ? 0.62 : 1.6;
  for (const m of meshLayers) {
    m.userData.explodeZ = m.userData.baseZ + (m.userData.baseZ - faceZ) * explodeSpread;
  }

  // ---- sizing
  camera.aspect = window.innerWidth / window.innerHeight;
  camera.updateProjectionMatrix();
  homeDistance = fitDistance();
  controls.minDistance = homeDistance * 0.62;
  controls.maxDistance = homeDistance * 1.5;

  if (reduceMotion || QA || STATIC) {
    state.introDone = true;
    state.intro = 1;
    camera.position.set(0, 0, homeDistance);
    controls.update();
  } else {
    camera.position.set(0.18, 0.1, homeDistance * 1.16);
    controls.update();
  }

  if (QA) {
    document.body.classList.add('qa');
    loader.classList.add('is-done');
    state.introDone = true;
    const yaw = parseFloat(QUERY.get('yaw') || '0');
    const pitch = parseFloat(QUERY.get('pitch') || '0');
    const zoom = parseFloat(QUERY.get('zoom') || '1');
    const d = homeDistance * zoom;
    camera.position.set(
      Math.sin(yaw) * Math.cos(pitch) * d,
      Math.sin(pitch) * d,
      Math.cos(yaw) * Math.cos(pitch) * d
    );
    controls.update();
    if (QUERY.has('explode')) {
      state.explode = true;
      state.explodeT = 1;
      for (const m of meshLayers) {
        m.position.set(m.userData.explodeX, m.userData.explodeY, m.userData.explodeZ - m.userData.depth);
      }
    }
    window.__diorama = { scene, camera, controls, state, meshLayers, spriteGroups, renderer };
  }

  requestAnimationFrame(() => {
    loader.classList.add('is-done');
  });

  start();
}

/* ------------------------------------------------------------------ *
 *  UI
 * ------------------------------------------------------------------ */

const explodeBtn = document.getElementById('explodeBtn');
const autoBtn = document.getElementById('autoBtn');
const resetBtn = document.getElementById('resetBtn');

function syncButton(btn, on, stateEl) {
  btn.setAttribute('aria-pressed', String(on));
  btn.querySelector('.state').textContent = stateEl;
}

explodeBtn.addEventListener('click', () => {
  state.explode = !state.explode;
  syncButton(explodeBtn, state.explode, state.explode ? 'on' : 'off');
});

autoBtn.addEventListener('click', () => {
  state.auto = !state.auto;
  syncButton(autoBtn, state.auto, state.auto ? 'on' : 'off');
});

let resetTween = null;
resetBtn.addEventListener('click', () => {
  const dir = new THREE.Vector3(0, 0, 1);
  resetTween = {
    t: 0,
    from: camera.position.clone(),
    fromTarget: controls.target.clone(),
    to: dir.multiplyScalar(homeDistance),
  };
  state.explode = false;
  syncButton(explodeBtn, false, 'off');
  state.auto = false;
  syncButton(autoBtn, false, 'off');
});

window.addEventListener('pointerdown', () => {
  if (!state.introDone) state.introDone = true;
  resetTween = null;
}, { passive: true });

/* ------------------------------------------------------------------ *
 *  Resize
 * ------------------------------------------------------------------ */

function onResize() {
  camera.aspect = window.innerWidth / window.innerHeight;
  camera.updateProjectionMatrix();

  const prevFit = homeDistance;
  const fraction = prevFit ? camera.position.length() / prevFit : 1;
  homeDistance = fitDistance();
  controls.minDistance = homeDistance * 0.62;
  controls.maxDistance = homeDistance * 1.5;

  if (!resetTween && state.introDone) {
    const dir = camera.position.clone().normalize();
    camera.position.copy(dir.multiplyScalar(homeDistance * THREE.MathUtils.clamp(fraction, 0.8, 1.45)));
    controls.update();
  } else if (!resetTween) {
    camera.position.set(0.18, 0.1, homeDistance * 1.16);
    controls.update();
  }

  renderer.setSize(window.innerWidth, window.innerHeight);
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
}

window.addEventListener('resize', onResize);
renderer.setSize(window.innerWidth, window.innerHeight);
onResize();

/* ------------------------------------------------------------------ *
 *  Loop
 * ------------------------------------------------------------------ */

function easeOutCubic(t) {
  return 1 - Math.pow(1 - t, 3);
}

function updateScaleCompensation() {
  const D = camera.position.distanceTo(controls.target);
  for (const m of meshLayers) {
    const frontZ = m.position.z + m.userData.depth;
    const s = (D - frontZ) / D;
    m.scale.set(s, s, 1);
  }
  for (const g of spriteGroups) {
    const s = (D - g.userData.frontZ) / D;
    g.scale.set(s, s, 1);
  }
}

function start() {
  const tmp = new THREE.Vector3();

  function frame() {
    requestAnimationFrame(frame);
    const dt = Math.min(clock.getDelta(), 0.05);
    const t = clock.elapsedTime;

    if (!state.introDone) {
      state.intro += dt / 2.4;
      if (state.intro >= 1) {
        state.intro = 1;
        state.introDone = true;
      }
      const e = easeOutCubic(state.intro);
      const dist = THREE.MathUtils.lerp(homeDistance * 1.16, homeDistance, e);
      const ang = THREE.MathUtils.lerp(0.03, 0, e);
      camera.position.set(Math.sin(ang) * dist * 0.35, 0.1 * (1 - e), Math.cos(ang) * dist);
      controls.update();
    }

    if (resetTween) {
      resetTween.t = Math.min(1, resetTween.t + dt / 0.9);
      const e = easeOutCubic(resetTween.t);
      camera.position.lerpVectors(resetTween.from, resetTween.to, e);
      controls.target.lerp(resetTween.fromTarget, 1 - e);
      if (resetTween.t >= 1) resetTween = null;
      controls.update();
    }

    // smooth explode / collapse
    const target = state.explode ? 1 : 0;
    state.explodeT += (target - state.explodeT) * Math.min(1, dt * 4.6);
    if (backingLayer) {
      const fade = THREE.MathUtils.smoothstep(state.explodeT, 0.08, 0.82);
      const opacity = 1 - fade;
      backingLayer.material[0].opacity = opacity;
      backingLayer.material[1].opacity = opacity;
      backingLayer.visible = opacity > 0.004;
    }
    for (const m of meshLayers) {
      const z = THREE.MathUtils.lerp(m.userData.baseZ, m.userData.explodeZ, state.explodeT);
      m.position.z = z - m.userData.depth;
      m.position.x = m.userData.explodeX * state.explodeT;
      m.position.y = m.userData.explodeY * state.explodeT;
    }

    // gentle live drift + pointer parallax
    const autoTarget = state.auto ? 1 : 0;
    state.autoT += (autoTarget - state.autoT) * Math.min(1, dt * 2.5);
    pointer.x += (pointer.tx - pointer.x) * Math.min(1, dt * 3.4);
    pointer.y += (pointer.ty - pointer.y) * Math.min(1, dt * 3.4);

    const targetRotY = pointer.x * (PENCIL ? 0.026 : 0.035)
      + Math.sin(t * 0.36) * (PENCIL ? 0.036 : 0.055) * state.autoT
      + state.explodeT * (PENCIL ? 0.10 : 0.24);
    const targetRotX = -pointer.y * (PENCIL ? 0.012 : 0.016)
      + Math.sin(t * 0.27 + 1.3) * (PENCIL ? 0.010 : 0.014) * state.autoT
      - state.explodeT * (PENCIL ? 0.022 : 0.035);
    character.rotation.y += (targetRotY - character.rotation.y) * Math.min(1, dt * 3.2);
    character.rotation.x += (targetRotX - character.rotation.x) * Math.min(1, dt * 3.2);
    character.position.y = Math.sin(t * 0.62) * 0.018 * state.autoT;

    controls.update();
    updateScaleCompensation();

    // slow breathing light for the cut edges
    keyLight.position.x = -4.5 + Math.sin(t * 0.18) * 1.2;
    rimLight.position.x = 5 + Math.cos(t * 0.15) * 1.1;

    renderer.render(scene, camera);
  }

  frame();
}

build().catch((err) => {
  console.error(err);
  loader.innerHTML = '<div class="loader-kicker">The plates failed to load</div>';
});
