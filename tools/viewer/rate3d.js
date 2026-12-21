// 3D view of one rating item (rate.js loads this only when "3D" is pressed): the item's blocks and its terrain.
// viewer(container) -> {show(path | null, keepView), textures(on), textured}; keepView: leave the camera where it is (evolution.html Play); textured: an atlas was found; throws when WebGL is missing (the page then shows the picture).
import * as THREE from 'three';
import { OrbitControls } from './vendor/OrbitControls.js';
import { blockMeshes, loadAtlas, loadExport, setTextures, setTiles, tex, texturise } from './blocks.js';

export function viewer(view) {
  const renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  view.prepend(renderer.domElement);
  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0xb9d3e8);
  scene.add(new THREE.HemisphereLight(0xdde8ff, 0x6b5a40, 1.1));
  const sun = new THREE.DirectionalLight(0xfff2dd, 2.0);
  sun.position.set(-60, 200, -30);
  scene.add(sun);
  const camera = new THREE.PerspectiveCamera(45, 1, 0.5, 3000);
  const controls = new OrbitControls(camera, renderer.domElement);
  const box = new THREE.BoxGeometry(1, 1, 1);
  box.translate(0.5, 0.5, 0.5);
  const m4 = new THREE.Matrix4(), col = new THREE.Color();
  let group = null, dirty = true, token = 0;

  function build(meta, a) {
    const { W, D } = meta, C = W * D;
    const g = new THREE.Group();
    g.add(...blockMeshes(meta, a));
    let hmin = 255;
    for (let i = 0; i < C; i++) hmin = Math.min(hmin, a.cut[i]);
    const m = new THREE.InstancedMesh(box, texturise(new THREE.MeshLambertMaterial()), C);
    if (tex.atlas) setTiles(m, Array.from(a.tc, (k) => tex.atlas.terrain[k]));
    for (let i = 0; i < C; i++) {
      const x = Math.floor(i / D), z = i % D;
      m.setMatrixAt(i, m4.makeScale(1, a.cut[i] - hmin + 4, 1).setPosition(x - W / 2, hmin - 3, z - D / 2));
      m.setColorAt(i, col.set('#' + meta.terrain_palette[a.tc[i]]));
    }
    m.frustumCulled = false;
    g.add(m);
    return g;
  }

  function frame(meta, a) {
    const { W, D } = meta;
    const [cx, cy, cz] = meta.centre || [W / 2, 0, D / 2];
    let y0 = cy;
    if (!meta.centre) { y0 = 0; for (let i = 0; i < W * D; i++) y0 += a.h[i] / (W * D); }
    const top = meta.top ?? y0 + 20;
    const [fx, fz] = meta.front || [-0.6, 0.8];
    const r = Math.max(W, D, (top - y0) * 1.4) * (meta.centre ? 1.4 : 0.8);
    controls.target.set(cx - W / 2, (y0 + top) / 2, cz - D / 2);
    camera.position.set(cx - W / 2 + fx * r, (y0 + top) / 2 + r * 0.45, cz - D / 2 + fz * r);
    camera.far = r * 8;
    camera.updateProjectionMatrix();
    controls.update();
  }

  function resize() {
    const { clientWidth: w, clientHeight: h } = view;
    if (!w || !h) return;
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
    dirty = true;
  }
  new ResizeObserver(resize).observe(view);
  controls.addEventListener('change', () => { dirty = true; });
  controls.enableDamping = true;
  renderer.setAnimationLoop(() => {
    const moved = controls.update();
    if (!(moved || dirty)) return;
    dirty = false;
    renderer.render(scene, camera);
  });

  return {
    get textured() { return !!tex.atlas; },
    textures(on) { setTextures(on); dirty = true; },
    async show(path, keepView = false) {
      const mine = ++token;
      renderer.domElement.style.display = path ? 'block' : 'none';
      if (!path) return;
      const [{ meta, a }] = await Promise.all([loadExport(path), loadAtlas()]);
      if (mine !== token) return;                 // another item was opened while this one loaded
      if (group) { scene.remove(group); group.traverse((o) => { o.material?.dispose(); if (o.geometry !== box) o.geometry?.dispose(); }); }
      const first = !group;
      group = build(meta, a);
      scene.add(group);
      if (first || !keepView) frame(meta, a);
      resize();
    },
  };
}
