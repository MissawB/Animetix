import React, { useEffect, useRef } from 'react';
import * as THREE from 'three';
import { largeCover } from './cover';

type Rgb = [number, number, number];

export interface ResultSceneProps {
  /** Affiche de l'œuvre ; sans elle, la carte porte le sceau. */
  image: string | null;
  /** Le sceau dessiné au dos (et en face s'il n'y a pas d'affiche). */
  seal: string;
  /** Couleurs du thème, résolues par `useThemeInk` (WebGL ne lit pas `var()`). */
  accent: Rgb;
  gold: Rgb;
  ink: Rgb;
  /** `prefers-reduced-motion` : carte immobile, pas de pétales. */
  reducedMotion: boolean;
  /** WebGL indisponible : le parent affiche l'image à la place. */
  onUnavailable: () => void;
  className?: string;
}

const CARD_W = 2.3;
const CARD_H = 3.25; // proportions d'une affiche AniList (230 × 325)
const PETALS = 700;
const GRAVITY = -1.4;
const DRAG = 0.985;
const TOP = 4.6;
const BOTTOM = -4.6;

const color = ([r, g, b]: Rgb) => new THREE.Color(r / 255, g / 255, b / 255);

/** Un sceau carré tracé sur canvas : face de repli et dos de la carte. */
function sealTexture(seal: string, accent: Rgb, ink: Rgb): THREE.CanvasTexture {
  const canvas = document.createElement('canvas');
  canvas.width = 460;
  canvas.height = 650;
  const ctx = canvas.getContext('2d');
  if (ctx) {
    ctx.fillStyle = `rgb(${ink.join(',')})`;
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.strokeStyle = `rgb(${accent.join(',')})`;
    ctx.lineWidth = 14;
    ctx.strokeRect(130, 225, 200, 200);
    ctx.fillStyle = `rgb(${accent.join(',')})`;
    ctx.font = '900 140px serif';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(seal, 230, 330);
  }
  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  return texture;
}

/** Un pétale blanc (teinté par les couleurs de sommet). */
function petalTexture(): THREE.CanvasTexture {
  const canvas = document.createElement('canvas');
  canvas.width = 64;
  canvas.height = 64;
  const ctx = canvas.getContext('2d');
  if (ctx) {
    ctx.translate(32, 32);
    ctx.rotate(Math.PI / 5);
    ctx.fillStyle = '#ffffff';
    ctx.beginPath();
    ctx.ellipse(0, 0, 13, 26, 0, 0, Math.PI * 2);
    ctx.fill();
  }
  return new THREE.CanvasTexture(canvas);
}

/**
 * La scène de fin d'Akinetix : la fiche trouvée en carte 3D, qui entre en
 * tournoyant puis flotte et suit le pointeur, dans une gerbe de pétales qui
 * éclate puis retombe. three.js brut, comme `GLBViewer` (le projet n'embarque
 * pas react-three-fiber), chargé paresseusement par l'écran de fin.
 */
