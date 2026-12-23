import * as THREE from 'three';
import { TTFLoader } from 'three/addons/loaders/TTFLoader.js';
import { Font } from 'three/addons/loaders/FontLoader.js';
import { TextGeometry } from 'three/addons/geometries/TextGeometry.js';
import { SVGLoader } from 'three/addons/loaders/SVGLoader.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';

const S = window.SPEC, W = S.width, H = S.height, D = S.duration;
const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
const out3 = x => 1 - Math.pow(1 - clamp(x), 3);
const back = x => { x = clamp(x); const c = 1.70158; return 1 + (c + 1) * Math.pow(x - 1, 3) + c * Math.pow(x - 1, 2); };
let seed = 7; const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;

// סידור חזותי לעברית: three.js מצייר משמאל לימין בלבד
export function visual(s) {
  if (!/[\u0590-\u05FF]/.test(s)) return s;
  const mir = { '(': ')', ')': '(', '[': ']', ']': '[', '<': '>', '>': '<' };
  const parts = s.match(/[A-Za-z0-9][A-Za-z0-9.,:%'&+\-]*(?:\s+[A-Za-z0-9][A-Za-z0-9.,:%'&+\-]*)*|[\s\S]/gu) || [];
  return parts.reverse().map(p => p.length === 1 ? (mir[p] || p) : p).join('');
}

const mats = {
  metal: c => new THREE.MeshStandardMaterial({ color: c, metalness: 1, roughness: .22 }),
  gold: () => new THREE.MeshStandardMaterial({ color: 0xffc552, metalness: 1, roughness: .2 }),
  chrome: () => new THREE.MeshStandardMaterial({ color: 0xffffff, metalness: 1, roughness: .05 }),
  plastic: c => new THREE.MeshPhysicalMaterial({ color: c, roughness: .35, clearcoat: 1 }),
  matte: c => new THREE.MeshStandardMaterial({ color: c, roughness: .9 }),
  glass: c => new THREE.MeshPhysicalMaterial({ color: c, roughness: .08, metalness: .1, transparent: true, opacity: .45, clearcoat: 1, side: THREE.DoubleSide }),
  neon: c => new THREE.MeshStandardMaterial({ color: 0x111111, emissive: c, emissiveIntensity: 2.2, roughness: .5 }),
  wire: c => new THREE.MeshBasicMaterial({ color: c, wireframe: true }),
};
const material = () => mats[S.material](new THREE.Color(S.color || '#ffffff'));

const scene = new THREE.Scene();
if (S.bg) scene.background = new THREE.Color(S.bg);
const cam = new THREE.PerspectiveCamera(35, W / H, .1, 500);
const R = new THREE.WebGLRenderer({ antialias: true, alpha: true, preserveDrawingBuffer: true, premultipliedAlpha: false });
R.setPixelRatio(1); R.setSize(W, H); R.toneMapping = THREE.ACESFilmicToneMapping;
document.body.append(R.domElement);
const root = new THREE.Group(); scene.add(root);
const viewH = 2 * 10 * Math.tan(THREE.MathUtils.degToRad(17.5)), viewW = viewH * W / H;
cam.position.z = 10;
const key = new THREE.DirectionalLight(0xffffff, 2.5); key.position.set(4, 6, 8); scene.add(key);
const rim = new THREE.DirectionalLight(new THREE.Color(S.accent || '#ff2d75'), 3); rim.position.set(-6, 2, -4); scene.add(rim);

const loadTex = async n => { const t = await new THREE.TextureLoader().loadAsync('/files/' + n); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 8; return t; };
function fitTo(g, fw, fh) {
  const b = new THREE.Box3().setFromObject(g), s = b.getSize(new THREE.Vector3()), c = b.getCenter(new THREE.Vector3());
  g.children.forEach(m => m.position.sub(c));
  g.scale.setScalar(Math.min(viewW * fw / s.x, viewH * fh / s.y));
}

