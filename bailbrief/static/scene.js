const art = document.querySelector(".hero-art");
const fallback = document.querySelector("#scale-fallback");
const canvas = document.querySelector("#scale-scene");
const motion = matchMedia("(prefers-reduced-motion: reduce)");

function drawFallback() {
  const { width, height } = art.getBoundingClientRect();
  const ratio = Math.min(devicePixelRatio || 1, 1.5);
  fallback.width = width * ratio;
  fallback.height = height * ratio;
  const context = fallback.getContext("2d");
  if (!context) return;
  const scale = Math.min(width / 420, height / 330);
  context.scale(ratio, ratio);
  context.translate(width / 2, height / 2);
  context.scale(scale, scale);
  context.strokeStyle = "#b5d0bd28";
  context.lineWidth = 1;
  for (const radius of [95, 122, 149]) {
    context.beginPath();
    context.arc(0, -8, radius, 0, Math.PI * 2);
    context.stroke();
  }
  context.strokeStyle = "#edcb85";
  context.lineWidth = 4;
  context.lineCap = "round";
  context.beginPath();
  context.moveTo(-97, -66);
  context.lineTo(97, -66);
  context.moveTo(0, -93);
  context.lineTo(0, 100);
  context.moveTo(-52, 102);
  context.lineTo(52, 102);
  context.stroke();
  for (const x of [-97, 97]) {
    context.beginPath();
    context.moveTo(x, -64);
    context.lineTo(x - 37, 29);
    context.quadraticCurveTo(x, 60, x + 37, 29);
    context.lineTo(x, -64);
    context.moveTo(x - 37, 29);
    context.lineTo(x + 37, 29);
    context.stroke();
  }
}

const fallbackResize = new ResizeObserver(drawFallback);
fallbackResize.observe(art);