const ResultScene: React.FC<ResultSceneProps> = ({
  image,
  seal,
  accent,
  gold,
  ink,
  reducedMotion,
  onUnavailable,
  className,
}) => {
  const containerRef = useRef<HTMLDivElement>(null);
  const onUnavailableRef = useRef(onUnavailable);
  useEffect(() => {
    onUnavailableRef.current = onUnavailable;
  }, [onUnavailable]);

  // Les couleurs en clé de chaîne : un nouveau tableau à chaque rendu ne doit
  // pas reconstruire la scène, un changement de thème si.
  const accentKey = accent.join(',');
  const goldKey = gold.join(',');
  const inkKey = ink.join(',');

  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;
    const accentRgb = accentKey.split(',').map(Number) as Rgb;
    const goldRgb = goldKey.split(',').map(Number) as Rgb;
    const inkRgb = inkKey.split(',').map(Number) as Rgb;

    let renderer: THREE.WebGLRenderer;
    try {
      renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
    } catch {
      onUnavailableRef.current();
      return;
    }
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    container.appendChild(renderer.domElement);

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(35, 1, 0.1, 100);
    camera.position.set(0, 0, 8);

    const disposables: Array<{ dispose: () => void }> = [];
    const track = <T extends { dispose: () => void }>(o: T) => {
      disposables.push(o);
      return o;
    };

    // --- La carte : cadre vermillon, face (affiche ou sceau), dos (sceau) ---
    const card = new THREE.Group();
    scene.add(card);

    const frameGeo = track(new THREE.PlaneGeometry(CARD_W + 0.16, CARD_H + 0.16));
    const frame = new THREE.Mesh(
      frameGeo,
      track(new THREE.MeshBasicMaterial({ color: color(accentRgb), side: THREE.DoubleSide })),
    );
    frame.position.z = -0.005;
    card.add(frame);

    const faceGeo = track(new THREE.PlaneGeometry(CARD_W, CARD_H));
    const sealTex = track(sealTexture(seal, accentRgb, inkRgb));
    const faceMat = track(new THREE.MeshBasicMaterial({ map: sealTex }));
    const face = new THREE.Mesh(faceGeo, faceMat);
    card.add(face);

    const back = new THREE.Mesh(faceGeo, track(new THREE.MeshBasicMaterial({ map: sealTex })));
    back.rotation.y = Math.PI;
    back.position.z = -0.01;
    card.add(back);

    let needsRender = true;
    if (image) {
      const loader = new THREE.TextureLoader();
      loader.setCrossOrigin('anonymous');
      loader.load(
        largeCover(image),
        (texture) => {
          texture.colorSpace = THREE.SRGBColorSpace;
          track(texture);
          faceMat.map = texture;
          faceMat.needsUpdate = true;
          needsRender = true;
        },
        undefined,
        // Affiche injoignable : la face garde le sceau, la scène reste.
        () => undefined,
      );
    }

    // --- Les pétales ---
    const count = reducedMotion ? 0 : PETALS;
    const positions = new Float32Array(count * 3);
    const velocities = new Float32Array(count * 3);
    const colors = new Float32Array(count * 3);
    const palette = [color(accentRgb), color(goldRgb), color(inkRgb)];
    for (let i = 0; i < count; i++) {
      const theta = Math.random() * Math.PI * 2;
      const phi = Math.acos(2 * Math.random() - 1);
      const speed = 2.5 + Math.random() * 4.5;
      positions.set([0, 0, 0.3], i * 3);
      velocities.set(
        [
          Math.sin(phi) * Math.cos(theta) * speed,
          Math.abs(Math.sin(phi) * Math.sin(theta)) * speed * 0.9 + 1,
          Math.cos(phi) * speed * 0.5,
        ],
        i * 3,
      );
      const r = Math.random();
      const c = palette[r < 0.55 ? 0 : r < 0.8 ? 1 : 2];
      colors.set([c.r, c.g, c.b], i * 3);
    }
    const petalGeo = track(new THREE.BufferGeometry());
    petalGeo.setAttribute('position', new THREE.BufferAttribute(positions, 3));
    petalGeo.setAttribute('color', new THREE.BufferAttribute(colors, 3));
    const petals = new THREE.Points(
      petalGeo,
      track(
        new THREE.PointsMaterial({
          size: 0.16,
          map: track(petalTexture()),
          vertexColors: true,
          transparent: true,
          depthWrite: false,
          alphaTest: 0.05,
        }),
      ),
    );
    scene.add(petals);

    // --- Pointeur, taille ---
    const pointer = { x: 0, y: 0 };
    const onPointer = (e: PointerEvent) => {
      const box = container.getBoundingClientRect();
      pointer.x = ((e.clientX - box.left) / box.width) * 2 - 1;
      pointer.y = ((e.clientY - box.top) / box.height) * 2 - 1;
    };
    const onLeave = () => {
      pointer.x = 0;
      pointer.y = 0;
    };
    container.addEventListener('pointermove', onPointer);
    container.addEventListener('pointerleave', onLeave);

    const resize = () => {
      const w = container.clientWidth || 1;
      const h = container.clientHeight || 1;
      camera.aspect = w / h;
      // Recule la caméra sur un écran étroit pour garder toute la carte.
      camera.position.z = w / h < 0.8 ? 10 : 8;
      camera.updateProjectionMatrix();
      renderer.setSize(w, h);
      needsRender = true;
    };
    resize();
    const observer = typeof ResizeObserver !== 'undefined' ? new ResizeObserver(resize) : null;
    observer?.observe(container);

    // --- Boucle ---
    const clock = new THREE.Clock();
    let raf = 0;
    const ENTER = 1.3;
    const easeOutBack = (x: number) => {
      const c1 = 1.70158;
      const c3 = c1 + 1;
      return 1 + c3 * Math.pow(x - 1, 3) + c1 * Math.pow(x - 1, 2);
    };

    const frameLoop = () => {
      raf = requestAnimationFrame(frameLoop);
      if (reducedMotion) {
        // Immobile : un rendu quand quelque chose change (affiche, taille).
        if (!needsRender) return;
        card.rotation.set(0.04, -0.18, 0);
        renderer.render(scene, camera);
        needsRender = false;
        return;
      }
      const dt = Math.min(clock.getDelta(), 0.05);
      const t = clock.elapsedTime;

      if (t < ENTER) {
        const k = t / ENTER;
        card.scale.setScalar(0.35 + 0.65 * easeOutBack(k));
        card.rotation.y = (1 - k) * (1 - k) * -Math.PI * 2;
      } else {
        card.scale.setScalar(1);
        const targetY = pointer.x * 0.35 + Math.sin(t * 0.6) * 0.08;
        const targetX = pointer.y * 0.22 + Math.sin(t * 0.45) * 0.04;
        card.rotation.y += (targetY - card.rotation.y) * 0.06;
        card.rotation.x += (targetX - card.rotation.x) * 0.06;
      }
      card.position.y = Math.sin(t * 1.1) * 0.07;

      for (let i = 0; i < count; i++) {
        const p = i * 3;
        velocities[p + 1] += GRAVITY * dt;
        velocities[p] *= DRAG;
        velocities[p + 1] *= DRAG;
        velocities[p + 2] *= DRAG;
        // Une fois la gerbe retombée, les pétales planent : chute bornée + houle.
        if (velocities[p + 1] < -0.9) velocities[p + 1] = -0.9;
        positions[p] += (velocities[p] + Math.sin(t * 1.3 + i) * 0.25) * dt;
        positions[p + 1] += velocities[p + 1] * dt;
        positions[p + 2] += velocities[p + 2] * dt;
        if (positions[p + 1] < BOTTOM) {
          positions[p] = (Math.random() - 0.5) * 12;
          positions[p + 1] = TOP;
          positions[p + 2] = (Math.random() - 0.5) * 3;
          velocities[p] = (Math.random() - 0.5) * 0.4;
          velocities[p + 1] = -0.3 - Math.random() * 0.5;
          velocities[p + 2] = 0;
        }
      }
      petalGeo.attributes.position.needsUpdate = true;
      renderer.render(scene, camera);
    };
    frameLoop();

    return () => {
      cancelAnimationFrame(raf);
      observer?.disconnect();
      container.removeEventListener('pointermove', onPointer);
      container.removeEventListener('pointerleave', onLeave);
      disposables.forEach((d) => d.dispose());
      renderer.dispose();
      if (renderer.domElement.parentNode === container) {
        container.removeChild(renderer.domElement);
      }
    };
  }, [image, seal, accentKey, goldKey, inkKey, reducedMotion]);

  return <div ref={containerRef} className={className} aria-hidden />;
};

export default ResultScene;
