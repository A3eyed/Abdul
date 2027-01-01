import * as THREE from "three";

const STATE_COLORS = {
  idle: { core: 0x7ef6ff, halo: 0x1ad4ff, accent: 0xd7fbff },
  listening: { core: 0xb8fff4, halo: 0x3dffd2, accent: 0xffffff },
  thinking: { core: 0xffd27a, halo: 0xffb347, accent: 0xfff1c9 },
  speaking: { core: 0x9af7ff, halo: 0x4de4ff, accent: 0xd8fbff },
};

function fibonacciSphere(count, radius) {
  const positions = new Float32Array(count * 3);
  const seeds = new Float32Array(count);
  const golden = Math.PI * (3 - Math.sqrt(5));
  for (let i = 0; i < count; i += 1) {
    const y = 1 - (i / Math.max(count - 1, 1)) * 2;
    const r = Math.sqrt(Math.max(0, 1 - y * y));
    const theta = golden * i;
    positions[i * 3] = Math.cos(theta) * r * radius;
    positions[i * 3 + 1] = y * radius;
    positions[i * 3 + 2] = Math.sin(theta) * r * radius;
    seeds[i] = Math.random();
  }
  return { positions, seeds };
}

function makeGlowTexture() {
  const size = 64;
  const canvas = document.createElement("canvas");
  canvas.width = size;
  canvas.height = size;
  const ctx = canvas.getContext("2d");
  const gradient = ctx.createRadialGradient(32, 32, 0, 32, 32, 32);
  gradient.addColorStop(0, "rgba(230,255,255,0.95)");
  gradient.addColorStop(0.22, "rgba(140,235,255,0.55)");
  gradient.addColorStop(0.5, "rgba(40,180,230,0.16)");
  gradient.addColorStop(1, "rgba(0,0,0,0)");
  ctx.fillStyle = gradient;
  ctx.fillRect(0, 0, size, size);
  const texture = new THREE.CanvasTexture(canvas);
  texture.needsUpdate = true;
  return texture;
}

export class GideonCore {
  constructor(canvas, options = {}) {
    this.canvas = canvas;
    this.lowPower = Boolean(options.lowPower);
    this.reducedMotion = Boolean(options.reducedMotion);
    this.state = "idle";
    this.amplitude = 0;
    this.pulse = 0;
    this.targetPulse = 0;
    this.running = false;
    this.failed = false;
    this.clock = new THREE.Clock();
    this.frame = 0;
    this.fpsCap = this.lowPower ? 30 : 50;
    this.lastFrame = 0;

    try {
      this.renderer = new THREE.WebGLRenderer({
        canvas,
        antialias: !this.lowPower,
        alpha: true,
        powerPreference: this.lowPower ? "low-power" : "default",
      });
    } catch (err) {
      this.failed = true;
      this.error = err;
      return;
    }

    this.scene = new THREE.Scene();
    this.camera = new THREE.PerspectiveCamera(42, 1, 0.1, 40);
    this.camera.position.set(0, 0.08, 5.15);
    this.group = new THREE.Group();
    this.scene.add(this.group);
    this.glowMap = makeGlowTexture();
    this.build();
    this.resize();
    this.applyState("idle");
  }

  particleCount() {
    if (this.reducedMotion) return 240;
    if (this.lowPower) return 360;
    return 720;
  }