async function enableScene() {
  if (motion.matches || !("WebGL2RenderingContext" in window)) return;
  const THREE = await import("https://cdn.jsdelivr.net/npm/three@0.180.0/build/three.module.js");
  if (motion.matches) return;
  const renderer = new THREE.WebGLRenderer({ canvas, alpha: true, antialias: true, powerPreference: "low-power" });
  renderer.setPixelRatio(Math.min(devicePixelRatio || 1, 1.5));
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.35;
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(33, 1, 0.1, 35);
  camera.position.set(4.1, 2.5, 10.8);
  camera.lookAt(0, 0, 0);
  scene.add(new THREE.HemisphereLight(0xfff1d0, 0x344f46, 3.1));
  const key = new THREE.DirectionalLight(0xffdf9d, 4.2);
  key.position.set(-3, 5, 6);
  const fill = new THREE.DirectionalLight(0xb6e1c8, 2.5);
  fill.position.set(3, 1, -4);
  scene.add(key, fill);

  const brass = new THREE.MeshStandardMaterial({ color: 0xe4b968, metalness: 0.64, roughness: 0.29 });
  const dark = new THREE.MeshStandardMaterial({ color: 0x264a40, metalness: 0.26, roughness: 0.48 });
  const paper = new THREE.MeshStandardMaterial({ color: 0xf7e9c9, roughness: 0.8 });
  const assembly = new THREE.Group();
  scene.add(assembly);

  function mesh(geometry, material, x, y, z, parent = assembly) {
    const shape = new THREE.Mesh(geometry, material);
    shape.position.set(x, y, z);
    parent.add(shape);
    return shape;
  }
  function rod(start, end, radius, parent) {
    const from = new THREE.Vector3(...start);
    const to = new THREE.Vector3(...end);
    const middle = from.clone().lerp(to, 0.5);
    const cylinder = mesh(new THREE.CylinderGeometry(radius, radius, from.distanceTo(to), 10), brass,
      middle.x, middle.y, middle.z, parent);
    cylinder.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), to.sub(from).normalize());
  }

  mesh(new THREE.CylinderGeometry(0.78, 0.95, 0.22, 48), dark, 0, -1.63, 0);
  mesh(new THREE.CylinderGeometry(0.75, 0.81, 0.06, 48), brass, 0, -1.48, 0);
  mesh(new THREE.CylinderGeometry(0.13, 0.2, 2.66, 32), brass, 0, -0.11, 0);
  mesh(new THREE.SphereGeometry(0.22, 24, 12), brass, 0, 1.32, 0);
  const beam = new THREE.Group();
  beam.position.y = 1;
  assembly.add(beam);
  rod([-1.68, 0, 0], [1.68, 0, 0], 0.058, beam);
  for (const x of [-1.68, 1.68]) {
    mesh(new THREE.SphereGeometry(0.11, 18, 12), brass, x, 0, 0, beam);
    for (const angle of [0, (2 * Math.PI) / 3, (4 * Math.PI) / 3]) {
      rod([x, 0, 0], [x + 0.53 * Math.cos(angle), -1.33, 0.53 * Math.sin(angle)], 0.013, beam);
    }
    const profile = [new THREE.Vector2(0, 0), new THREE.Vector2(0.24, 0.015),
      new THREE.Vector2(0.43, 0.085), new THREE.Vector2(0.54, 0.16)];
    const bowl = new THREE.MeshStandardMaterial({ color: 0xe5bc6c, metalness: 0.62, roughness: 0.32, side: THREE.DoubleSide });
    mesh(new THREE.LatheGeometry(profile, 40), bowl, x, -1.48, 0, beam);
  }

  const sheets = [[-2.25, 1.05, -0.8, -0.35], [2.55, -0.63, -0.55, 0.26]];
  const documents = sheets.map(([x, y, z, turn]) => {
    const sheet = mesh(new THREE.BoxGeometry(0.58, 0.78, 0.016), paper, x, y, z);
    sheet.rotation.set(-0.28, turn, turn);
    for (let line = 0; line < 4; line++) {
      mesh(new THREE.BoxGeometry(line === 3 ? 0.23 : 0.38, 0.014, 0.002), dark, -0.02, 0.19 - 0.115 * line, 0.01, sheet);
    }
    return { sheet, y };
  });

  function resize() {
    const { width, height } = art.getBoundingClientRect();
    camera.aspect = width / Math.max(height, 1);
    camera.position.z = camera.aspect < 1.06 ? 13.5 : 11;
    camera.updateProjectionMatrix();
    renderer.setSize(width, height, false);
  }
  const sizeObserver = new ResizeObserver(resize);
  sizeObserver.observe(art);
  resize();
  let visible = true;
  let tilt = 0;
  const visibilityObserver = new IntersectionObserver(([entry]) => { visible = entry.isIntersecting; });
  visibilityObserver.observe(art);
  art.addEventListener("pointermove", (event) => {
    const rectangle = art.getBoundingClientRect();
    tilt = ((event.clientX - rectangle.left) / rectangle.width - 0.5) * 0.22;
  });
  art.addEventListener("pointerleave", () => { tilt = 0; });

  canvas.hidden = false;
  fallback.hidden = true;
  renderer.setAnimationLoop((milliseconds) => {
    if (!visible || document.hidden || motion.matches) return;
    const seconds = milliseconds / 1000;
    beam.rotation.z += (tilt + Math.sin(seconds * 1.25) * 0.035 - beam.rotation.z) * 0.075;
    assembly.rotation.y += (-tilt * 1.4 - assembly.rotation.y) * 0.06;
    documents.forEach(({ sheet, y }, index) => {
      sheet.position.y = y + Math.sin(seconds * 1.1 + index * 2.3) * 0.12;
    });
    renderer.render(scene, camera);
  });
  function showFallback() {
    canvas.hidden = true;
    fallback.hidden = false;
    renderer.setAnimationLoop(null);
    sizeObserver.disconnect();
    visibilityObserver.disconnect();
  }
  canvas.addEventListener("webglcontextlost", showFallback, { once: true });
  motion.addEventListener("change", () => { if (motion.matches) showFallback(); });
  try {
    const { gsap } = await import("https://cdn.jsdelivr.net/npm/gsap@3.13.0/index.js");
    if (!motion.matches) gsap.from(canvas, { opacity: 0, duration: 0.7 });
  } catch {
    // The scene and search remain usable if the animation library is unavailable.
  }
}

enableScene().catch(() => {
  canvas.hidden = true;
  fallback.hidden = false;
});