// תנועות כניסה משותפות לטקסט וללוגו. k = התקדמות כניסה, q = זמן יחסי
const moves = {
  spin: (g, k) => { g.rotation.y = (1 - out3(k)) * Math.PI * 2; g.scale.multiplyScalar(back(k) || 1e-4); },
  flip: (g, k) => { g.rotation.x = (1 - back(k)) * Math.PI / 1.5; g.scale.multiplyScalar(out3(k * 2) || 1e-4); },
  zoom: (g, k) => { g.position.z = (1 - out3(k)) * -120; },
  rise: (g, k) => { g.position.y = (1 - back(k)) * -viewH; },
  slam: (g, k) => { const e = clamp(k * 1.6); g.position.z = (1 - e * e * e) * 9; g.position.x = e === 1 ? Math.sin(k * 90) * .06 * (1 - k) : 0; },
  orbit: (g, k, q) => { g.rotation.y = Math.sin(q * Math.PI * 2) * .6; g.scale.multiplyScalar(back(k) || 1e-4); },
};

let update = () => {};
const builders = {
  async text() {
    const data = await new TTFLoader().loadAsync(S.files && S.files.font ? '/files/font' : '/fonts/Heebo-Black.ttf');
    const font = new Font(data), lines = S.text.split('\n'), g = new THREE.Group(), m = material();
    const letters = [];
    lines.forEach((ln, i) => {
      const mk = s => new TextGeometry(s, { font, size: 1, depth: S.depth, curveSegments: 8, bevelEnabled: true, bevelThickness: .03, bevelSize: .015, bevelSegments: 3 });
      const v = visual(ln), scale = 1 / font.data.resolution, chars = [...v];
      let x = 0; const row = new THREE.Group();
      for (const ch of chars) {
        const gl = font.data.glyphs[ch] || font.data.glyphs['?'];
        if (!gl) continue;
        if (ch.trim()) { const me = new THREE.Mesh(mk(ch), m); me.position.x = x; row.add(me); letters.push(me); }
        x += gl.ha * scale;
      }
      row.children.forEach(c => { c.position.x -= x / 2; c.position.y -= i * 1.25; });
      while (row.children.length) g.add(row.children[0]);
    });
    if (!letters.length) throw new Error('אין בגופן אותיות מתאימות לטקסט');
    fitTo(g, .82, .5); root.add(g);
    const base = g.scale.x, pos = letters.map(l => l.position.clone());
    if (/[\u0590-\u05FF]/.test(S.text)) letters.reverse(), pos.reverse();
    update = t => {
      g.scale.setScalar(base); g.position.set(0, 0, 0); g.rotation.set(0, 0, 0);
      if (S.motion === 'letters') letters.forEach((l, i) => {
        const k = clamp((t - i * .06) / .6); l.position.copy(pos[i]); l.position.y += (1 - back(k)) * -4; l.rotation.x = (1 - out3(k)) * 3; l.visible = k > 0;
      });
      else moves[S.motion](g, clamp(t / Math.min(1, D * .4)), t / D);
      g.rotation.y += Math.sin(t * 1.2) * .12; exit(g, t);
    };
  },
  async logo() {
    const g = new THREE.Group();
    if (S.svg) {
      const r = await new SVGLoader().loadAsync('/files/logo');
      r.paths.forEach(p => {
        const st = p.userData.style, fill = st.fill && st.fill !== 'none';
        const m = S.original ? new THREE.MeshPhysicalMaterial({ color: fill ? p.color : new THREE.Color(st.stroke || '#fff'), roughness: .3, clearcoat: 1 }) : material();
        if (fill) SVGLoader.createShapes(p).forEach(sh => { const q = new THREE.ExtrudeGeometry(sh, { depth: S.depth * 40, bevelEnabled: true, bevelThickness: 1, bevelSize: .5, bevelSegments: 3 }); g.add(new THREE.Mesh(q, m)); });
        if (st.stroke && st.stroke !== 'none') p.subPaths.forEach(sp => { const q = SVGLoader.pointsToStroke(sp.getPoints(), st); if (q) g.add(new THREE.Mesh(q, m)); });
      });
      if (!g.children.length) throw new Error('לא נמצאו צורות בקובץ ה-SVG');
      g.children.forEach(m => { m.geometry.scale(1, -1, 1); const ix = m.geometry.index; if (ix) for (let i = 0; i < ix.count; i += 3) { const a = ix.getX(i); ix.setX(i, ix.getX(i + 1)); ix.setX(i + 1, a); }
        else { const flip = n => { const a = m.geometry.attributes[n]; if (!a) return; for (let i = 0; i < a.count; i += 3) for (let k = 0; k < a.itemSize; k++) { const q = a.getComponent(i, k); a.setComponent(i, k, a.getComponent(i + 1, k)); a.setComponent(i + 1, k, q); } }; ['position', 'normal', 'uv'].forEach(flip); }
        m.geometry.computeVertexNormals(); });
    } else {
      // לוגו PNG: שכבות צפופות יוצרות עובי
      const t = await loadTex('logo'), a = t.image.width / t.image.height, n = Math.max(2, Math.round(S.depth * 60));
      for (let i = 0; i < n; i++) {
        const face = i === n - 1 || i === 0;
        const m = new THREE.Mesh(new THREE.PlaneGeometry(4 * a, 4), new THREE.MeshStandardMaterial({ map: t, alphaTest: .5, side: THREE.DoubleSide, color: face ? 0xffffff : 0x777777, roughness: .35, metalness: face ? .1 : .8 }));
        m.position.z = i / (n - 1) * S.depth * 2; g.add(m);
      }
    }
    fitTo(g, .6, .4); root.add(g); const base = g.scale.x;
    update = t => { g.scale.setScalar(base); g.position.set(0, 0, 0); g.rotation.set(0, 0, 0); moves[S.motion](g, clamp(t / Math.min(1.2, D * .4)), t / D); g.rotation.y += Math.sin(t) * .15; exit(g, t); };
  },
  async card() {
    const a = S.aspect, h = Math.min(viewH * .62, viewW * .7 / a), w = h * a, r = h * .05, g = new THREE.Group();
    const sh = new THREE.Shape(); sh.moveTo(-w / 2 + r, -h / 2); sh.lineTo(w / 2 - r, -h / 2); sh.quadraticCurveTo(w / 2, -h / 2, w / 2, -h / 2 + r); sh.lineTo(w / 2, h / 2 - r); sh.quadraticCurveTo(w / 2, h / 2, w / 2 - r, h / 2); sh.lineTo(-w / 2 + r, h / 2); sh.quadraticCurveTo(-w / 2, h / 2, -w / 2, h / 2 - r); sh.lineTo(-w / 2, -h / 2 + r); sh.quadraticCurveTo(-w / 2, -h / 2, -w / 2 + r, -h / 2);
    const fg = new THREE.ShapeGeometry(sh, 12), p = fg.attributes.position, uv = fg.attributes.uv;
    for (let i = 0; i < p.count; i++) uv.setXY(i, p.getX(i) / w + .5, p.getY(i) / h + .5);
    const fm = new THREE.MeshBasicMaterial({ toneMapped: false });
    const face = new THREE.Mesh(fg, fm); face.position.z = .16;
    g.add(new THREE.Mesh(new THREE.ExtrudeGeometry(sh, { depth: .1, bevelThickness: .04, bevelSize: .04, bevelSegments: 3 }), mats.metal(new THREE.Color(S.color))), face); root.add(g);
    const n = S.frameCount; let last = -1;
    update = async t => {
      const i = Math.min(n - 1, Math.floor(t * S.fps));
      if (i !== last) { const old = fm.map; fm.map = await loadTex('f' + i); if (!old) fm.needsUpdate = true; old && old.dispose(); last = i; }
      const k = out3(t / Math.min(1, D * .3)), q = t / D; g.scale.setScalar(1); g.position.set(0, 0, 0); g.rotation.set(0, 0, 0);
      ({ float: () => { g.rotation.set(Math.sin(t * .9) * .12, Math.sin(t * .7) * .4, 0); g.position.y = Math.sin(t * 1.3) * .15; g.scale.setScalar(k || 1e-4); },
         spin: () => { g.rotation.y = (1 - k) * Math.PI * 2 + Math.sin(t) * .1; g.scale.setScalar(k || 1e-4); },
         tilt: () => { g.rotation.set(-.25 * (1 - q), .55 - q * 1.1, .06); },
         push: () => { g.position.z = -14 * (1 - k) + q * 1.5; g.rotation.y = (1 - k) * -1.2; } })[S.motion]();
      exit(g, t);
    };
  },
  async objects() {
    const geo = { cube: () => new THREE.BoxGeometry(1, 1, 1), sphere: () => new THREE.SphereGeometry(.65, 48, 32), torus: () => new THREE.TorusGeometry(.55, .22, 32, 96), knot: () => new THREE.TorusKnotGeometry(.45, .15, 160, 24), diamond: () => new THREE.OctahedronGeometry(.75), ring: () => new THREE.TorusGeometry(.65, .06, 24, 96), pyramid: () => new THREE.ConeGeometry(.7, 1, 4) }[S.shape];
    if (S.motion === 'tunnel') {
      const n = 40, gap = 1.6, m = material(), gg = new THREE.TorusGeometry(3, .06, 8, S.shape === 'cube' ? 4 : S.shape === 'pyramid' ? 3 : 64);
      const rs = [...Array(n)].map((_, i) => { const r = new THREE.Mesh(gg, m); root.add(r); return r; });
      update = t => rs.forEach((r, i) => { const z = (i * gap + t * 8 * S.speed) % (n * gap); r.position.z = z - n * gap + 10; r.rotation.z = r.position.z * .08 + t * .3; });
      return;
    }
    const m = material(), n = S.count, g = geo(), it = [...Array(n)].map((_, i) => {
      const o = new THREE.Mesh(g, m), s = n === 1 ? viewW * .32 : (.35 + rnd() * .5); o.scale.setScalar(s); root.add(o);
      const an = i * 2.399, rad = n === 1 ? 0 : Math.sqrt((i + .5) / n);
      return { o, x: Math.cos(an) * rad * viewW * .48, y: Math.sin(an) * rad * viewH * .48, z: n === 1 ? 0 : -rnd() * 6, p: rnd() * 6.28, v: .4 + rnd(), s };
    });
    update = t => { t *= S.speed; it.forEach(q => {
      q.o.rotation.set(t * q.v + q.p, t * q.v * 1.3 + q.p, 0); q.o.position.set(q.x, q.y, q.z);
      if (S.motion === 'float') q.o.position.y += Math.sin(t + q.p) * .35;
      if (S.motion === 'rain') q.o.position.y = viewH - ((q.p * 2 + t * q.v * 2.5) % (viewH * 2));
      if (S.motion === 'explode') { const e = out3(t / 1.2) * (1 + t * .05); q.o.position.multiplyScalar(n === 1 ? 1 : e * 1.4); q.o.scale.setScalar(q.s * Math.max(e, 1e-4)); }
    }); if (S.motion === 'orbit') root.rotation.y = t * .6; };
  },
};
function exit(g, t) { if (S.exit && t > D - .4) g.scale.multiplyScalar(Math.max(1e-4, 1 - out3((t - D + .4) / .4))); }

window.frame = async t => { await update(t); R.render(scene, cam); return R.domElement.toDataURL('image/png').split(',')[1]; };
try {
  scene.environment = new THREE.PMREMGenerator(R).fromScene(new RoomEnvironment(), .04).texture;
  await builders[S.kind](); await update(0); await update(D * .5);
  await R.compileAsync(scene, cam);
  let bad = 0; scene.updateMatrixWorld(true); scene.traverse(o => { if (!o.matrixWorld.elements.every(Number.isFinite)) bad++; });
  if (bad) throw new Error('ערכים לא תקינים בסצנה');
  let meshes = 0; scene.traverse(o => o.isMesh && meshes++);
  window.stats = { ok: true, meshes, visual: S.text ? visual(S.text) : undefined };
  window.ready = true;
} catch (e) { window.failed = String(e.stack || e); }