  build() {
    const count = this.particleCount();
    const { positions, seeds } = fibonacciSphere(count, 1.18);
    this.basePositions = positions.slice();
    const geometry = new THREE.BufferGeometry();
    geometry.setAttribute("position", new THREE.BufferAttribute(positions, 3));
    geometry.setAttribute("seed", new THREE.BufferAttribute(seeds, 1));
    this.particleMat = new THREE.ShaderMaterial({
      transparent: true,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
      uniforms: {
        uTime: { value: 0 },
        uPulse: { value: 0 },
        uAmp: { value: 0 },
        uColor: { value: new THREE.Color(STATE_COLORS.idle.core) },
        uSize: { value: this.lowPower ? 3.4 : 4.1 },
        uMap: { value: this.glowMap },
      },
      vertexShader: `
        attribute float seed;
        uniform float uTime;
        uniform float uPulse;
        uniform float uAmp;
        uniform float uSize;
        varying float vSeed;
        void main() {
          vSeed = seed;
          vec3 p = position;
          float wobble = sin(uTime * 1.4 + seed * 12.0) * 0.025;
          float swell = 1.0 + uPulse * 0.08 + uAmp * 0.12;
          p *= swell + wobble;
          vec4 mv = modelViewMatrix * vec4(p, 1.0);
          gl_PointSize = uSize * (1.0 + uAmp * 0.35 + uPulse * 0.22) * (180.0 / -mv.z);
          gl_Position = projectionMatrix * mv;
        }
      `,
      fragmentShader: `
        uniform vec3 uColor;
        uniform sampler2D uMap;
        varying float vSeed;
        void main() {
          vec4 sprite = texture2D(uMap, gl_PointCoord);
          float twinkle = 0.55 + 0.25 * sin(vSeed * 40.0);
          gl_FragColor = vec4(uColor, 0.82) * sprite * twinkle;
        }
      `,
    });
    this.particles = new THREE.Points(geometry, this.particleMat);
    this.group.add(this.particles);

    this.coreMesh = new THREE.Mesh(
      new THREE.SphereGeometry(0.28, this.lowPower ? 16 : 28, this.lowPower ? 16 : 28),
      new THREE.MeshBasicMaterial({
        color: STATE_COLORS.idle.halo,
        transparent: true,
        opacity: 0.08,
        blending: THREE.AdditiveBlending,
        depthWrite: false,
      })
    );
    this.group.add(this.coreMesh);

    this.wire = new THREE.Mesh(
      new THREE.IcosahedronGeometry(1.22, this.lowPower ? 1 : 2),
      new THREE.MeshBasicMaterial({
        color: STATE_COLORS.idle.accent,
        wireframe: true,
        transparent: true,
        opacity: 0.28,
      })
    );
    this.group.add(this.wire);

    this.rings = [];
    const ringCount = this.lowPower ? 2 : 3;
    for (let i = 0; i < ringCount; i += 1) {
      const ring = new THREE.Mesh(
        new THREE.TorusGeometry(1.48 + i * 0.16, 0.012, 8, this.lowPower ? 48 : 80),
        new THREE.MeshBasicMaterial({
          color: STATE_COLORS.idle.halo,
          transparent: true,
          opacity: 0.55 - i * 0.12,
          blending: THREE.AdditiveBlending,
          depthWrite: false,
        })
      );
      ring.rotation.x = Math.PI / 2.4 + i * 0.35;
      ring.rotation.y = i * 0.4;
      this.group.add(ring);
      this.rings.push(ring);
    }

    if (!this.lowPower && !this.reducedMotion) {
      this.links = this.buildLinks(positions, count);
      this.group.add(this.links);
    }

    const halo = fibonacciSphere(this.lowPower ? 80 : 180, 1.85);
    const haloGeo = new THREE.BufferGeometry();
    haloGeo.setAttribute("position", new THREE.BufferAttribute(halo.positions, 3));
    this.halo = new THREE.Points(
      haloGeo,
      new THREE.PointsMaterial({
        map: this.glowMap,
        color: STATE_COLORS.idle.halo,
        size: 0.028,
        transparent: true,
        opacity: 0.38,
        blending: THREE.AdditiveBlending,
        depthWrite: false,
      })
    );
    this.group.add(this.halo);

    this.pulseRing = new THREE.Mesh(
      new THREE.RingGeometry(1.05, 1.08, 64),
      new THREE.MeshBasicMaterial({
        color: STATE_COLORS.idle.accent,
        transparent: true,
        opacity: 0,
        side: THREE.DoubleSide,
        blending: THREE.AdditiveBlending,
        depthWrite: false,
      })
    );
    this.group.add(this.pulseRing);
  }

  buildLinks(positions, count) {
    const maxLinks = 220;
    const verts = [];
    const step = Math.max(1, Math.floor(count / 90));
    for (let i = 0; i < count && verts.length / 6 < maxLinks; i += step) {
      const ax = positions[i * 3];
      const ay = positions[i * 3 + 1];
      const az = positions[i * 3 + 2];
      for (let j = i + step; j < count && verts.length / 6 < maxLinks; j += step) {
        const dx = ax - positions[j * 3];
        const dy = ay - positions[j * 3 + 1];
        const dz = az - positions[j * 3 + 2];
        if (dx * dx + dy * dy + dz * dz < 0.16) {
          verts.push(ax, ay, az, positions[j * 3], positions[j * 3 + 1], positions[j * 3 + 2]);
        }
      }
    }
    const geometry = new THREE.BufferGeometry();
    geometry.setAttribute("position", new THREE.Float32BufferAttribute(verts, 3));
    const material = new THREE.LineBasicMaterial({
      color: STATE_COLORS.idle.halo,
      transparent: true,
      opacity: 0.22,
      blending: THREE.AdditiveBlending,
    });
    return new THREE.LineSegments(geometry, material);
  }

