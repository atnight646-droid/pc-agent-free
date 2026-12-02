/* Sakha 3D bot - a rounded robot head with real eyelids that blink.
 *
 * Built with three.js from a CDN. If the CDN is unreachable the 2D icon that is
 * already in the page simply stays visible, so nothing looks broken offline.
 */
const mount = document.querySelector("#bot3d");

if (mount) {
  const fallback = mount.querySelector(".bot2d");
  let THREE = null;
  try {
    THREE = await import("https://cdn.jsdelivr.net/npm/three@0.160.0/build/three.module.js");
  } catch (err) {
    THREE = null;
  }
  if (THREE) {
    try {
      start(THREE, mount, fallback);
    } catch (err) {
      if (fallback) fallback.style.display = "";
    }
  }
}

function roundedSlab(THREE, width, height, depth, radius, bevel = 0.1) {
  const shape = new THREE.Shape();
  const x = -width / 2;
  const y = -height / 2;
  shape.moveTo(x + radius, y);
  shape.lineTo(x + width - radius, y);
  shape.quadraticCurveTo(x + width, y, x + width, y + radius);
  shape.lineTo(x + width, y + height - radius);
  shape.quadraticCurveTo(x + width, y + height, x + width - radius, y + height);
  shape.lineTo(x + radius, y + height);
  shape.quadraticCurveTo(x, y + height, x, y + height - radius);
  shape.lineTo(x, y + radius);
  shape.quadraticCurveTo(x, y, x + radius, y);

  const geometry = new THREE.ExtrudeGeometry(shape, {
    depth,
    bevelEnabled: bevel > 0,
    bevelThickness: bevel,
    bevelSize: bevel,
    bevelSegments: 5,
    curveSegments: 20,
  });
  geometry.center();
  return geometry;
}

function start(THREE, mount, fallback) {
  const width = mount.clientWidth || 320;
  const height = mount.clientHeight || 320;

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(34, width / height, 0.1, 100);
  camera.position.set(0, 0.15, 7.2);

  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  renderer.setSize(width, height);
  if ("outputColorSpace" in renderer && THREE.SRGBColorSpace) {
    renderer.outputColorSpace = THREE.SRGBColorSpace;
  }
  renderer.domElement.style.display = "block";
  mount.appendChild(renderer.domElement);
  if (fallback) fallback.style.display = "none";

  /* ---------------- materials ---------------- */
  const white = new THREE.MeshStandardMaterial({
    color: 0xffffff, roughness: 0.32, metalness: 0.06,
  });
  const blue = new THREE.MeshStandardMaterial({
    color: 0x1a6bff, roughness: 0.45, metalness: 0.02,
  });
  const eyeMat = new THREE.MeshStandardMaterial({
    color: 0xf2f7ff, roughness: 0.25, metalness: 0.0,
    emissive: 0x6fa8ff, emissiveIntensity: 0.18,
  });

  /* ---------------- the bot ---------------- */
  const bot = new THREE.Group();
  scene.add(bot);

  const head = new THREE.Mesh(roundedSlab(THREE, 3.0, 2.5, 0.55, 0.62, 0.12), white);
  bot.add(head);

  const face = new THREE.Mesh(roundedSlab(THREE, 2.42, 1.92, 0.28, 0.52, 0.08), blue);
  face.position.z = 0.34;
  bot.add(face);

  const eyes = new THREE.Group();
  const eyeGeometry = roundedSlab(THREE, 0.46, 0.72, 0.14, 0.21, 0.05);
  for (const side of [-1, 1]) {
    const eye = new THREE.Mesh(eyeGeometry, eyeMat);
    eye.position.set(side * 0.52, 0.06, 0.52);
    eyes.add(eye);
  }
  bot.add(eyes);

  const earGeometry = roundedSlab(THREE, 0.34, 0.86, 0.34, 0.16, 0.06);
  for (const side of [-1, 1]) {
    const ear = new THREE.Mesh(earGeometry, white);
    ear.position.set(side * 1.62, -0.02, 0.02);
    bot.add(ear);
  }

  const antenna = new THREE.Group();
  const stem = new THREE.Mesh(new THREE.CylinderGeometry(0.045, 0.045, 0.46, 16), white);
  stem.position.y = 1.42;
  const ball = new THREE.Mesh(new THREE.SphereGeometry(0.17, 24, 18), white);
  ball.position.y = 1.72;
  antenna.add(stem, ball);
  bot.add(antenna);

  /* ---------------- lights ---------------- */
  scene.add(new THREE.HemisphereLight(0xdfeaff, 0x10203a, 1.05));
  const key = new THREE.DirectionalLight(0xffffff, 1.6);
  key.position.set(3, 5, 6);
  scene.add(key);
  const rim = new THREE.DirectionalLight(0x6fa8ff, 1.1);
  rim.position.set(-4, -2, -5);
  scene.add(rim);

  /* ---------------- behaviour ---------------- */
  const pointer = { x: 0, y: 0 };
  const look = { x: 0, y: 0 };
  const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  window.addEventListener("pointermove", (event) => {
    pointer.x = (event.clientX / window.innerWidth) * 2 - 1;
    pointer.y = (event.clientY / window.innerHeight) * 2 - 1;
  });

  let nextBlink = 1.6;
  let blinkT = -1;
  let doubleBlink = false;
  let winkSide = 0;
  const blinkDuration = 0.26;

  mount.addEventListener("click", () => {
    blinkT = 0;
    winkSide = Math.random() > 0.5 ? 1 : -1;
    if (Math.random() > 0.6) doubleBlink = true;
  });

  const clock = new THREE.Clock();

  function animate() {
    const dt = Math.min(clock.getDelta(), 0.05);
    const t = clock.elapsedTime;

    if (!reduceMotion) {
      // idle float + gentle breathing
      bot.position.y = Math.sin(t * 1.05) * 0.07;
      bot.scale.setScalar(1 + Math.sin(t * 1.6) * 0.006);

      // head follows the pointer, slowly
      look.x += (pointer.x * 0.26 - look.x) * 0.07;
      look.y += (pointer.y * 0.18 - look.y) * 0.07;
      bot.rotation.y = look.x;
      bot.rotation.x = look.y * 0.7;

      // eyelids
      nextBlink -= dt;
      if (nextBlink <= 0 && blinkT < 0) {
        blinkT = 0;
        winkSide = 0;
        doubleBlink = Math.random() > 0.72;
      }

      let open = 1;
      if (blinkT >= 0) {
        blinkT += dt;
        const p = blinkT / blinkDuration;
        if (p >= 1) {
          blinkT = -1;
          nextBlink = 2.4 + Math.random() * 4.2;
          if (doubleBlink) {
            doubleBlink = false;
            blinkT = 0;
            nextBlink = 0.22;
          }
        } else {
          open = p < 0.5 ? 1 - p * 1.84 : 0.08 + (p - 0.5) * 1.84;
        }
      }

      eyes.children.forEach((eye, index) => {
        const side = index === 0 ? -1 : 1;
        const closed = winkSide && winkSide === side ? 0.08 : open;
        eye.scale.y = Math.max(0.06, closed);
        eye.position.y = 0.06 + (1 - eye.scale.y) * 0.16;
      });

      // antenna sway
      antenna.rotation.z = Math.sin(t * 1.7) * 0.06 + look.x * 0.1;
    }

    renderer.render(scene, camera);
    requestAnimationFrame(animate);
  }

  function resize() {
    const w = mount.clientWidth || width;
    const h = mount.clientHeight || height;
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
    renderer.setSize(w, h);
  }

  window.addEventListener("resize", resize);
  animate();
}