  applyState(state) {
    this.state = STATE_COLORS[state] ? state : "idle";
    const palette = STATE_COLORS[this.state];
    if (this.failed) return;
    this.particleMat.uniforms.uColor.value.setHex(palette.core);
    this.coreMesh.material.color.setHex(palette.halo);
    this.wire.material.color.setHex(palette.accent);
    this.halo.material.color.setHex(palette.halo);
    this.pulseRing.material.color.setHex(palette.accent);
    this.rings.forEach((ring) => ring.material.color.setHex(palette.halo));
    if (this.links) this.links.material.color.setHex(palette.halo);
  }

  setAmplitude(value) {
    this.amplitude = Math.max(0, Math.min(1, value || 0));
  }

  ping(amount = 0.7) {
    this.targetPulse = Math.min(1.4, this.targetPulse + amount);
  }

  setLowPower(enabled) {
    this.lowPower = Boolean(enabled);
    this.fpsCap = this.lowPower ? 30 : 50;
    if (this.failed) return;
    this.renderer.setPixelRatio(this.lowPower ? 1 : Math.min(window.devicePixelRatio || 1, 1.5));
  }

  resize() {
    if (this.failed) return;
    const parent = this.canvas.parentElement;
    const width = Math.max(parent.clientWidth, 1);
    const height = Math.max(parent.clientHeight, 1);
    this.camera.aspect = width / height;
    this.camera.updateProjectionMatrix();
    this.renderer.setPixelRatio(this.lowPower ? 1 : Math.min(window.devicePixelRatio || 1, 1.5));
    this.renderer.setSize(width, height, false);
  }

  start() {
    if (this.failed || this.running) return;
    this.running = true;
    const loop = (now) => {
      if (!this.running) return;
      this.frame = requestAnimationFrame(loop);
      if (document.hidden) return;
      const minDelta = 1000 / this.fpsCap;
      if (now - this.lastFrame < minDelta) return;
      this.lastFrame = now;
      this.tick();
    };
    this.frame = requestAnimationFrame(loop);
  }

  tick() {
    const t = this.clock.getElapsedTime();
    this.pulse += (this.targetPulse - this.pulse) * 0.18;
    this.targetPulse *= 0.9;
    const motion = this.reducedMotion ? 0 : 1;
    const speed = this.state === "thinking" ? 0.55 : this.state === "listening" ? 0.38 : this.state === "speaking" ? 0.46 : 0.18;
    this.group.rotation.y += speed * 0.012 * motion;
    this.group.rotation.x = Math.sin(t * 0.25) * 0.08 * motion;
    this.particleMat.uniforms.uTime.value = t;
    this.particleMat.uniforms.uPulse.value = this.pulse;
    this.particleMat.uniforms.uAmp.value = this.amplitude;
    const breathe = 1 + Math.sin(t * (this.state === "idle" ? 1.3 : 3.2)) * 0.03 + this.amplitude * 0.08 + this.pulse * 0.05;
    this.coreMesh.scale.setScalar(breathe);
    this.coreMesh.material.opacity = 0.08 + this.amplitude * 0.1 + this.pulse * 0.06;
    this.wire.rotation.y -= 0.004 * motion;
    this.rings.forEach((ring, i) => {
      ring.rotation.z += (0.004 + i * 0.002) * motion * (this.state === "thinking" ? 2.2 : 1);
      ring.rotation.x += 0.0015 * motion;
    });
    this.halo.rotation.y -= 0.003 * motion;
    const ringLife = Math.max(this.pulse, this.amplitude);
    this.pulseRing.scale.setScalar(1 + (1 - Math.min(ringLife, 1)) * 0.35 + this.pulse * 0.4);
    this.pulseRing.material.opacity = Math.min(0.38, ringLife * 0.45);
    this.renderer.render(this.scene, this.camera);
  }

  dispose() {
    this.running = false;
    cancelAnimationFrame(this.frame);
    if (!this.failed) this.renderer.dispose();
  }
}
